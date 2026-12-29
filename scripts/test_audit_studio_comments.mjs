import assert from "node:assert/strict";
import child from "node:child_process";
import { syncBuiltinESMExports } from "node:module";
import { fileURLToPath } from "node:url";
import test from "node:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const mode = process.env.STUDIO_COMMENT_FIXTURE;
const source = new URL("./comment_rules.ts", import.meta.url);
const rationale = "// WHY(perf): Avoid an extra allocation in the inner loop.";
if (mode) {
  child.execFileSync = (binary, args) => {
    assert.equal(binary, "git");
    if (mode === "missing") throw new Error("no repository");
    if (args.includes("rev-parse")) return process.cwd();
    if (args.includes("merge-base")) return "base";
    if (args.includes("--name-only")) return "demo.ts\0";
    if (args.includes("log")) return "";
    if (args.includes("show")) {
      if (mode === "move") return args.at(-1).startsWith("base:") ? rationale + "\n" + rationale : rationale;
      return mode === "bad" ? "// narration\n" : "const value = 1;\n";
    }
    if (args.includes("diff") && mode === "move") {
      return ["diff --git a/demo.ts b/demo.ts", "--- a/demo.ts", "+++ b/demo.ts",
              "@@ -1,2 +1 @@", "-" + rationale, "-" + rationale, "+" + rationale].join("\n");
    }
    return "";
  };
  syncBuiltinESMExports();
} else {
  const { checkSource } = await import(source.href);
  function cli(t, scenario, args) {
    const cwd = fs.mkdtempSync(path.join(os.tmpdir(), "comment-probe-"));
    t.after(() => fs.rmSync(cwd, { recursive: true, force: true }));
    fs.writeFileSync(path.join(cwd, "demo.ts"), scenario === "bad" ? "const good = 1;\n" : "// narration\n");
    return child.spawnSync(process.execPath, ["--import", import.meta.url, fileURLToPath(source), "--json", ...args],
      { cwd, encoding: "utf8", env: { ...process.env, STUDIO_COMMENT_FIXTURE: scenario } });
  }

  test("snapshot", (t) => {
    for (const args of [["--staged"], ["--diff", "base"]]) {
      const bad = cli(t, "bad", args);
      assert.equal(bad.status, 1, bad.stderr);
      assert.equal(JSON.parse(bad.stdout).violations[0].rule, "no-line-comment");
      assert.equal(cli(t, "clean", args).status, 0);
    }
  });

  test("repository", (t) => {
    const result = cli(t, "missing", ["--staged", "--why-only"]);
    assert.equal(result.status, 2, result.stderr);
  });

  test("multiplicity", (t) => {
    const result = cli(t, "move", ["--diff", "base", "--why-only"]);
    const errors = JSON.parse(result.stdout).violations;
    assert.equal(errors.filter(v => v.rule === "no-unjustified-why-removal").length, 1);
  });

  test("anchor", () => {
    const token = String.fromCharCode(96) + "MissingSymbol" + String.fromCharCode(96);
    const text = "// WHY(invariant): " + token + " is paired with " + token;
    assert.equal(checkSource("demo.ts", text)[0]?.rule, "no-unresolved-why-anchor");
    assert.deepEqual(checkSource("demo.ts", text + "\nMissingSymbol();"), []);
  });

  test("powershell", () => {
    assert.equal(checkSource("demo.ps1", "$p = 'C:\\' # narration")[0]?.rule, "no-line-comment");
    assert.deepEqual(checkSource("demo.ps1", "$p = 'C:\\#name'"), []);
  });
}
