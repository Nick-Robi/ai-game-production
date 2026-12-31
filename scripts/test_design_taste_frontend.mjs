import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SKILLS_ROOT = path.join(REPO_ROOT, ".agents", "skills");
const TASTE_ROOT = path.join(SKILLS_ROOT, "design-taste-frontend");

const walkFiles = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true, recursive: true })
    .filter((e) => e.isSymbolicLink() || e.isFile())
    .map((e) => ({ full: path.join(e.parentPath, e.name), isSymlink: e.isSymbolicLink() }));

test("vendored UI & shader skills retain upstream license/notice files and zero symlinks", () => {
  const requiredFiles = [
    "design-taste-frontend/LICENSE",
    "deep-research/LICENSE",
    "gemini-frontend-design/LICENSE",
    "unslop-anything/LICENSE",
    "emil-design-eng/LICENSE",
    "impeccable/LICENSE",
    "impeccable/NOTICE.md",
    "make-interfaces-feel-better/LICENSE",
    "web-design-guidelines/LICENSE",
    "glsl-shader-toolkit/LICENSE",
    "glsl-shader-toolkit/THIRD_PARTY_NOTICES.md",
    "godot-export/LICENSE.txt",
    "godot-export/NOTICE.md",
    "godot-gdscript-headless-testing/LICENSE.txt",
    "godot-gdscript-headless-testing/NOTICE.md",
    "godot-multiplayer/LICENSE.txt",
    "godot-multiplayer/NOTICE.md",
    "mcp-builder/LICENSE.txt",
    "mcp-builder/NOTICE.md",
    "skill-creator/LICENSE.txt",
    "skill-creator/NOTICE.md",
    "steam-publish/LICENSE.txt",
    "steam-publish/NOTICE.md",
    "threejs-gltf-loading/LICENSE.txt",
    "threejs-gltf-loading/NOTICE.md",
    "unity-build-pipeline/LICENSE.txt",
    "unity-build-pipeline/NOTICE.md",
    "unity-csharp-scripting/LICENSE.txt",
    "unity-csharp-scripting/NOTICE.md",
    "unreal-cpp-gameplay/LICENSE.txt",
    "unreal-cpp-gameplay/NOTICE.md",
    "unreal-niagara/LICENSE.txt",
    "unreal-niagara/NOTICE.md",
    "unreal-packaging/LICENSE.txt",
    "unreal-packaging/NOTICE.md",
    "webapp-testing/LICENSE.txt",
    "webapp-testing/NOTICE.md",
  ];
  for (const rel of requiredFiles) {
    assert.ok(
      fs.existsSync(path.join(SKILLS_ROOT, rel)),
      `Missing required vendored license/notice file: ${rel}`,
    );
  }
  const symlinks = walkFiles(TASTE_ROOT).filter((f) => f.isSymlink);
  assert.deepEqual(symlinks, [], "design-taste-frontend must contain zero symlinks");
});

test("design-taste-frontend omits blocked scrapers, Stop hook, and heavy demo media", () => {
  const omittedPaths = [
    "scripts/photos.mjs",
    "scripts/icons.mjs",
    "assets/photos",
    "assets/objects",
    "assets/components",
    "assets/layout/img",
    "assets/moments/_demo/credits.json",
    "hooks",
  ];
  for (const rel of omittedPaths) {
    assert.ok(
      !fs.existsSync(path.join(TASTE_ROOT, rel)),
      `Blocked upstream path must stay omitted: ${rel}`,
    );
  }
  assert.ok(
    !fs.existsSync(path.join(SKILLS_ROOT, "impeccable", "scripts")),
    "impeccable binary launcher directory must stay omitted",
  );
});

test("design-taste-frontend JS/MJS files pass node --check and preserve loopback/containment guards", () => {
  const allJs = walkFiles(TASTE_ROOT)
    .filter((f) => !f.isSymlink && (f.full.endsWith(".mjs") || f.full.endsWith(".js")))
    .map((f) => f.full);
  assert.ok(allJs.length >= 80, `Expected >= 80 JS/MJS files, found ${allJs.length}`);

  for (const file of allJs) {
    execFileSync(process.execPath, ["--check", file], { stdio: "pipe" });
  }

  const mjsFiles = allJs.filter((f) => f.endsWith(".mjs"));
  const serverFiles = mjsFiles.filter((f) => fs.readFileSync(f, "utf8").includes("createServer"));
  assert.ok(serverFiles.length >= 6, `Expected >= 6 local server scripts, found ${serverFiles.length}`);

  for (const srv of serverFiles) {
    const src = fs.readFileSync(srv, "utf8");
    const rel = path.relative(TASTE_ROOT, srv);
    assert.ok(src.includes("127.0.0.1"), `${rel}: local server must bind to 127.0.0.1`);
    assert.ok(!src.includes("0.0.0.0"), `${rel}: local server must never bind to 0.0.0.0`);
    assert.ok(src.includes("realpathSync"), `${rel}: local server must enforce realpathSync containment`);
    assert.ok(src.includes("path.relative") || src.includes("relative("), `${rel}: local server must enforce path.relative root check`);
    assert.match(
      src,
      /try\s*\{[^}]*decodeURIComponent\(/s,
      `${rel}: decodeURIComponent must be guarded inside try/catch`,
    );
  }
});

test("design-taste-frontend CLI smoke checks: start.mjs deal and layout/deal.mjs", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "taste-smoke-"));
  try {
    const histFile = path.join(tmpDir, "history.json");
    const layoutHist = path.join(tmpDir, "layout-history.json");

    const dealOut = execFileSync(
      process.execPath,
      [
        path.join(TASTE_ROOT, "scripts", "start.mjs"),
        "deal",
        "--page",
        "gaming",
        "--trade",
        "game",
        "--history",
        histFile,
      ],
      { cwd: tmpDir, encoding: "utf8", stdio: "pipe" },
    );
    assert.ok(dealOut.trim().length > 0, "start.mjs deal should emit palette/type options");

    const heroOut = execFileSync(
      process.execPath,
      [
        path.join(TASTE_ROOT, "assets", "layout", "deal.mjs"),
        "--type",
        "software",
        "--kind",
        "gaming",
        "--has",
        "setting",
        "--history",
        layoutHist,
      ],
      { cwd: tmpDir, encoding: "utf8", stdio: "pipe" },
    );
    assert.ok(heroOut.trim().length > 0, "assets/layout/deal.mjs should deal a hero layout");
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("copy-lint.mjs rejects slop words and accepts clean copy", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "copy-lint-"));
  try {
    const slopHtml = path.join(tmpDir, "slop.html");
    fs.writeFileSync(
      slopHtml,
      '<!doctype html><html lang="en"><body><h1>Elevate Your Seamless Journey</h1>' +
        "<p>Discover our revolutionary next-generation platform crafted to empower every player.</p>" +
        "</body></html>\n",
      "utf8",
    );
    const cleanHtml = path.join(tmpDir, "clean.html");
    fs.writeFileSync(cleanHtml, "<!doctype html><html><body><h1>Save settings</h1></body></html>", "utf8");
    function lintCopy(file, expectedStatus) {
      const result = spawnSync(
        process.execPath,
        [path.join(TASTE_ROOT, "scripts", "copy-lint.mjs"), file, "--kind", "gaming", "--json"],
        { cwd: tmpDir, encoding: "utf8" },
      );
      if (result.error) throw result.error;
      assert.equal(result.status, expectedStatus, result.stderr || result.stdout);
      const { files } = JSON.parse(result.stdout);
      assert.equal(files.length, 1);
      return files[0].findings.filter((finding) => finding.sev === "FAIL").map((finding) => finding.id);
    }
    assert.ok(lintCopy(slopHtml, 1).includes("copy-slop-word"), "Expected copy-slop-word failure");
    assert.deepEqual(lintCopy(cleanHtml, 0), []);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
