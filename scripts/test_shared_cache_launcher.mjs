import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  buildNpmCiArgs, computeDependencyDir, hashLockfileContent, installInto,
  installRecordPath, isCacheComplete, prepare, publishCache, resolveLauncherConfig, serve,
} from "../.agents/skills/mcp-reliability-engineer/resources/shared_cache_mcp_launcher.mjs";

function makeTempProject(lockText, extraFiles = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "shared-cache-launcher-"));
  const pkgRoot = path.join(root, "repo");
  const storeRoot = path.join(root, "cache");
  fs.mkdirSync(pkgRoot, { recursive: true });
  fs.writeFileSync(path.join(pkgRoot, "package.json"), JSON.stringify({ name: "demo-mcp", version: "1.0.0" }, null, 2));
  fs.writeFileSync(path.join(pkgRoot, "package-lock.json"), lockText, "utf8");
  for (const [rel, content] of Object.entries(extraFiles)) {
    const dest = path.join(pkgRoot, rel);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, content, "utf8");
  }
  return { root, pkgRoot, storeRoot };
}

function writeFakeNodeModules(staging, pkgNames, { omitPackageJson = null, includeLinked = false } = {}) {
  const packages = {};
  for (const name of pkgNames) {
    const loc = `node_modules/${name}`;
    packages[loc] = { version: "1.0.0" };
    const pkgDir = path.join(staging, loc);
    fs.mkdirSync(pkgDir, { recursive: true });
    if (name !== omitPackageJson) {
      fs.writeFileSync(path.join(pkgDir, "package.json"), JSON.stringify({ name, version: "1.0.0", type: "module", main: "index.js" }));
      fs.writeFileSync(path.join(pkgDir, "index.js"), `export const PKG_VALUE = "${name}:ok";\n`);
    }
  }
  if (includeLinked) packages["node_modules/local-link"] = { link: true, resolved: "../local" };
  fs.mkdirSync(path.join(staging, "node_modules"), { recursive: true });
  fs.writeFileSync(installRecordPath(staging), JSON.stringify({ lockfileVersion: 3, packages }, null, 2));
}

test("hashLockfileContent and computeDependencyDir are CRLF-invariant and content-addressed", () => {
  const lf = '{\n  "name": "tool",\n  "lockfileVersion": 3\n}\n';
  const crlf = lf.replaceAll("\n", "\r\n");
  assert.equal(hashLockfileContent(lf), hashLockfileContent(crlf));
  assert.notEqual(hashLockfileContent(lf), hashLockfileContent(lf.replace('"tool"', '"tool-v2"')));

  const a = makeTempProject(lf);
  const b = makeTempProject(crlf);
  try {
    const dirA = computeDependencyDir(resolveLauncherConfig({ packageRoot: a.pkgRoot, storeRoot: a.storeRoot, toolName: "demo" }));
    const dirB = computeDependencyDir(resolveLauncherConfig({ packageRoot: b.pkgRoot, storeRoot: a.storeRoot, toolName: "demo" }));
    assert.equal(dirA, dirB);
    assert.equal(path.basename(dirA).length, 16);
  } finally {
    fs.rmSync(a.root, { recursive: true, force: true });
    fs.rmSync(b.root, { recursive: true, force: true });
  }
});

test("installInto verifies staged packages and rejects incomplete installs", () => {
  const fx = makeTempProject('{"name":"demo","lockfileVersion":3}\n');
  try {
    const cfg = resolveLauncherConfig({ packageRoot: fx.pkgRoot, storeRoot: fx.storeRoot, toolName: "demo" });
    const goodStaging = path.join(fx.root, "staging-good");
    installInto(goodStaging, cfg, (dir) => writeFakeNodeModules(dir, ["alpha-pkg"], { includeLinked: true }));
    assert.equal(isCacheComplete(goodStaging), true);

    const badStaging = path.join(fx.root, "staging-bad");
    assert.throws(
      () => installInto(badStaging, cfg, (dir) => writeFakeNodeModules(dir, ["alpha-pkg"], { omitPackageJson: "alpha-pkg" })),
      /integrity verification/
    );
    assert.equal(isCacheComplete(badStaging), false);
  } finally {
    fs.rmSync(fx.root, { recursive: true, force: true });
  }
});

test("publishCache retries transient Windows AV rename locks and fails after maxAttempts", async () => {
  const fx = makeTempProject('{"name":"demo","lockfileVersion":3}\n');
  try {
    const staging = path.join(fx.root, "staging");
    const target = path.join(fx.root, "target");
    writeFakeNodeModules(staging, ["retry-pkg"]);

    let failures = 0;
    const sleeps = [];
    await publishCache(staging, path.join(fx.root, "damaged"), target, {
      maxAttempts: 5, retryDelayMs: 10, sleepFn: async (ms) => { sleeps.push(ms); },
      renameFn: (src, dst) => {
        if (failures < 3) {
          failures += 1;
          throw Object.assign(new Error("EBUSY: antivirus handle"), { code: "EBUSY" });
        }
        fs.renameSync(src, dst);
      },
    });
    assert.equal(sleeps.length, 3);
    assert.equal(isCacheComplete(target), true);

    const staging2 = path.join(fx.root, "staging2");
    writeFakeNodeModules(staging2, ["retry-pkg"]);
    await assert.rejects(
      () => publishCache(staging2, path.join(fx.root, "damaged2"), path.join(fx.root, "target2"), {
        maxAttempts: 2, retryDelayMs: 1, sleepFn: async () => {}, renameFn: () => { throw new Error("EPERM"); },
      }),
      /EPERM/
    );
  } finally {
    fs.rmSync(fx.root, { recursive: true, force: true });
  }
});

test("serve resolves bare packages from shared cache and self-heals on ERR_MODULE_NOT_FOUND", async () => {
  const fx = makeTempProject('{"name":"demo","lockfileVersion":3}\n', {
    "server.mjs": 'import { PKG_VALUE } from "cached-dep";\nexport const RESULT = PKG_VALUE;\n',
  });
  try {
    const cfg = resolveLauncherConfig({
      packageRoot: fx.pkgRoot, storeRoot: fx.storeRoot, toolName: "demo",
      serverEntry: path.join(fx.pkgRoot, "server.mjs"),
    });
    const target = await prepare(cfg, { installRunner: (dir) => writeFakeNodeModules(dir, ["cached-dep"]) });
    assert.equal(isCacheComplete(target), true);
    assert.equal((await serve(cfg, { deregisterHooks: true })).RESULT, "cached-dep:ok");

    await assert.rejects(
      () => serve(cfg, {
        deregisterHooks: true,
        importFn: async () => { throw Object.assign(new Error("Cannot find package"), { code: "ERR_MODULE_NOT_FOUND" }); },
      }),
      (err) => err.code === "ERR_MODULE_NOT_FOUND"
    );
    assert.equal(fs.existsSync(installRecordPath(target)), false);
    assert.equal(isCacheComplete(target), false);
  } finally {
    fs.rmSync(fx.root, { recursive: true, force: true });
  }
});

test("resolveLauncherConfig reads manifest, env overrides, and rejects unsafe workspace names", () => {
  const fx = makeTempProject('{"name":"demo","lockfileVersion":3}\n', {
    "launcher.config.json": JSON.stringify({ toolName: "custom-mcp", workspace: "@studio/tool", serverEntry: "server.mjs" }),
  });
  try {
    const cfg = resolveLauncherConfig({ manifestPath: path.join(fx.pkgRoot, "launcher.config.json") }, {});
    assert.equal(cfg.toolName, "custom-mcp");
    assert.equal(cfg.workspace, "@studio/tool");
    assert.ok(buildNpmCiArgs(cfg.workspace).includes("--workspace=@studio/tool"));
    assert.throws(
      () => resolveLauncherConfig({ packageRoot: fx.pkgRoot, storeRoot: fx.storeRoot, workspace: "bad;rm -rf /" }, {}),
      /Unsafe npm workspace/
    );
  } finally {
    fs.rmSync(fx.root, { recursive: true, force: true });
  }
});
