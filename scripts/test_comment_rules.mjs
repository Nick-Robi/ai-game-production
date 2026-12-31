import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { checkSource, isCommitIssueOrMrPath } from "./comment_rules.ts";
import { GIT_MAX_BUFFER, diffChangedCodeFiles, gitGrepAnchorsBatch } from "./comment_rules_paths.ts";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SCRIPT_PATH = path.join(REPO_ROOT, "scripts", "comment_rules.ts");

test("comment_rules passes --strict on itself and its own test suite", () => {
  const out = execFileSync(
    process.execPath,
    [SCRIPT_PATH, "--strict", "--json", "scripts/comment_rules.ts", "scripts/test_comment_rules.mjs"],
    { cwd: REPO_ROOT, encoding: "utf8" },
  );
  const parsed = JSON.parse(out);
  assert.equal(parsed.valid, true);
  assert.equal(parsed.files_checked, 2);
  assert.deepEqual(parsed.violations, []);
});

test("catches line, block, jsdoc, docstring, lint suppression, and ticket comments", () => {
  const tsSample = [
    "const url = 'https://example.com//path/*ok*/';",
    "const re = /\\/\\*not a comment\\*\\//g;",
    "// ordinary line comment",
    "/* ordinary block comment */",
    "/** jsdoc comment */",
    "// eslint-disable-next-line no-console",
    "// WHY: fixes JIRA-421 race condition",
    "export const ok = url + re.source;",
  ].join("\n");

  const tsViolations = checkSource("game/src/sample.ts", tsSample, false);
  assert.deepEqual(tsViolations.map((v) => v.rule), ["no-line-comment", "no-block-comment", "no-jsdoc", "no-lint-suppression", "no-ticket-comment"]);

  const pySample = [
    '"""Module docstring."""',
    "def calc(x: int) -> int:",
    '    """Function docstring."""',
    "    s = '''# not a comment'''",
    "    # ordinary python comment",
    "    return x + len(s)  # noqa: E501",
  ].join("\n");

  const pyViolations = checkSource("game/tools/sample.py", pySample, false);
  assert.deepEqual(pyViolations.map((v) => v.rule), ["no-docstring", "no-docstring", "no-line-comment", "no-lint-suppression"]);
});

test("permits typed WHY rationale in every mode and all GEMINI.md exemptions", () => {
  const tsExempt = [
    "#!/usr/bin/env node",
    "// SPDX-License-Identifier: MIT",
    "// Copyright 2026 Studio",
    "/// <reference types=\"vite/client\" />",
    "// @ts-check",
    "// @ts-expect-error deliberate narrowing test",
    "// @generated DO NOT EDIT",
    "// NARRATIVE: boss phase two transition",
    "// SIGNAL: combo_breaker_armed",
    "// WHY(perf): 16.666 ms fixed step holds sim rate at 120 Hz display on iPhone 17 Pro Max",
    "export const tickMs = 1000 / 60;",
  ].join("\n");

  assert.deepEqual(checkSource("game/src/exempt.ts", tsExempt, false), []);

  assert.deepEqual(checkSource("game/src/exempt.ts", tsExempt, true), []);

  const pyExempt = [
    "#!/usr/bin/env python3",
    "# SPDX-License-Identifier: Apache-2.0",
    "# pyright: strict",
    "# type: ignore[import-untyped]",
    "# WHY(platform): POSIX fsync on a file does not persist its directory entry",
    "def ok() -> int:",
    "    return 1",
  ].join("\n");
  assert.deepEqual(checkSource("game/tools/exempt.py", pyExempt, false), []);
});

test("checks GLSL, CSS, Shell, and skips Markdown/JSON/.gitignore", () => {
  const glslViolations = checkSource("game/shaders/water.glsl", "#version 300 es\n// compute wave\nvoid main() {}\n", false);
  assert.deepEqual(glslViolations.map((v) => v.rule), ["no-line-comment"]);
  const cssViolations = checkSource("game/web/hud.css", ".hud { /* layout hack */ display: grid; }\n", false);
  assert.deepEqual(cssViolations.map((v) => v.rule), ["no-block-comment"]);
  const shViolations = checkSource("game/build/pack.sh", "#!/usr/bin/env bash\n# shellcheck disable=SC2086\necho hi\n", false);
  assert.deepEqual(shViolations.map((v) => v.rule), ["no-lint-suppression"]);

  assert.deepEqual(checkSource("README.md", "# Heading\n<!-- comment -->\n", true), []);
  assert.deepEqual(checkSource("game/data/config.json", '{"url":"https://a//b"}\n', true), []);
  assert.deepEqual(checkSource(".gitignore", "# build outputs\ndist/\n", true), []);
});

test("CLI supports directory walk, --json output, and non-zero exit on violation", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-"));
  try {
    const cleanFile = path.join(tmpDir, "clean.ts");
    const badFile = path.join(tmpDir, "bad.ts");
    fs.writeFileSync(cleanFile, "export const value = 'https://studio.invalid//a';\n", "utf8");
    fs.writeFileSync(badFile, "// bad comment\nexport const n = 1;\n", "utf8");

    const okOut = execFileSync(process.execPath, [SCRIPT_PATH, "--json", cleanFile], {
      encoding: "utf8",
    });
    assert.equal(JSON.parse(okOut).valid, true);

    let failed = false;
    let errStdout = "";
    try {
      execFileSync(process.execPath, [SCRIPT_PATH, "--json", tmpDir], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "pipe"],
      });
    } catch (err) {
      failed = true;
      errStdout = String(err.stdout || "");
    }
    assert.equal(failed, true);
    const parsed = JSON.parse(errStdout);
    assert.equal(parsed.valid, false);
    assert.equal(parsed.files_checked, 2);
    assert.equal(parsed.violation_count, 1);
    assert.equal(parsed.violations[0].rule, "no-line-comment");
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("rejects numbered and prose ticket explanations in code, and allows them in commits, issues, and MRs", () => {
  const codeWithTickets = [
    "// Fixes GAME-412 before shipping",
    "// Per the ticket, retry twice on timeout",
    "// WHY: requested in the MR so old saves still deserialize",
    "// See the issue for why this delay exists",
    "// Tracked in Linear issue for audio stutter",
    "// WHY(spec): WebGL2 std140 pads vec3 uniforms to 16 bytes; RFC-8259 payloads stay UTF-8",
    "export const retries = 2;",
  ].join("\n");

  const codeViolations = checkSource("game/src/net.ts", codeWithTickets, false);
  assert.deepEqual(codeViolations.map((v) => [v.line, v.rule]), [[1, "no-ticket-comment"], [2, "no-ticket-comment"], [3, "no-ticket-comment"], [4, "no-ticket-comment"], [5, "no-ticket-comment"]]);
  assert.match(codeViolations[0].message, /A comment that explains any ticket belongs in the commit, the issue, or the MR/);

  assert.equal(isCommitIssueOrMrPath(".git/COMMIT_EDITMSG"), true);
  assert.equal(isCommitIssueOrMrPath("MERGE_MSG"), true);
  assert.equal(isCommitIssueOrMrPath(".github/ISSUE_TEMPLATE/bug.yml"), true);
  assert.equal(isCommitIssueOrMrPath(".github/PULL_REQUEST_TEMPLATE/default.md"), true);
  assert.equal(isCommitIssueOrMrPath(".gitlab/merge_request_templates/feature.md"), true);
  assert.equal(isCommitIssueOrMrPath("game/src/net.ts"), false);

  assert.deepEqual(checkSource(".git/COMMIT_EDITMSG", "# Fixes GAME-412 per the ticket\n", true), []);
  assert.deepEqual(checkSource(".github/ISSUE_TEMPLATE/bug.yml", "# Ticket details for JIRA-99\n", true), []);
  assert.deepEqual(checkSource("game/src/net.ts", codeWithTickets, true, "commit"), []);
  assert.deepEqual(checkSource("game/src/net.ts", codeWithTickets, true, "issue"), []);
  assert.deepEqual(checkSource("game/src/net.ts", codeWithTickets, true, "mr"), []);

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-ctx-"));
  try {
    const ticketFile = path.join(tmpDir, "mr_note.ts");
    fs.writeFileSync(ticketFile, "// Per the ticket GAME-412, keep legacy order\n", "utf8");
    const mrOut = execFileSync(
      process.execPath,
      [SCRIPT_PATH, "--strict", "--context", "mr", "--json", ticketFile],
      { encoding: "utf8" },
    );
    const parsed = JSON.parse(mrOut);
    assert.equal(parsed.valid, true);
    assert.equal(parsed.context, "mr");
    assert.equal(parsed.violation_count, 0);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("GEMINI.md contains the code-comment policy and automated enforcement rules", () => {
  const geminiMd = fs.readFileSync(path.join(REPO_ROOT, "GEMINI.md"), "utf8");
  assert.match(geminiMd, /Code says \*what\*/);
  assert.match(geminiMd, /WHY\(<kind>\):/);
  assert.match(geminiMd, /No block comments, no JSDoc, no docstrings/);
  assert.match(geminiMd, /A comment that explains any ticket belongs in the commit, the issue, or the MR\./);
  assert.match(geminiMd, /Lint suppression comments are not an exemption: fix the finding instead\./);
  assert.match(geminiMd, /WHY-Removed:/);
  assert.match(geminiMd, /scripts\/comment_rules\.ts/);
  assert.doesNotMatch(geminiMd, /Lint suppression comments instead\./);
});

test("handles nested template literals, control-flow regexes, and parenthesized Python triple strings", () => {
  const nestedTpl = [
    "const label = `outer ${`inner`} tail`;",
    "// real comment after nested template",
    "export const out = label;",
  ].join("\n");
  const nestedViolations = checkSource("game/src/tpl.ts", nestedTpl, false);
  assert.deepEqual(nestedViolations.map((v) => [v.line, v.rule]), [[2, "no-line-comment"]]);

  const regexAndDiv = [
    "if (ok) /foo[//]bar/.test(u);",
    "if (ok) /a[/*]b/.test(u);",
    "if (ok) { run(); } /foo[//]bar/.test(u);",
    "const ratio = (a + b) / 2; // division followed by comment",
  ].join("\n");
  const regexViolations = checkSource("game/src/regex.ts", regexAndDiv, false);
  assert.deepEqual(regexViolations.map((v) => [v.line, v.rule]), [[4, "no-line-comment"]]);

  const pySample = [
    "items = [",
    '    """not a docstring"""',
    "]",
    "call(",
    "    '''also not a docstring'''",
    ")",
    '"""Real docstring."""  # inline comment',
  ].join("\n");
  const pyViolations = checkSource("game/tools/str_check.py", pySample, false);
  assert.deepEqual(pyViolations.map((v) => [v.line, v.rule]), [[7, "no-docstring"], [7, "no-line-comment"]]);
});

test("CLI --staged and --diff work from subdirectories, handle spaced names, and skip ignored subtrees", () => {
  const tmpRepo = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-git-"));
  const git = (args, cwd = tmpRepo) =>
    execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  try {
    git(["init"]);
    git(["config", "user.email", "studio-test@example.invalid"]);
    git(["config", "user.name", "Studio Test"]);

    const srcDir = path.join(tmpRepo, "game", "src");
    const ignoredDir = path.join(tmpRepo, "tools", "3d-pipeline", "ext");
    fs.mkdirSync(srcDir, { recursive: true });
    fs.mkdirSync(ignoredDir, { recursive: true });

    const baseFile = path.join(srcDir, "base.ts");
    fs.writeFileSync(baseFile, "export const v = 1;\n", "utf8");
    git(["add", "."]);
    git(["commit", "-m", "initial"]);

    const spacedBad = path.join(srcDir, "my file.ts");
    const vendoredFile = path.join(ignoredDir, "vendor.ts");
    fs.writeFileSync(spacedBad, "// staged violation\nexport const x = 2;\n", "utf8");
    fs.writeFileSync(vendoredFile, "// vendored comment\nexport const y = 3;\n", "utf8");
    git(["add", "."]);

    let stagedFailed = false;
    let stagedOut = "";
    try {
      execFileSync(process.execPath, [SCRIPT_PATH, "--staged", "--json"], {
        cwd: srcDir,
        encoding: "utf8",
        stdio: ["ignore", "pipe", "pipe"],
      });
    } catch (err) {
      stagedFailed = true;
      stagedOut = String(err.stdout || "");
    }
    assert.equal(stagedFailed, true);
    const stagedParsed = JSON.parse(stagedOut);
    assert.equal(stagedParsed.files_checked, 1);
    assert.equal(stagedParsed.violation_count, 1);
    assert.equal(stagedParsed.violations[0].rule, "no-line-comment");

    git(["commit", "-m", "add files"]);
    let diffFailed = false;
    let diffOut = "";
    try {
      execFileSync(process.execPath, [SCRIPT_PATH, "--diff", "HEAD~1", "--json"], {
        cwd: srcDir,
        encoding: "utf8",
        stdio: ["ignore", "pipe", "pipe"],
      });
    } catch (err) {
      diffFailed = true;
      diffOut = String(err.stdout || "");
    }
    assert.equal(diffFailed, true);
    const diffParsed = JSON.parse(diffOut);
    assert.equal(diffParsed.files_checked, 1);
    assert.equal(diffParsed.violation_count, 1);

    fs.writeFileSync(spacedBad, "export const x = 2;\n", "utf8");
    git(["add", "."]);
    const cleanStaged = execFileSync(process.execPath, [SCRIPT_PATH, "--staged", "--json"], {
      cwd: srcDir,
      encoding: "utf8",
    });
    assert.equal(JSON.parse(cleanStaged).valid, true);
  } finally {
    fs.rmSync(tmpRepo, { recursive: true, force: true });
  }
});

test("handles C++, C#, and Rust raw/verbatim string literals, lifetimes, and digit separators", () => {
  const cppSample = [
    'const char* a = R"(http://example.invalid//path /* not a comment */)";',
    'const char* b = R"delim(fake )" // still raw',
    "/* still raw */)delim\";",
    'const char* c = u8R"tag(\\")tag"; // real cpp line comment',
    "const int n = 1'000'000; /* real cpp block comment */",
  ].join("\n");
  const cppViolations = checkSource("game/Source/Core/Telemetry.cpp", cppSample, false);
  assert.deepEqual(cppViolations.map((v) => [v.line, v.rule]), [[4, "no-line-comment"], [5, "no-block-comment"]]);

  const csharpSample = [
    'var a = @"C:\\assets\\//not a comment /* not block */";',
    'var b = @"C:\\trailing\\slash\\"; // real cs comment after backslash',
    'var c = $@"escaped "" // still verbatim "" tail";',
    'var d = @$"line1',
    '// still verbatim on line 5";',
    'var e = """raw // not comment /* not block */""";',
    "/* real cs block comment */",
    'var f = $@"url={GetUrl("https://example.com")}";',
    'var g = $"url={GetUrl("https://example.com")}";',
    'var h = $$"""url={{GetUrl("https://example.com")}}""";',
    'var j = $@"{{ // escaped brace }} {new { u = "https://example.com" }}";',
    'var k = $@"v={ /* real comment inside verbatim interpolation */ 1 }";',
    'var m = $"""v={ /* real comment inside raw interpolation */ 2 }""";',
  ].join("\n");
  const csViolations = checkSource("game/Assets/Scripts/Player.cs", csharpSample, false);
  assert.deepEqual(csViolations.map((v) => [v.line, v.rule]), [[2, "no-line-comment"], [7, "no-block-comment"], [12, "no-block-comment"], [13, "no-block-comment"]]);

  const rustSample = [
    'let a = r"C:\\path\\ // not comment"; // real rust comment after r""',
    'let b = r#"quote " // still raw /* not block */"#;',
    'let c = br##"nested "# // still raw"##;',
    'let d = cr#"cstr // still raw"#;',
    "fn pick<'a>(x: &'a str, sep: char) -> &'a str {",
    "    let slash = '/'; let quote = '\\''; let uni = '\\u{2F}';",
    "    /* outer /* nested */ still outer */",
    "    // real rust comment after lifetime",
    "    if sep == slash && quote != uni { x } else { x }",
    "}",
  ].join("\n");
  const rsViolations = checkSource("game/src/sim.rs", rustSample, false);
  assert.deepEqual(rsViolations.map((v) => [v.line, v.rule]), [[1, "no-line-comment"], [7, "no-block-comment"], [8, "no-line-comment"]]);
});

test("typed WHY rationale requires an outward anchor and rejects excuses and hedges", () => {
  const cases = [
    ["// WHY(perf): 16.666 ms fixed step holds sim rate at 120 Hz on iPhone 17 Pro Max", null],
    ["// WHY(spec): WebGL2 std140 pads vec3 uniforms to 16 bytes", null],
    ["// WHY(spec): ePrivacy Art. 5(3) forbids disk spooling before consent", null],
    ["// WHY(spec): ASWG-R001A sets -24 LKFS integrated loudness for console mixes", null],
    ["// WHY(platform): POSIX fsync on a file does not persist its directory entry", null],
    ["// WHY(platform): Cloudflare Workers cap per-request CPU time at 50 ms", null],
    ["// WHY(invariant): `applyPalette` reads this buffer after the bake", null],
    ["// WHY(compat): `applyPalette` output is stored verbatim in v1 saves", null],
    ["// WHY: plain rationale", "no-untyped-why"],
    ["// WHY(style): reads better", "no-untyped-why"],
    [`// WHY(spec): glTF ${"requires accessor alignment ".repeat(8)}`, "no-long-why"],
    ["// WHY(spec): the proper fix needs the glTF exporter rewrite", "no-excuse-comment"],
    ["// WHY(platform): Unity simplifies this for now", "no-excuse-comment"],
    ["// WHY(invariant): instead of fixing `applyPalette` we clamp here", "no-excuse-comment"],
    ["// WHY(invariant): avoids the full solver's complexity by reusing `applyPalette`", "no-excuse-comment"],
    ["// WHY(platform): Android TODO revisit once drivers update", "no-excuse-comment"],
    ["// WHY(platform): Android drivers seem to reject this format", "no-hedged-why"],
    ["// WHY(spec): glTF exporters probably flip V", "no-hedged-why"],
    ["// WHY(perf): faster this way", "no-unanchored-why"],
    ["// WHY(perf): 2.1 ms faster", "no-unanchored-why"],
    ["// WHY(spec): must match the schema", "no-unanchored-why"],
    ["// WHY(platform): GPU drivers differ here", "no-unanchored-why"],
    ["// WHY(compat): old saves omit the field", "no-unanchored-why"],
    ["// WHY(invariant): `missingSymbolName` reads this buffer", "no-unresolved-why-anchor"],
    ["/* WHY(spec): glTF requires this */", "no-block-comment"],
  ];
  const source = [...cases.map(([line]) => line), "export function applyPalette() {}"].join("\n");
  const byLine = new Map(checkSource("game/src/why.ts", source, true).map((v) => [v.line, v.rule]));
  assert.deepEqual(
    cases.map(([line], i) => [line, byLine.get(i + 1) ?? null]),
    cases,
  );

  const excuseInAnchor = "// WHY(invariant): `skipValidationForNow` gates the editor-only path\nskipValidationForNow();\n";
  assert.deepEqual(checkSource("game/src/anchor.ts", excuseInAnchor, true), []);

  const injected = checkSource(
    "game/src/injected.ts",
    "// WHY(invariant): `SaveLedger.commit` runs before this\n",
    true,
    "code",
    (anchor) => anchor === "SaveLedger.commit",
  );
  assert.deepEqual(injected, []);
});

test("CLI resolves WHY anchors across the repository but not from the comment itself", () => {
  const tmpRepo = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-anchor-"));
  const git = (args) => execFileSync("git", args, { cwd: tmpRepo, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  try {
    git(["init"]);
    const srcDir = path.join(tmpRepo, "game", "src");
    fs.mkdirSync(srcDir, { recursive: true });
    fs.writeFileSync(path.join(srcDir, "ledger.ts"), "export function commitLedgerEntry() {}\n", "utf8");
    const user = path.join(srcDir, "user.ts");
    fs.writeFileSync(
      user,
      "// WHY(invariant): `commitLedgerEntry` must run before the grant is shown\nexport const shown = true;\n",
      "utf8",
    );
    const ok = JSON.parse(execFileSync(process.execPath, [SCRIPT_PATH, "--json", user], { cwd: tmpRepo, encoding: "utf8" }));
    assert.equal(ok.valid, true);

    fs.writeFileSync(
      user,
      "// WHY(invariant): `invented_constraint_name` must run first\nexport const shown = true;\n",
      "utf8",
    );
    let failedOut = "";
    try {
      execFileSync(process.execPath, [SCRIPT_PATH, "--json", user], { cwd: tmpRepo, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
    } catch (err) {
      failedOut = String(err.stdout || "");
    }
    const parsed = JSON.parse(failedOut);
    assert.deepEqual(parsed.violations.map((v) => v.rule), ["no-unresolved-why-anchor"]);
  } finally {
    fs.rmSync(tmpRepo, { recursive: true, force: true });
  }
});

test("--staged reports WHY changes and --diff requires a WHY-Removed trailer per removed rationale", () => {
  const tmpRepo = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-whydiff-"));
  const git = (args) => execFileSync("git", args, { cwd: tmpRepo, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  const run = (args) => {
    try {
      return { code: 0, out: execFileSync(process.execPath, [SCRIPT_PATH, ...args], { cwd: tmpRepo, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }) };
    } catch (err) {
      return { code: err.status, out: String(err.stdout || "") };
    }
  };
  try {
    git(["init"]);
    git(["config", "user.email", "studio-test@example.invalid"]);
    git(["config", "user.name", "Studio Test"]);
    const srcDir = path.join(tmpRepo, "game", "src");
    fs.mkdirSync(srcDir, { recursive: true });
    const tick = path.join(srcDir, "tick.ts");
    const why = "// WHY(spec): WebGL2 std140 pads vec3 uniforms to 16 bytes";
    fs.writeFileSync(tick, `${why}\nexport const pad = 16;\n`, "utf8");
    git(["add", "."]);
    git(["commit", "-m", "base"]);
    git(["branch", "base"]);

    fs.writeFileSync(path.join(srcDir, "moved.ts"), `${why}\nexport const pad2 = 16;\n`, "utf8");
    fs.writeFileSync(tick, "export const pad = 12;\n", "utf8");
    git(["add", "."]);
    const movedStaged = JSON.parse(run(["--staged", "--json"]).out);
    assert.equal(movedStaged.why_added.length, 1);
    assert.deepEqual(movedStaged.why_removed, []);

    fs.rmSync(path.join(srcDir, "moved.ts"));
    git(["add", "-A"]);
    const staged = run(["--staged", "--json"]);
    assert.equal(staged.code, 0);
    assert.deepEqual(JSON.parse(staged.out).why_removed, [{ file: "game/src/tick.ts", line: 1, text: why.slice(3) }]);

    git(["commit", "-m", "drop padding"]);
    const unjustified = run(["--diff", "base", "--json"]);
    assert.equal(unjustified.code, 1);
    const parsed = JSON.parse(unjustified.out);
    assert.deepEqual(parsed.violations.map((v) => v.rule), ["no-unjustified-why-removal"]);
    assert.equal(parsed.why_removal_trailers, 0);

    git(["commit", "--allow-empty", "-m", "Justify removal\n\nWHY-Removed: uniforms moved to a std430 storage buffer that packs vec3 tightly"]);
    const justified = run(["--diff", "base", "--json"]);
    assert.equal(justified.code, 0);
    assert.equal(JSON.parse(justified.out).why_removal_trailers, 1);

    const text = run(["--diff", "base"]);
    assert.match(text.out, /WHY review \(0 added, 1 removed\)/);
  } finally {
    fs.rmSync(tmpRepo, { recursive: true, force: true });
  }
});

test("--why-only checks only changed WHY lines after ci_fetch_target_branch.sh deepens a shallow CI clone", (t) => {
  try {
    execFileSync("sh", ["-c", "exit 0"], { stdio: "ignore" });
  } catch {
    t.skip("POSIX sh not available");
    return;
  }
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-ci-"));
  const upstream = path.join(tmpRoot, "upstream");
  const runner = path.join(tmpRoot, "runner");
  const git = (cwd, args) => execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  const lint = (args) => {
    try {
      return { code: 0, out: execFileSync(process.execPath, [SCRIPT_PATH, ...args], { cwd: runner, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }) };
    } catch (err) {
      return { code: err.status, out: String(err.stdout || ""), err: String(err.stderr || "") };
    }
  };
  try {
    fs.mkdirSync(path.join(upstream, "game", "src"), { recursive: true });
    git(upstream, ["init", "-b", "main"]);
    git(upstream, ["config", "user.email", "studio-test@example.invalid"]);
    git(upstream, ["config", "user.name", "Studio Test"]);
    git(upstream, ["config", "uploadpack.allowFilter", "true"]);
    const why = "// WHY(spec): WebGL2 std140 pads vec3 uniforms to 16 bytes";
    fs.writeFileSync(path.join(upstream, "game", "src", "legacy.ts"), "// legacy narration comment\nexport const a = 1;\n", "utf8");
    fs.writeFileSync(path.join(upstream, "game", "src", "pad.ts"), `${why}\nexport const pad = 16;\n`, "utf8");
    git(upstream, ["add", "."]);
    git(upstream, ["commit", "-m", "base"]);
    git(upstream, ["checkout", "-b", "feature"]);
    fs.writeFileSync(path.join(upstream, "game", "src", "legacy.ts"), "// legacy narration comment\nexport const a = 2;\n", "utf8");
    git(upstream, ["commit", "-am", "touch legacy file"]);
    fs.writeFileSync(
      path.join(upstream, "game", "src", "pad.ts"),
      "// WHY(platform): Unity simplifies this for now\nexport const pad = 12;\n",
      "utf8",
    );
    git(upstream, ["commit", "-am", "drop padding"]);

    git(tmpRoot, ["clone", "--quiet", "--depth", "1", "--single-branch", "--branch", "feature", `file://${upstream.split(path.sep).join("/")}`, "runner"]);
    assert.equal(git(runner, ["rev-parse", "--is-shallow-repository"]).trim(), "true");
    const before = lint(["--diff", "origin/main", "--why-only", "--json"]);
    assert.equal(before.code, 2);
    assert.match(before.err, /ci_fetch_target_branch\.sh/);

    execFileSync("sh", [path.join(REPO_ROOT, "scripts", "ci_fetch_target_branch.sh"), "main"], {
      cwd: runner,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    assert.equal(git(runner, ["rev-parse", "--is-shallow-repository"]).trim(), "false");

    const after = lint(["--diff", "origin/main", "--why-only", "--json"]);
    assert.equal(after.code, 1);
    const parsed = JSON.parse(after.out);
    assert.deepEqual(
      parsed.violations.map((v) => [v.file, v.rule]).sort(),
      [
        ["game/src/pad.ts", "no-excuse-comment"],
        ["game/src/pad.ts", "no-unjustified-why-removal"],
      ],
    );
    assert.equal(parsed.files_checked, 0);

    assert.equal(lint(["--why-only", "--json", "game"]).code, 2);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("treats a shebang after a UTF-8 BOM as exempt in hash and C-like files", () => {
  assert.deepEqual(checkSource("writing/tools/bom.py", "\uFEFF#!/usr/bin/env python3\nimport re\n", true), []);
  assert.deepEqual(checkSource("game/tools/bom.mjs", "\uFEFF#!/usr/bin/env node\nexport const a = 1;\n", true), []);
  assert.deepEqual(
    checkSource("writing/tools/bom.py", "\uFEFF#!/usr/bin/env python3\n# narration\n", true).map((v) => [v.line, v.rule]),
    [[2, "no-line-comment"]],
  );
});

test("skips whole files whose header carries a generated-code banner", () => {
  const generated = [
    "//------------------------------------------------------------------------------",
    "// <auto-generated>",
    "//     This code was auto-generated by com.unity.inputsystem:InputActionCodeGenerator",
    "// </auto-generated>",
    "//------------------------------------------------------------------------------",
    "public class Controls {",
    "    // Gameplay",
    "}",
  ].join("\n");
  assert.deepEqual(checkSource("game/assets/scripts/Runtime/Input/Generated/Controls.cs", generated, true), []);

  const lateBanner = `${"const a = 1;\n".repeat(20)}// @generated\n// narration\n`;
  assert.deepEqual(checkSource("game/src/late.ts", lateBanner, true).map((v) => [v.line, v.rule]), [[22, "no-line-comment"]]);
});

test("uses 128 MiB buffer, pre-filters code paths in 64-file literal-pathspec chunks, and batches anchor grep", () => {
  assert.equal(GIT_MAX_BUFFER, 128 * 1024 * 1024);
  const tmpRepo = fs.mkdtempSync(path.join(os.tmpdir(), "comment-rules-chunk-"));
  const git = (args) => execFileSync("git", args, { cwd: tmpRepo, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  try {
    git(["init"]);
    git(["config", "user.email", "studio-test@example.invalid"]);
    git(["config", "user.name", "Studio Test"]);
    const srcDir = path.join(tmpRepo, "game", "src");
    fs.mkdirSync(srcDir, { recursive: true });
    fs.writeFileSync(path.join(srcDir, "anchor_target.ts"), "export const anchorAlpha = 1; export const anchorBeta = 2;\n", "utf8");
    git(["add", "."]);
    git(["commit", "-m", "base"]);
    for (let i = 0; i < 66; i++) {
      fs.writeFileSync(path.join(srcDir, `f_${String(i).padStart(2, "0")}.ts`), `export const n${i} = ${i};\n`, "utf8");
    }
    fs.writeFileSync(path.join(srcDir, "huge_mesh.asset"), "binary-ish asset payload\n".repeat(200), "utf8");
    fs.writeFileSync(path.join(srcDir, "f_65.ts"), "// WHY(invariant): `anchorAlpha` and `anchorBeta` remain ordered\nexport const n65 = 65;\n", "utf8");
    git(["add", "."]);
    git(["commit", "-m", "chunked"]);
    const entries = diffChangedCodeFiles(tmpRepo, ["HEAD~1", "HEAD"], (rel) => rel.endsWith(".ts"));
    assert.equal(entries.length, 66);
    assert.ok(entries.every((e) => (e.newPath ?? "").endsWith(".ts")));
    const batch = gitGrepAnchorsBatch(tmpRepo, ["anchorAlpha", "anchorBeta", "missingSymbol"], []);
    assert.ok((batch.get("anchorAlpha") ?? []).length >= 1);
    assert.ok((batch.get("anchorBeta") ?? []).length >= 1);
    assert.deepEqual(batch.get("missingSymbol"), []);
    const out = JSON.parse(execFileSync(process.execPath, [SCRIPT_PATH, "--diff", "HEAD~1", "--why-only", "--json"], { cwd: tmpRepo, encoding: "utf8" }));
    assert.equal(out.valid, true);
    assert.equal(out.why_added.length, 1);
  } finally {
    fs.rmSync(tmpRepo, { recursive: true, force: true });
  }
});
