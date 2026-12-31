import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";

export function cleanroomFixture(t, files, manifestFilename) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "bridge-probe-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const records = [];
  for (const [name, body] of Object.entries(files)) {
    const file = path.join(root, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, body);
    records.push({ path: name, spdx_license: "MIT", sha256: crypto.createHash("sha256").update(body).digest("hex") });
  }
  fs.writeFileSync(path.join(root, manifestFilename), JSON.stringify({ files: records }));
  return root;
}
