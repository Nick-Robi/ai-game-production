import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { cleanroomFixture } from "./studio_bridge_fixture.mjs";
import * as app from "./humanoit_cleanroom_bridge.mjs";

const fixture = (t, files) => cleanroomFixture(t, files, app.MANIFEST_FILENAME);


test("stride", (t) => {
  const root = fixture(t, {});
  const doc = {
    bufferViews: [{ byteLength: 32, byteStride: 16 }],
    accessors: [{ count: 2, componentType: 5126, bufferView: 0, type: "VEC3" }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0 } }] }],
  };
  const encoded = Buffer.from(JSON.stringify(doc));
  const length = (encoded.length + 3) & ~3;
  const glb = Buffer.alloc(length + 60, 32);
  [0x46546c67, 2, glb.length, length, 0x4e4f534a].forEach((v, i) => glb.writeUInt32LE(v, 4 * i));
  encoded.copy(glb, 20);
  glb.writeUInt32LE(32, length + 20);
  glb.writeUInt32LE(0x004e4942, length + 24);
  [1, 2, 3, 90, 4, 5, 6, 80].forEach((v, i) => glb.writeFloatLE(v, length + 28 + 4 * i));
  fs.writeFileSync(path.join(root, "sample.glb"), glb);
  const domain = { archetype: "example", armature: { bones: [] }, humanoit_adapter: { body: {} }, artifacts: { glb: "sample.glb" } };
  const adapted = app.adaptCanonicalBody(domain, path.join(root, "domain.json"));
  assert.deepEqual(adapted.frame.positions.slice(-6), [1, 2, 3, 4, 5, 6]);
});

test("unloaded", async (t) => {
  const root = fixture(t, {
    "src/hair-studio/export-terms.js": "export default {};",
    "src/hair-studio/locks/game.js": "throw new Error('unexpected import');",
    "public/hair-solver/mesh_to_groom.wasm": "",
    "public/hair-solver/mesh_to_groom.js": "export default () => new Proxy({HEAPF32: new Float32Array(6), HEAP32: new Int32Array(6), UTF8ToString: () => '{}'}, { get: (obj, key) => key === 'then' ? undefined : obj[key] ?? (() => 1) });",
    "probe.json": JSON.stringify({ positions: [0, 0, 0], indices: [0] }),
  });
  const summary = await app.solveHair(root, path.join(root, "probe.json"), root);
  assert.equal(summary.locks_game_verified, false);
  assert.equal(summary.locks_game_present, true);
});

test("timing", async (t) => {
  const root = fixture(t, {});
  for (const options of [{ frames: "NaN" }, { frames: 0 }, { frames: 2.5 }, { fps: Infinity }, { fps: -1 }]) {
    await assert.rejects(app.sampleFaceMotion(root, options), /Invalid frames or fps/);
  }
  await assert.rejects(app.sampleFaceMotion(root, { frames: 5, fps: 30 }), /Clean-room check failed/);
});
