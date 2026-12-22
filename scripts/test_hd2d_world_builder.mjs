import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SKILL_ROOT = path.join(REPO_ROOT, ".agents", "skills", "hd2d-world-builder");

const walkFiles = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true, recursive: true })
    .filter((entry) => entry.isSymbolicLink() || entry.isFile())
    .map((entry) => ({
      full: path.join(entry.parentPath, entry.name),
      isSymlink: entry.isSymbolicLink(),
    }));

const REFERENCE_NAMES = [
  "blockout.md",
  "clearance.md",
  "concepts.md",
  "exploration.md",
  "layout.md",
  "lighting.md",
  "materials.md",
  "modeling.md",
  "pixel-art.md",
  "prompts.md",
  "review.md",
];

const SCRIPT_NAMES = [
  "audit-art.mjs",
  "blockout.mjs",
  "check-clearance.py",
  "check-modeling.mjs",
  "check-stage.mjs",
  "check-world.mjs",
  "geometry.mjs",
  "model.mjs",
  "world.mjs",
];

test("hd2d-world-builder retains MIT licenses, guides, templates, scripts, schemas, examples, and zero symlinks", () => {
  const required = [
    "LICENSE",
    "NOTICE.md",
    "SKILL.md",
    "schemas/world.schema.json",
    "schemas/routes.schema.json",
    "examples/grove/world.json",
    "examples/grove/routes.json",
    "examples/terraces/world.json",
    "examples/terraces/routes.json",
    "examples/terraces/rules.json",
    "templates/web/viewer.html",
    "templates/web/viewer.js",
    "templates/web/vendor/three.min.js",
    "templates/web/vendor/THREE-LICENSE.txt",
    "templates/godot/hd2d_light.gd",
    "templates/godot/occluded_silhouette.gdshader",
    "templates/godot/preview.gd",
    ...SCRIPT_NAMES.map((name) => `scripts/${name}`),
    ...REFERENCE_NAMES.map((name) => `references/${name}`),
    ...REFERENCE_NAMES.map((name) => `references/en/${name}`),
    "references/en/guide.md",
  ];
  for (const rel of required) {
    assert.ok(
      fs.existsSync(path.join(SKILL_ROOT, rel)),
      `Missing required hd2d-world-builder file: ${rel}`,
    );
  }
  assert.ok(
    !fs.existsSync(path.join(SKILL_ROOT, "agents")),
    "Unused Codex agents directory must remain omitted",
  );
  const symlinks = walkFiles(SKILL_ROOT).filter((entry) => entry.isSymlink);
  assert.deepEqual(symlinks, [], "hd2d-world-builder must contain zero symlinks");
});

test("hd2d-world-builder JS/MJS files pass syntax checks and stay offline without exec or eval", () => {
  const jsFiles = walkFiles(SKILL_ROOT)
    .filter((entry) => !entry.isSymlink && (entry.full.endsWith(".mjs") || entry.full.endsWith(".js")))
    .map((entry) => entry.full);
  assert.ok(jsFiles.length >= 10, `Expected >= 10 JS/MJS files, found ${jsFiles.length}`);
  for (const file of jsFiles) {
    const check = spawnSync(process.execPath, ["--check", file], { stdio: "pipe", encoding: "utf8" });
    assert.equal(check.status, 0, `Syntax check failed for ${file}: ${check.stderr}`);
  }
  const authored = [
    ...SCRIPT_NAMES.filter((name) => name.endsWith(".mjs")).map((name) => path.join(SKILL_ROOT, "scripts", name)),
    path.join(SKILL_ROOT, "templates", "web", "viewer.js"),
  ];
  const banned = [
    /\b(?:node:)?child_process\b/,
    /\bfrom\s+["'](?:node:)?(?:http|https|net|dgram|tls|dns|vm|worker_threads)["']/,
    /\brequire\(\s*["'](?:node:)?(?:child_process|http|https|net|dgram|tls|dns|vm|worker_threads)["']\s*\)/,
    /\bfetch\s*\(/,
    /\beval\s*\(/,
    /\bnew\s+Function\s*\(/,
  ];
  for (const file of authored) {
    const src = fs.readFileSync(file, "utf8");
    for (const pattern of banned) {
      assert.ok(!pattern.test(src), `${file} matched forbidden pattern: ${pattern}`);
    }
  }
});

test("hd2d-world-builder blockout, modeling, stage, audit-art, and negative route checks pass end to end", () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "hd2d-test-"));
  const run = (tool, args, expectedError) => {
    const res = spawnSync(process.execPath, [tool, ...args], { cwd: SKILL_ROOT, encoding: "utf8" });
    assert.ifError(res.error);
    assert.equal(res.status, expectedError ? 1 : 0, res.stderr || res.stdout);
    if (expectedError) {
      assert.match(res.stderr, expectedError);
    }
    return res.stdout;
  };
  const save = (name, data) => fs.writeFileSync(name, JSON.stringify(data));
  const read = (name) => JSON.parse(fs.readFileSync(name, "utf8"));
  const rules = "examples/terraces/rules.json";
  try {
    for (const example of ["terraces", "grove"]) {
      const src = `examples/${example}/world.json`;
      const out = path.join(tmp, example);
      const result = path.join(out, "world.json");
      const routes = path.join(out, "routes.json");
      const model = [src, result, path.join(out, "blockout.glb")];

      run("scripts/check-world.mjs", [src]);
      run("scripts/blockout.mjs", [src, out]);
      run("scripts/blockout.mjs", [src, out], /new or empty/);

      for (const f of ["project.godot", "preview.gd", "preview.tscn", "hd2d_light.gd", "walk-data.json"]) {
        assert.ok(fs.statSync(path.join(out, f)).size > 0, `Missing or empty generated file: ${f}`);
      }
      const html = fs.readFileSync(path.join(out, "index.html"), "utf8");
      assert.doesNotMatch(html, /<script[^>]*\bsrc\s*=|\/\*(?:THREE|MAP|APP)\*\//i);
      assert.ok(html.includes("Permission is hereby granted"));

      run("scripts/check-modeling.mjs", model);

      const original = fs.readFileSync(model[2]);
      const size = original.readUInt32LE(12);
      const scene = JSON.parse(original.toString("utf8", 20, 20 + size));
      scene.nodes.push({ ...scene.nodes[0], name: "Copied part", translation: [0, 2, 0] });
      scene.scenes[0].nodes.push(scene.nodes.length - 1);
      scene.nodes.push({ ...scene.nodes[0], name: "Not in scene" });
      const prim = scene.meshes[0].primitives[0];
      scene.materials[prim.material].pbrMetallicRoughness.baseColorTexture = { index: 0 };
      const sample = path.join(out, "review.glb");
      const saveScene = () => {
        const jsonBuf = Buffer.from(JSON.stringify(scene));
        const pad = Buffer.alloc((4 - (jsonBuf.length % 4)) % 4, 32);
        const tail = original.subarray(20 + size);
        const data = Buffer.concat([original.subarray(0, 20), jsonBuf, pad, tail]);
        data.writeUInt32LE(data.length, 8);
        data.writeUInt32LE(jsonBuf.length + pad.length, 12);
        fs.writeFileSync(sample, data);
      };
      saveScene();

      const report = JSON.parse(run("scripts/audit-art.mjs", [sample, model[2]]));
      assert.equal(report.nodes, scene.nodes.length - 1);
      assert.equal(report.matchingBaseline.flatMap((group) => group.current).length, report.nodes);
      assert.ok(report.repeatedGeometry.some((group) => group.some((name) => name.endsWith("Copied part"))));
      assert.ok(report.uvReview.some((item) => item.notes.some((note) => note.issue === "missing TEXCOORD_0")));

      const position = scene.accessors[prim.attributes.POSITION];
      const uvId = scene.accessors.push({ ...position, type: "VEC2" }) - 1;
      prim.attributes.TEXCOORD_0 = uvId;
      saveScene();

      const changed = fs.readFileSync(sample);
      const view = scene.bufferViews[position.bufferView];
      const start = 28 + changed.readUInt32LE(12) + (view.byteOffset ?? 0);
      changed.fill(0, start, start + view.byteLength);
      fs.writeFileSync(sample, changed);

      const second = JSON.parse(run("scripts/audit-art.mjs", [sample, model[2]]));
      assert.ok(second.uvReview.some((item) => item.notes.some((note) => note.zeroAreaUVTriangles > 0)));
      assert.ok(!second.matchingBaseline.flatMap((group) => group.current).some((name) => name.endsWith("Copied part")));

      run("scripts/audit-art.mjs", [result], /Expected GLB/);
      run("scripts/check-modeling.mjs", [...model, rules], example === "grove" ? /Expected .*Floor_/ : null);
      run("scripts/check-stage.mjs", model, /texture|base color/i);

      const accepted = read(result);
      const paths = read(routes);
      save(result, { ...accepted, name: `${accepted.name} changed` });
      run("scripts/check-modeling.mjs", model, /accepted layout changed/);
      save(result, accepted);
      save(routes, paths.slice(0, 1));
      run("scripts/check-modeling.mjs", model, /accepted routes changed/);

      if (example === "grove") {
        save(routes, [[[-1, -1, 0], [-1, -5, 0]]]);
        run("scripts/check-world.mjs", [result], /blocked before destination/);
        save(routes, [[[-1, -1, 0], [5, 2, 0, false]]]);
        run("scripts/check-world.mjs", [result], /expected a block/);
        save(routes, [[[-1, -1, 0], [5, 2, 3]]]);
        run("scripts/check-world.mjs", [result], /expected height/);
        save(routes, paths);
        accepted.lights.push({ x: -1, z: -1, y: 2.1 });
        save(result, accepted);
        run("scripts/check-world.mjs", [result], /cannot stand/);
      }
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
