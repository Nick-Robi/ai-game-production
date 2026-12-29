import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const UNSLOP_ROOT = path.join(REPO_ROOT, ".agents", "skills", "unslop-anything");
const DETECT_SCRIPT = path.join(UNSLOP_ROOT, "scripts", "detect.js");

const walkFiles = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true, recursive: true })
    .filter((e) => e.isSymbolicLink() || e.isFile())
    .map((e) => ({ full: path.join(e.parentPath, e.name), isSymlink: e.isSymbolicLink() }));

function runDetect(args, cwd) {
  try {
    const stdout = execFileSync(process.execPath, [DETECT_SCRIPT, ...args], {
      cwd,
      encoding: "utf8",
      stdio: "pipe",
    });
    return { status: 0, stdout, stderr: "" };
  } catch (err) {
    return {
      status: err.status ?? 1,
      stdout: String(err.stdout || ""),
      stderr: String(err.stderr || ""),
    };
  }
}

test("unslop-anything retains MIT license, references, detector, and zero symlinks", () => {
  const requiredFiles = [
    "LICENSE",
    "SKILL.md",
    "scripts/detect.js",
    "scripts/package.json",
    "reference/android.md",
    "reference/chart.md",
    "reference/ios.md",
    "reference/performance.md",
    "reference/report.md",
    "reference/stacks.md",
    "reference/styles.md",
    "reference/tells.md",
    "reference/treatment.md",
    "reference/web.md",
    "reference/styles/editorial.md",
    "reference/styles/ios-native.md",
    "reference/styles/material-you.md",
    "reference/styles/monochrome.md",
  ];
  for (const rel of requiredFiles) {
    assert.ok(
      fs.existsSync(path.join(UNSLOP_ROOT, rel)),
      `Missing required unslop-anything file: ${rel}`,
    );
  }
  const symlinks = walkFiles(UNSLOP_ROOT).filter((entry) => entry.isSymlink);
  assert.deepEqual(symlinks, [], "unslop-anything must contain zero symlinks");
});

test("unslop-anything omits upstream installer, plugin manifests, demo media, and review scrapers", () => {
  const omittedPaths = [
    "bin",
    "research",
    "docs",
    ".claude-plugin",
    ".codex-plugin",
    "agents",
  ];
  for (const rel of omittedPaths) {
    assert.ok(
      !fs.existsSync(path.join(UNSLOP_ROOT, rel)),
      `Omitted upstream path must not exist in vendored skill: ${rel}`,
    );
  }
});

test("unslop-anything detect.js passes node --check and remains read-only offline stdlib", () => {
  execFileSync(process.execPath, ["--check", DETECT_SCRIPT], { stdio: "pipe" });
  const src = fs.readFileSync(DETECT_SCRIPT, "utf8");
  const bannedPatterns = [
    /require\(\s*["'](?:node:)?(?:child_process|http|https|net|dgram|tls|dns|vm|worker_threads)["']\s*\)/,
    /\bfetch\s*\(/,
    /\beval\s*\(/,
    /\bnew\s+Function\s*\(/,
    /\bfs\.(?:writeFile|appendFile|unlink|rm|rmdir|mkdir|rename|copyFile|chmod)/,
  ];
  for (const re of bannedPatterns) {
    assert.ok(!re.test(src), `detect.js must not match forbidden security pattern: ${re}`);
  }
});

test("unslop-anything detect.js lists all 33 rules and discriminates clean vs slop mobile and web fixtures", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "unslop-smoke-"));
  try {
    const listRes = runDetect(["--list-rules", "--json"], tmpDir);
    assert.equal(listRes.status, 0);
    const rules = JSON.parse(listRes.stdout);
    assert.equal(rules.length, 33, `Expected 33 rules, found ${rules.length}`);

    const cleanWebDir = path.join(tmpDir, "clean-web");
    fs.mkdirSync(cleanWebDir, { recursive: true });
    fs.writeFileSync(
      path.join(cleanWebDir, "package.json"),
      JSON.stringify({ dependencies: { react: "19.0.0", "react-dom": "19.0.0" } }),
      "utf8",
    );
    fs.writeFileSync(
      path.join(cleanWebDir, "Settings.tsx"),
      [
        "export function Settings({ onSave }: { onSave: () => void }) {",
        "  return (",
        "    <main>",
        "      <h1>Display Settings</h1>",
        '      <button type="button" onClick={onSave}>Save display settings</button>',
        "    </main>",
        "  );",
        "}",
      ].join("\n"),
      "utf8",
    );
    const cleanWebRes = runDetect([cleanWebDir, "--json"], tmpDir);
    assert.equal(cleanWebRes.status, 0, `Clean web fixture should exit 0: ${cleanWebRes.stdout}`);
    const cleanWebJson = JSON.parse(cleanWebRes.stdout);
    assert.equal(cleanWebJson.filesScanned, 1);
    assert.deepEqual(cleanWebJson.findings, []);

    const slopWebDir = path.join(tmpDir, "slop-web");
    fs.mkdirSync(slopWebDir, { recursive: true });
    fs.writeFileSync(
      path.join(slopWebDir, "package.json"),
      JSON.stringify({ dependencies: { react: "19.0.0", "react-dom": "19.0.0" } }),
      "utf8",
    );
    fs.writeFileSync(
      path.join(slopWebDir, "index.html"),
      '<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">',
      "utf8",
    );
    fs.writeFileSync(
      path.join(slopWebDir, "styles.css"),
      [
        ".hero { background: linear-gradient(135deg, #7c3aed, #ec4899); }",
        "button:focus { outline: none; }",
      ].join("\n"),
      "utf8",
    );
    fs.writeFileSync(
      path.join(slopWebDir, "Card.tsx"),
      [
        "export function Card({ onOpen }: { onOpen: () => void }) {",
        "  return (",
        "    <div onClick={onOpen}>",
        "      <p>Oops! Something went wrong.</p>",
        "    </div>",
        "  );",
        "}",
      ].join("\n"),
      "utf8",
    );
    const slopWebRes = runDetect([slopWebDir, "--json"], tmpDir);
    assert.equal(slopWebRes.status, 2, "Slop web fixture must exit 2");
    const slopWebJson = JSON.parse(slopWebRes.stdout);
    const webRules = new Set(slopWebJson.findings.map((f) => f.rule));
    for (const expected of ["slop-gradient", "focus-removed", "zoom-disabled", "clickable-div", "oops-error"]) {
      assert.ok(webRules.has(expected), `Expected web rule '${expected}' in ${[...webRules].join(", ")}`);
    }

    const failOnCritRes = runDetect([slopWebDir, "--json", "--fail-on", "critical"], tmpDir);
    assert.equal(failOnCritRes.status, 0, "--fail-on critical should report findings without failing");
    const criticalReport = JSON.parse(failOnCritRes.stdout);
    assert.deepEqual(
      criticalReport.findings.map((finding) => finding.rule).sort(),
      slopWebJson.findings.map((finding) => finding.rule).sort(),
    );

    const slopMobileDir = path.join(tmpDir, "slop-mobile");
    fs.mkdirSync(slopMobileDir, { recursive: true });
    fs.writeFileSync(
      path.join(slopMobileDir, "package.json"),
      JSON.stringify({ dependencies: { "react-native": "0.79.0", expo: "53.0.0" } }),
      "utf8",
    );
    fs.writeFileSync(
      path.join(slopMobileDir, "HomeScreen.tsx"),
      [
        'import { ScrollView, Text, TextInput } from "react-native";',
        "export function HomeScreen({ items }: { items: string[] }) {",
        "  return (",
        "    <ScrollView>",
        "      <TextInput placeholder=\"Search\" />",
        "      {items.map((item) => <Text key={item}>{item}</Text>)}",
        "    </ScrollView>",
        "  );",
        "}",
      ].join("\n"),
      "utf8",
    );
    const slopMobileRes = runDetect([slopMobileDir, "--json", "--platform", "mobile"], tmpDir);
    assert.equal(slopMobileRes.status, 2, "Slop mobile fixture must exit 2");
    const mobileRules = new Set(JSON.parse(slopMobileRes.stdout).findings.map((f) => f.rule));
    assert.ok(mobileRules.has("unvirtualized-list"), `Expected unvirtualized-list in ${[...mobileRules].join(", ")}`);
    assert.ok(mobileRules.has("keyboard-cover"), `Expected keyboard-cover in ${[...mobileRules].join(", ")}`);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
