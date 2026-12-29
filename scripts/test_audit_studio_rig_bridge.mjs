import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { cleanroomFixture } from "./studio_bridge_fixture.mjs";
import * as app from "./humanoit_rig_physics_bridge.mjs";

const fixture = (t, files) => cleanroomFixture(t, files, app.MANIFEST_FILENAME);


function tree(t) {
  const files = Object.fromEntries(app.REQUIRED_V11_MODULES.map(name => [name, "export const sample = 1;"]));
  files["hair.json"] = JSON.stringify({ lod: "near", guide_count: 6 });
  return fixture(t, files);
}

test("manifest", async (t) => {
  const root = tree(t);
  assert.equal(app.inspectV11(root).valid, true);
  fs.writeFileSync(path.join(root, "src/hair-studio/locks/motion.js"), "export const changed = 2;");
  const output = path.join(root, "out.json");
  await assert.rejects(app.bakeHairGame(root, path.join(root, "hair.json"), output), /SHA256_MISMATCH/);
  assert.equal(fs.existsSync(output), false);
});

test("synthetic", async (t) => {
  const root = tree(t);
  const report = await app.bakeHairGame(root, path.join(root, "hair.json"), path.join(root, "out.json"));
  assert.equal(report.geometry_baked, false);
  assert.equal(report.result_kind, "synthetic_guide_plan");
  assert.equal(report.dynamic_bone_count, 15);
});
