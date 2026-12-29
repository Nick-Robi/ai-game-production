import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class TileOutput(unittest.TestCase):
    def test_preserves_existing_photos_on_failure_and_repeated_capture(self):
        scripts = Path(__file__).resolve().parents[1] / ".agents/skills/design-taste-frontend/scripts"
        code = (scripts / "shoot.mjs").read_text(encoding="utf-8")
        start = code.index("async function tilesOf(")
        body = code[start:code.index("\n}", start) + 2]
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            photo = out / "desktop-sec-01-a.jpg"
            photo.write_bytes(b"original")
            other = out / "desktop-sec-97-f.jpg"
            other.write_bytes(b"other")
            run = subprocess.run(
                ["node", "--input-type=module", "-", root],
                input=HARNESS + body, text=True, capture_output=True, timeout=20,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(photo.read_bytes(), b"original")
            self.assertEqual(other.read_bytes(), b"other")
            self.assertEqual(len(list(out.glob("*.jpg"))), 4)
            report = json.loads((out / "sections.json").read_text(encoding="utf-8"))
            tile = report["views"]["desktop"]["sections"][0]["tiles"][0]
            self.assertEqual((out / tile["file"]).read_bytes(), b"second")


HARNESS = """
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const root = process.argv[2];
const call = fn => fn.name;
function jumpTo() {}
function settleProbe() {}
function sectionsProbe() {}
const page = {
  eval: async expr => ({
    innerHeight: 900, 'Math.round(scrollY)': 0, 'location.href': 'file:///fixture',
    sectionsProbe: { H: 900, scrollHeight: 900, sections: [{ top: 0, h: 900 }] },
  }[expr]),
};
const options = { width: 1440, height: 900, prescroll: false };
page.send = async () => { throw new Error('capture failed'); };
await assert.rejects(tilesOf(page, root, options), /capture failed/);
assert.equal(fs.readFileSync(path.join(root, 'desktop-sec-97-f.jpg'), 'utf8'), 'other');
for (const bytes of ['first', 'second']) {
  page.send = async () => ({ data: Buffer.from(bytes).toString('base64') });
  const result = await tilesOf(page, root, options);
  const file = result.sections[0].tiles[0].file;
  assert.equal(fs.readFileSync(path.join(root, file), 'utf8'), bytes);
}
"""
