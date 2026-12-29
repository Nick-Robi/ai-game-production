#!/usr/bin/env node
import { changedPaths } from "./comment_rules_paths.ts";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

type RuleCode =
  | "no-line-comment"
  | "no-block-comment"
  | "no-jsdoc"
  | "no-docstring"
  | "no-lint-suppression"
  | "no-ticket-comment"
  | "no-untyped-why"
  | "no-long-why"
  | "no-excuse-comment"
  | "no-hedged-why"
  | "no-unanchored-why"
  | "no-unresolved-why-anchor"
  | "no-unjustified-why-removal";

export type AnchorResolver = (anchor: string, rationale?: string) => boolean;

type Verdict = { rule: RuleCode; message: string };

interface WhyChange {
  file: string;
  line: number;
  text: string;
}

type CommentKind = "line" | "block" | "jsdoc" | "docstring";

export type AuditContext = "code" | "commit" | "issue" | "mr";

interface CommentToken {
  kind: CommentKind;
  line: number;
  column: number;
  raw: string;
  body: string;
}

interface Violation {
  file: string;
  line: number;
  column: number;
  rule: RuleCode;
  message: string;
  snippet: string;
}

interface CliOptions {
  strict: boolean;
  json: boolean;
  staged: boolean;
  diffRef: string | null;
  whyOnly: boolean;
  context: AuditContext;
  paths: string[];
}

type LanguageFamily =
  | "c-js"
  | "c-cpp"
  | "c-csharp"
  | "c-rust"
  | "c-plain"
  | "css"
  | "scss"
  | "python"
  | "hash"
  | "powershell";

const EXT_TO_FAMILY: Record<string, LanguageFamily> = {
  ".ts": "c-js",
  ".tsx": "c-js",
  ".mts": "c-js",
  ".cts": "c-js",
  ".js": "c-js",
  ".jsx": "c-js",
  ".mjs": "c-js",
  ".cjs": "c-js",
  ".glsl": "c-plain",
  ".vert": "c-plain",
  ".frag": "c-plain",
  ".comp": "c-plain",
  ".geom": "c-plain",
  ".tesc": "c-plain",
  ".tese": "c-plain",
  ".hlsl": "c-plain",
  ".hlsli": "c-plain",
  ".wgsl": "c-plain",
  ".gdshader": "c-plain",
  ".gdshaderinc": "c-plain",
  ".cs": "c-csharp",
  ".c": "c-cpp",
  ".h": "c-cpp",
  ".cc": "c-cpp",
  ".cpp": "c-cpp",
  ".cxx": "c-cpp",
  ".hpp": "c-cpp",
  ".hh": "c-cpp",
  ".rs": "c-rust",
  ".zig": "c-plain",
  ".odin": "c-plain",
  ".java": "c-plain",
  ".kt": "c-plain",
  ".swift": "c-plain",
  ".go": "c-plain",
  ".css": "css",
  ".scss": "scss",
  ".less": "scss",
  ".py": "python",
  ".pyi": "python",
  ".gd": "hash",
  ".sh": "hash",
  ".bash": "hash",
  ".zsh": "hash",
  ".ps1": "powershell",
  ".psm1": "powershell",
};

const IGNORED_DIRS = new Set([
  ".git",
  "node_modules",
  "__pycache__",
  ".ruff_cache",
  ".taste-skill",
  ".unslop-anything",
  ".rehab-tmp",
  ".archive",
  "dist",
  "build",
  "Library",
  "Temp",
  "Logs",
  "obj",
  "UserSettings",
]);

const IGNORED_SUBTREES = [
  "tools/3d-pipeline/",
  "tools/gamedev-ecosystem/",
  "tools/rehab/",
  ".agents/skills/deep-research/",
  ".agents/skills/design-taste-frontend/",
  ".agents/skills/emil-design-eng/",
  ".agents/skills/gemini-frontend-design/",
  ".agents/skills/glsl-shader-toolkit/",
  ".agents/skills/godot-export/",
  ".agents/skills/godot-gdscript-headless-testing/",
  ".agents/skills/godot-multiplayer/", ".agents/skills/hd2d-world-builder/",
  ".agents/skills/impeccable/",
  ".agents/skills/make-interfaces-feel-better/",
  ".agents/skills/mcp-builder/",
  ".agents/skills/skill-creator/",
  ".agents/skills/steam-publish/",
  ".agents/skills/threejs-gltf-loading/",
  ".agents/skills/unity-build-pipeline/",
  ".agents/skills/unity-csharp-scripting/",
  ".agents/skills/unreal-cpp-gameplay/",
  ".agents/skills/unreal-niagara/",
  ".agents/skills/unreal-packaging/",
  ".agents/skills/unslop-anything/",
  ".agents/skills/web-design-guidelines/",
  ".agents/skills/webapp-testing/",
];

const LINT_SUPPRESSION_RE =
  /\b(?:eslint-disable(?:-next-line|-line)?|eslint-enable|biome-ignore|oxlint-disable(?:-next-line|-line)?|prettier-ignore|stylelint-disable(?:-next-line|-line)?|pylint\s*:\s*disable|shellcheck\s+disable|nolint|c8\s+ignore|istanbul\s+ignore|v8\s+ignore|pragma\s*:\s*no\s+cover|coverage\s*:\s*ignore|ruff\s*:\s*noqa|flake8\s*:\s*noqa|noqa(?:\s*:|\b)|nosec\b|NOSONAR\b|rubocop\s*:\s*disable|ktlint-disable|swiftlint\s*:\s*disable|@ts-ignore\b)/i;

const TECHNICAL_STANDARD_PREFIXES = new Set([
  "UTF",
  "ISO",
  "RFC",
  "PEP",
  "IEEE",
  "SHA",
  "AES",
  "TLS",
  "SSL",
  "HTTP",
  "HTML",
  "CSS",
  "GLSL",
  "HLSL",
  "WGSL",
  "RGB",
  "RGBA",
  "SRGB",
  "HDR",
  "SDR",
  "ASTC",
  "ETC",
  "BC",
  "DX",
  "VK",
  "GL",
  "ES",
  "ECMA",
  "ASCII",
  "BASE",
  "UUID",
  "ULID",
  "BCP",
  "CLDR",
  "WCAG",
  "XAG",
  "ASWG",
  "EU",
  "US",
  "UK",
  "SPDX",
  "SLSA",
  "OIDC",
  "PKCE",
  "JWT",
  "CORS",
  "CSP",
  "VRAM",
  "CPU",
  "GPU",
  "SIMD",
  "AVX",
  "SSE",
  "NEON",
  "ARM",
  "X86",
  "LOD",
  "PBR",
  "RTX",
  "RDNA",
  "SM",
  "API",
  "SDK",
  "CLI",
  "ABI",
  "ELF",
  "GLTF",
  "GLB",
  "C2PA",
  "AB",
  "SC",
  "STD",
  "VEC",
  "MAT",
  "FP",
  "BF",
]);

const TICKET_REF_RE =
  /(?:\b(?:PR|MR|issue|ticket|bug|jira|linear|fixes|closes|resolves|refs?)\s*(?:[:#!-]\s*|\s+)(?:[A-Z]{2,10}-)?\d+\b|(?:^|[\s(])(?:GH-\d+|GL-\d+|#[1-9]\d{1,6}|![1-9]\d{1,6})(?=$|[\s),.;:])|https?:\/\/\S+\/(?:issues|pull|pulls|merge_requests|browse\/[A-Z]+-)\d+)/i;

const TICKET_PROSE_RE =
  /(?:\b(?:per|from|see|for|in|tracked\s+in|requested\s+in|discussed\s+in|mentioned\s+in|linked\s+in|explained\s+in|filed\s+in|opened\s+in|addressed\s+in|closed\s+by|fixed\s+by|fixes|resolves|workaround\s+for)\s+(?:a\s+|the\s+|this\s+|that\s+|our\s+|jira\s+|linear\s+|github\s+|gitlab\s+)?(?:ticket|issue|mr|pr|merge\s+request|pull\s+request|bug\s+report)\b|\b(?:jira|linear|bugzilla|youtrack|shortcut|asana|trello)\s+(?:ticket|issue|card|task|story|epic|link)\b|\b(?:ticket|issue|mr|pr)\s+(?:context|details|explanation|notes|background|workaround|requirement|description)\b)/i;

const TRACKER_KEY_RE = /\b([A-Z][A-Z0-9]{1,9})-(\d+)\b/g;

const COMMIT_ISSUE_MR_BASENAMES = new Set([
  "commit_editmsg",
  "merge_msg",
  "squash_msg",
  "tag_editmsg",
  ".gitmessage",
  "pull_request_template",
  "merge_request_template",
  "issue_template",
]);

const COMMIT_ISSUE_MR_PATH_RE =
  /(?:^|\/)(?:\.github\/(?:issue_template|pull_request_template)(?:\/|\.)|\.gitlab\/(?:issue_templates|merge_request_templates)\/|(?:commit|merge|squash|tag)_editmsg$|\.gitmessage$)/i;

function isTicketExplanation(body: string): boolean {
  if (TICKET_REF_RE.test(body) || TICKET_PROSE_RE.test(body)) {
    return true;
  }
  TRACKER_KEY_RE.lastIndex = 0;
  let match = TRACKER_KEY_RE.exec(body);
  while (match !== null) {
    if (!TECHNICAL_STANDARD_PREFIXES.has(match[1])) {
      return true;
    }
    match = TRACKER_KEY_RE.exec(body);
  }
  return false;
}

export function isCommitIssueOrMrPath(filePath: string): boolean {
  const normalized = normalizePosix(filePath);
  const base = path.basename(normalized).toLowerCase();
  const baseNoExt = base.replace(/\.[^.]+$/, "");
  if (COMMIT_ISSUE_MR_BASENAMES.has(base) || COMMIT_ISSUE_MR_BASENAMES.has(baseNoExt)) {
    return true;
  }
  return COMMIT_ISSUE_MR_PATH_RE.test(normalized);
}

const TYPE_DIRECTIVE_RE =
  /^(?:\/\s*<reference\b|@ts-check\b|@ts-nocheck\b|@ts-expect-error\b|type\s*:\s*ignore\b|pyright\s*:\s*|mypy\s*:\s*)/i;

const NARRATIVE_SIGNAL_RE =
  /^(?:NARRATIVE\s*:|SIGNAL\s*:|BEAT\s*:|CUE\s*:|@narrative\b|@signal\b)/;

const GENERATED_BANNER_RE =
  /(?:@generated\b|\bDO NOT EDIT\b|\bGenerated by\b|\bAuto-generated\b)/i;

const GENERATED_FILE_HEADER_LINES = 15;

const LEGAL_NOTICE_RE =
  /(?:SPDX-License-Identifier\s*:|\bCopyright\b|\bLicensed under\b|\bAll rights reserved\b|\bPermission is hereby granted\b|\bMIT License\b|\bApache License\b)/i;

const WHY_LEAD_RE = /^WHY\b/;

const WHY_TYPED_RE = /^WHY\((spec|platform|perf|invariant|compat)\)\s*:\s*(\S.*)$/;

const WHY_MAX_CHARS = 160;

const WHY_ANCHOR_RE = /`([^`\s]{3,})`/g;

const WHY_EXCUSE_RE =
  /(?:\bwork[\s-]?arounds?\b|\bworks?\s+around\b|\bworked\s+around\b|\bhack(?:s|y|ed|ish)?\b|\bkludge|\bband[\s-]?aid\b|\btemporar(?:y|ily)\b|\bfor\s+now\b|\bfor\s+the\s+time\s+being\b|\bsimplif(?:y|ies|ied|ying|ication)\b|\bsimpler\b|\beasier\b|\bquick(?:er|ly)?\s+(?:fix|win|path|way|patch)\b|\bstub(?:s|bed)?\b|\bplaceholder\b|\bgood\s+enough\b|\bnot\s+ideal\b|\bsuboptimal\b|\b(?:TODO|FIXME|XXX|HACK)\b|\bin\s+(?:a\s+)?(?:future|follow[\s-]?up)\b|\b(?:fix|clean|handle|revisit|address|tidy|sort)(?:ed|ing)?\s+(?:(?:it|this|that)\s+)?(?:later|eventually|someday)\b|\beventually\b|\bsomeday\b|\buntil\s+(?:we|someone|upstream|the\s+(?:real|proper|full)|it\s+is|this\s+is)\b|\b(?:proper|correct|real|full|right|clean)\s+(?:fix|solution|implementation|approach|way|support)\b|\b(?:too|overly|unnecessar(?:y|ily))\s+(?:complex|complicated|hard|expensive\s+to\s+(?:write|build|implement))\b|\beffort\b|\bcomplexity\b|\b(?:full|complete|general|generic)\s+(?:fix|solution|implementation|approach|solver|version|path|pipeline|support)\b|\bavoid(?:s|ing)?\s+(?:a\s+|the\s+)?(?:full|complete|general|real|proper|correct)\b|\bavoid(?:s|ing)?\s+(?:a\s+|the\s+)?(?:rewrite|refactor(?:ing)?|changing|touching|rewriting|migrating)\b|\binstead\s+of\s+(?:fixing|implementing|handling|supporting|migrating|refactoring)\b|\bout\s+of\s+scope\b|\bscope\s+creep\b|\bMVP\b|\bprototype\b|\bunblock(?:s|ed|ing)?\b|\bminimal\s+(?:fix|change|version|implementation|patch)\b|\bnot\s+(?:yet\s+)?(?:implemented|handled)\b|\bnot\s+yet\s+supported\b|\bskip(?:s|ped|ping)?\s+(?:the\s+)?(?:validation|checks?|tests?|verification|assertions?)\b|\bsilenc(?:e|es|ed|ing)\s+(?:the\s+)?(?:warnings?|errors?|exceptions?|lint)\b|\bmock(?:s|ed)?\b|\bfake\b|\bdummy\b)/i;

const WHY_HEDGE_RE =
  /\b(?:probably|presumably|seems?|seemed|appears?\s+to|hopefully|maybe|might|perhaps|possibly|likely|apparently|supposedly|I\s+think|we\s+think|I\s+believe|not\s+sure|unclear|should\s+(?:be\s+(?:fine|ok(?:ay)?|safe)|work))\b/i;

const WHY_STANDARD_RE =
  /(?:\bstd1[34]0\b|\bstd430\b|\bglTF\b|\bGLB\b|\bKTX2?\b|\bBasis(?:U| Universal)?\b|\bSPIR-?V\b|\bWGSL\b|\bGLSL\b|\bHLSL\b|\bMSL\b|\bSlang\b|\bRFC[\s-]?\d+|\bIEEE[\s-]?\d+|\bISO(?:\/IEC)?[\s-]?\d+|\bECMA-?\d+|\bES20\d\d\b|\bUnicode\b|\bUTF-?(?:8|16|32)\b|\bASCII\b|\bBOM\b|\bsRGB\b|\bCIELAB\b|\bCIEDE2000\b|ΔE|\bAPCA\b|\bOpenXR\b|\bOpenGL\b|\bVulkan\b|\bJSON(?:\s+Schema)?\b|\bYAML\b|\bTOML\b|\bCSV\b|\bSQL(?:ite)?\b|\bPOSIX\b|\bPEP\s?\d+|\bC\+\+\s?\d\d|\bC#\s?\d+|\bW3C\b|\bWCAG\b|\bBCP[\s-]?47\b|\bCLDR\b|\bICU\b|\bMF2\b|\bWebGL\s?2?\b|\bWebGPU\b|\bHTTP\/?\d?\b|\bTLS\b|\bOAuth\s?\d?\b|\bJWT\b|\bSemVer\b|\bFBX\b|\bUSDZ?\b|\bPNG\b|\bWAV\b|\bOpus\b|\bEXR\b|\bDDS\b|\bASTC\b|\bBC[1-7]\b|\bETC2\b|\bITU(?:-R)?\b|\bBT\.\d+|\bRec\.?\s?\d+|\bASWG(?:-R\d+)?\b|\bSPDX\b|\bSLSA\b|\bC2PA\b|\bOCI\b|\bGDPR\b|\bePrivacy\b|\bCOPPA\b|\bCCPA\b|\bDSA\b|\bEAA\b|\bCVAA\b|\bArt\.\s?\d+|\bSHA-?(?:1|256|512)\b|\bCRC32C?\b|\bXXH3\b|\bzstd\b|\bgzip\b|\bFlatBuffers\b|\bProtobuf\b|\bELF\b|\bABI\b|§\s?\d)/i;

const WHY_PLATFORM_RE =
  /(?:\bWindows\b|\bmacOS\b|\biOS\b|\biPadOS\b|\bAndroid\b|\bLinux\b|\bPOSIX\b|\bMetal\b|\bVulkan\b|\bD3D1[12]\b|\bDirectX\b|\bDX1[12]\b|\bWebGL\s?2?\b|\bWebGPU\b|\bOpenGL(?:\s?ES)?\b|\bGLES\d?\b|\bUnity\b|\bIL2CPP\b|\bMono\b|\bBurst\b|\bBlender\b|\bVork\b|\bNode(?:\.js)?\b|\bCPython\b|\bPython\b|\bSafari\b|\bWebKit\b|\bChrom(?:e|ium)\b|\bFirefox\b|\bCloudflare\b|\bWorkers\b|\bElectron\b|\bTauri\b|\bWASM\b|\bWebAssembly\b|\bSteam(?:\s?Deck)?\b|\bPlayStation\b|\bPS[45]\b|\bXbox\b|\bSwitch\b|\bRTX\b|\bNVIDIA\b|\bAMD\b|\bIntel\b|\bApple\b|\bM[1-4](?:\s?(?:Pro|Max|Ultra))?\b|\biPhone\b|\bAdreno\b|\bMali\b|\bSnapdragon\b|\bAYN\b|\bARM64\b|\bx86(?:-64)?\b|\bNTFS\b|\bAPFS\b|\bext4\b|\bMSVC\b|\bClang\b|\bGCC\b|\bXcode\b|\bGradle\b|\bPowerShell\b|\bBash\b|\bGodot\b|\bUnreal\b)/i;

const WHY_PERF_MEASURE_RE =
  /\d[\d.,]*\s?(?:ns|µs|us|ms|s|sec|fps|Hz|[KMG]i?B|B|bytes|%|x|×|allocs?|allocations|draw\s?calls|frames|cycles|tris|triangles|verts|vertices)(?![A-Za-z])/i;

const WHY_REMOVAL_TRAILER_RE = /^WHY-Removed\s*:\s*\S/gim;

function countOccurrences(haystack: string, needle: string): number {
  let count = 0;
  let idx = haystack.indexOf(needle);
  while (idx !== -1) {
    count++;
    idx = haystack.indexOf(needle, idx + needle.length);
  }
  return count;
}

function sameFileResolver(source: string): AnchorResolver {
  return (anchor, rationale = "") => countOccurrences(source, anchor) > countOccurrences(rationale, anchor);
}

function classifyWhy(body: string, resolveAnchor: AnchorResolver): Verdict | null {
  const typed = WHY_TYPED_RE.exec(body);
  if (!typed) {
    return {
      rule: "no-untyped-why",
      message: "Rationale must be one line of 'WHY(<kind>): <fact>' with kind spec|platform|perf|invariant|compat.",
    };
  }
  if (body.length > WHY_MAX_CHARS) {
    return {
      rule: "no-long-why",
      message: `WHY rationale must fit on one line of at most ${WHY_MAX_CHARS} characters; state the constraint, not the history.`,
    };
  }
  const kind = typed[1];
  const reason = typed[2];
  const prose = reason.replace(/`[^`]*`/g, " ");
  if (WHY_EXCUSE_RE.test(prose)) {
    return {
      rule: "no-excuse-comment",
      message: "WHY must name an outside constraint, never a shortcut, deferral, or cost of doing it properly; fix the code or report the gap.",
    };
  }
  if (WHY_HEDGE_RE.test(prose)) {
    return {
      rule: "no-hedged-why",
      message: "WHY must state a verified fact; hedged rationale means the constraint is unconfirmed.",
    };
  }
  if (kind === "spec" && !WHY_STANDARD_RE.test(reason)) {
    return {
      rule: "no-unanchored-why",
      message: "WHY(spec) must name the external standard or format that imposes the constraint.",
    };
  }
  if (kind === "platform" && !WHY_PLATFORM_RE.test(reason)) {
    return {
      rule: "no-unanchored-why",
      message: "WHY(platform) must name the OS, API, engine, runtime, or device that imposes the constraint.",
    };
  }
  if (kind === "perf" && !(WHY_PERF_MEASURE_RE.test(reason) && WHY_PLATFORM_RE.test(reason))) {
    return {
      rule: "no-unanchored-why",
      message: "WHY(perf) must give a measured number with a unit and the target it was measured on.",
    };
  }
  if (kind === "invariant" || kind === "compat") {
    const anchors = [...reason.matchAll(WHY_ANCHOR_RE)].map((m) => m[1]);
    if (anchors.length === 0) {
      return {
        rule: "no-unanchored-why",
        message: `WHY(${kind}) must name the code, schema, or file it depends on in backticks.`,
      };
    }
    const missing = anchors.filter((anchor) => !resolveAnchor(anchor, body));
    if (missing.length > 0) {
      return {
        rule: "no-unresolved-why-anchor",
        message: `WHY(${kind}) anchor not found outside this comment: ${missing.map((a) => `\`${a}\``).join(", ")}.`,
      };
    }
  }
  return null;
}

const REGEX_PREV_KEYWORDS = new Set([
  "return",
  "case",
  "throw",
  "in",
  "of",
  "typeof",
  "void",
  "delete",
  "await",
  "yield",
  "new",
  "do",
  "else",
]);

const CONTROL_PAREN_KEYWORDS = new Set(["if", "while", "for", "with"]);

const BLOCK_BRACE_KEYWORDS = new Set(["else", "do", "try", "finally"]);

function isPyPrefixChar(ch: string): boolean {
  return (
    ch === "r" ||
    ch === "R" ||
    ch === "u" ||
    ch === "U" ||
    ch === "b" ||
    ch === "B" ||
    ch === "f" ||
    ch === "F"
  );
}

function pyStringPrefixLen(source: string, idx: number): number {
  const n = source.length;
  if (idx >= n) {
    return 0;
  }
  if (source[idx] === '"' || source[idx] === "'") {
    return 0;
  }
  if (idx > 0 && /[A-Za-z0-9_]/.test(source[idx - 1])) {
    return 0;
  }
  if (isPyPrefixChar(source[idx])) {
    if (idx + 1 < n && (source[idx + 1] === '"' || source[idx + 1] === "'")) {
      return 1;
    }
    if (
      idx + 2 < n &&
      isPyPrefixChar(source[idx + 1]) &&
      (source[idx + 2] === '"' || source[idx + 2] === "'")
    ) {
      return 2;
    }
  }
  return 0;
}

function normalizePosix(p: string): string {
  return p.split(path.sep).join("/");
}

function getLanguageFamily(filePath: string): LanguageFamily | null {
  const base = path.basename(filePath).toLowerCase();
  if (base === ".gitignore" || isCommitIssueOrMrPath(filePath)) {
    return null;
  }
  const ext = path.extname(filePath).toLowerCase();
  return EXT_TO_FAMILY[ext] ?? null;
}

function matchCppRawStringStart(
  source: string,
  idx: number,
): { prefixLen: number; closingSeq: string } | null {
  if (idx > 0 && /[A-Za-z0-9_]/.test(source[idx - 1])) {
    return null;
  }
  let rEnd = -1;
  if (source.startsWith('u8R"', idx)) {
    rEnd = idx + 4;
  } else if (
    source.startsWith('uR"', idx) ||
    source.startsWith('UR"', idx) ||
    source.startsWith('LR"', idx)
  ) {
    rEnd = idx + 3;
  } else if (source.startsWith('R"', idx)) {
    rEnd = idx + 2;
  } else {
    return null;
  }
  const limit = Math.min(source.length, rEnd + 17);
  for (let p = rEnd; p < limit; p++) {
    const c = source[p];
    if (c === "(") {
      const delim = source.slice(rEnd, p);
      return { prefixLen: p + 1 - idx, closingSeq: `)${delim}"` };
    }
    if (
      c === ")" ||
      c === "\\" ||
      c === " " ||
      c === "\t" ||
      c === "\r" ||
      c === "\n" ||
      c === "\v" ||
      c === "\f"
    ) {
      return null;
    }
  }
  return null;
}

function matchCSharpVerbatimStart(
  source: string,
  idx: number,
): { prefixLen: number; interpolated: boolean } | null {
  if (source[idx] === "@" && source[idx + 1] === '"') {
    return { prefixLen: 2, interpolated: false };
  }
  if (
    ((source[idx] === "$" && source[idx + 1] === "@") ||
      (source[idx] === "@" && source[idx + 1] === "$")) &&
    source[idx + 2] === '"'
  ) {
    return { prefixLen: 3, interpolated: true };
  }
  return null;
}

function matchCSharpRawStringStart(
  source: string,
  idx: number,
): { prefixLen: number; closingSeq: string; dollarCount: number } | null {
  let p = idx;
  let dollarCount = 0;
  if (source[p] === "$") {
    if (idx > 0 && /[A-Za-z0-9_]/.test(source[idx - 1])) {
      return null;
    }
    while (p < source.length && source[p] === "$") {
      dollarCount++;
      p++;
    }
  }
  if (source[p] !== '"') {
    return null;
  }
  let q = p;
  while (q < source.length && source[q] === '"') {
    q++;
  }
  const qCount = q - p;
  if (qCount < 3) {
    return null;
  }
  return { prefixLen: q - idx, closingSeq: '"'.repeat(qCount), dollarCount };
}

function matchRustRawStringStart(
  source: string,
  idx: number,
): { prefixLen: number; closingSeq: string } | null {
  if (idx > 0 && /[A-Za-z0-9_]/.test(source[idx - 1])) {
    return null;
  }
  let p = idx;
  if ((source[p] === "b" || source[p] === "c") && source[p + 1] === "r") {
    p += 2;
  } else if (source[p] === "r") {
    p += 1;
  } else {
    return null;
  }
  let hashes = 0;
  while (p < source.length && source[p] === "#") {
    hashes++;
    p++;
  }
  if (source[p] !== '"') {
    return null;
  }
  return { prefixLen: p + 1 - idx, closingSeq: `"${"#".repeat(hashes)}` };
}

function matchRustCharLiteralLen(source: string, idx: number): number {
  const n = source.length;
  if (idx + 2 >= n || source[idx] !== "'") {
    return 0;
  }
  const next = source[idx + 1];
  if (next === "\r" || next === "\n" || next === "'") {
    return 0;
  }
  if (next === "\\") {
    if (idx + 3 >= n) {
      return 0;
    }
    const esc = source[idx + 2];
    if (esc === "x") {
      if (
        idx + 5 < n &&
        /[0-9A-Fa-f]/.test(source[idx + 3]) &&
        /[0-9A-Fa-f]/.test(source[idx + 4]) &&
        source[idx + 5] === "'"
      ) {
        return 6;
      }
      return 0;
    }
    if (esc === "u" && source[idx + 3] === "{") {
      let p = idx + 4;
      while (p < n && /[0-9A-Fa-f_]/.test(source[p])) {
        p++;
      }
      if (p > idx + 4 && p + 1 < n && source[p] === "}" && source[p + 1] === "'") {
        return p + 2 - idx;
      }
      return 0;
    }
    return source[idx + 3] === "'" ? 4 : 0;
  }
  const code = source.charCodeAt(idx + 1);
  if (code >= 0xd800 && code <= 0xdbff && idx + 3 < n && source[idx + 3] === "'") {
    return 4;
  }
  return source[idx + 2] === "'" ? 3 : 0;
}

type CSharpInterpMode =
  | { kind: "regular"; braceDepth: number }
  | { kind: "verbatim"; braceDepth: number }
  | { kind: "raw"; closingSeq: string; dollarCount: number; braceDepth: number };

type CLikeFamily = "c-js" | "c-cpp" | "c-csharp" | "c-rust" | "c-plain" | "css" | "scss";

function scanCLike(source: string, family: CLikeFamily): CommentToken[] {
  const tokens: CommentToken[] = [];
  const allowLine = family !== "css";
  const allowRegex = family === "c-js";
  const allowTemplate = family === "c-js";
  const n = source.length;

  let i = 0;
  let line = 1;
  let col = 1;
  let regexAllowed = true;
  let expectBlockBrace = true;
  let lastWord = "";
  const templateBraceDepths: number[] = [];
  const csInterpStack: CSharpInterpMode[] = [];
  const parenIsControlFlow: boolean[] = [];
  const braceIsBlock: boolean[] = [];

  const advance = (count = 1): void => {
    for (let k = 0; k < count && i < n; k++) {
      if (source[i] === "\n") {
        line++;
        col = 1;
      } else {
        col++;
      }
      i++;
    }
  };

  const scanCSharpInterpolatedSegment = (mode: CSharpInterpMode): boolean => {
    if (mode.kind === "regular") {
      while (i < n) {
        if (source[i] === "\\") {
          advance(2);
        } else if (source[i] === '"') {
          advance(1);
          return false;
        } else if (source[i] === "{") {
          if (source[i + 1] === "{") {
            advance(2);
          } else {
            advance(1);
            mode.braceDepth = 1;
            return true;
          }
        } else if (source[i] === "}" && source[i + 1] === "}") {
          advance(2);
        } else {
          advance(1);
        }
      }
      return false;
    }
    if (mode.kind === "verbatim") {
      while (i < n) {
        if (source[i] === '"') {
          if (source[i + 1] === '"') {
            advance(2);
          } else {
            advance(1);
            return false;
          }
        } else if (source[i] === "{") {
          if (source[i + 1] === "{") {
            advance(2);
          } else {
            advance(1);
            mode.braceDepth = 1;
            return true;
          }
        } else if (source[i] === "}" && source[i + 1] === "}") {
          advance(2);
        } else {
          advance(1);
        }
      }
      return false;
    }
    while (i < n) {
      if (source.startsWith(mode.closingSeq, i)) {
        advance(mode.closingSeq.length);
        return false;
      }
      if (source[i] === "{") {
        let openCount = 0;
        while (i + openCount < n && source[i + openCount] === "{") {
          openCount++;
        }
        advance(openCount);
        if (openCount >= mode.dollarCount) {
          mode.braceDepth = 1;
          return true;
        }
      } else {
        advance(1);
      }
    }
    return false;
  };

  const scanTemplateSegment = (): void => {
    while (i < n && source[i] !== "`") {
      if (source[i] === "\\") {
        advance(2);
      } else if (source[i] === "$" && source[i + 1] === "{") {
        advance(2);
        templateBraceDepths.push(1);
        regexAllowed = true;
        expectBlockBrace = false;
        lastWord = "";
        return;
      } else {
        advance();
      }
    }
    if (i < n && source[i] === "`") {
      advance();
      regexAllowed = false;
      expectBlockBrace = false;
      lastWord = "";
    }
  };

  if (source.startsWith("#!", source.charCodeAt(0) === 0xfeff ? 1 : 0)) {
    const nl = source.indexOf("\n");
    advance(nl === -1 ? n : nl + 1);
  }

  while (i < n) {
    const ch = source[i];
    const next = i + 1 < n ? source[i + 1] : "";

    if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
      advance();
      continue;
    }

    if (family === "c-cpp") {
      const cppRaw = matchCppRawStringStart(source, i);
      if (cppRaw !== null) {
        advance(cppRaw.prefixLen);
        const endIdx = source.indexOf(cppRaw.closingSeq, i);
        advance(endIdx === -1 ? n - i : endIdx + cppRaw.closingSeq.length - i);
        regexAllowed = false;
        expectBlockBrace = false;
        lastWord = "";
        continue;
      }
    }

    if (family === "c-csharp") {
      const csRaw = matchCSharpRawStringStart(source, i);
      if (csRaw !== null) {
        advance(csRaw.prefixLen);
        if (csRaw.dollarCount === 0) {
          const endIdx = source.indexOf(csRaw.closingSeq, i);
          advance(endIdx === -1 ? n - i : endIdx + csRaw.closingSeq.length - i);
          regexAllowed = false;
          expectBlockBrace = false;
          lastWord = "";
        } else {
          const mode: CSharpInterpMode = {
            kind: "raw",
            closingSeq: csRaw.closingSeq,
            dollarCount: csRaw.dollarCount,
            braceDepth: 0,
          };
          if (scanCSharpInterpolatedSegment(mode)) {
            csInterpStack.push(mode);
            regexAllowed = true;
            expectBlockBrace = false;
            lastWord = "";
          } else {
            regexAllowed = false;
            expectBlockBrace = false;
            lastWord = "";
          }
        }
        continue;
      }
      const verb = matchCSharpVerbatimStart(source, i);
      if (verb !== null) {
        advance(verb.prefixLen);
        if (!verb.interpolated) {
          while (i < n) {
            if (source[i] === '"') {
              if (source[i + 1] === '"') {
                advance(2);
              } else {
                advance(1);
                break;
              }
            } else {
              advance(1);
            }
          }
          regexAllowed = false;
          expectBlockBrace = false;
          lastWord = "";
        } else {
          const mode: CSharpInterpMode = { kind: "verbatim", braceDepth: 0 };
          if (scanCSharpInterpolatedSegment(mode)) {
            csInterpStack.push(mode);
            regexAllowed = true;
            expectBlockBrace = false;
            lastWord = "";
          } else {
            regexAllowed = false;
            expectBlockBrace = false;
            lastWord = "";
          }
        }
        continue;
      }
      if (ch === "$" && next === '"') {
        advance(2);
        const mode: CSharpInterpMode = { kind: "regular", braceDepth: 0 };
        if (scanCSharpInterpolatedSegment(mode)) {
          csInterpStack.push(mode);
          regexAllowed = true;
          expectBlockBrace = false;
          lastWord = "";
        } else {
          regexAllowed = false;
          expectBlockBrace = false;
          lastWord = "";
        }
        continue;
      }
      if (csInterpStack.length > 0 && ch === "{") {
        csInterpStack[csInterpStack.length - 1].braceDepth++;
        braceIsBlock.push(expectBlockBrace);
        advance(1);
        regexAllowed = true;
        expectBlockBrace = true;
        lastWord = "";
        continue;
      }
      if (csInterpStack.length > 0 && ch === "}") {
        const top = csInterpStack[csInterpStack.length - 1];
        top.braceDepth--;
        if (top.braceDepth === 0) {
          if (top.kind === "raw") {
            let closeCount = 0;
            while (closeCount < top.dollarCount && i + closeCount < n && source[i + closeCount] === "}") {
              closeCount++;
            }
            advance(closeCount);
          } else {
            advance(1);
          }
          if (!scanCSharpInterpolatedSegment(top)) {
            csInterpStack.pop();
            regexAllowed = false;
            expectBlockBrace = false;
            lastWord = "";
          } else {
            regexAllowed = true;
            expectBlockBrace = false;
            lastWord = "";
          }
        } else {
          advance(1);
          const closedBlock = braceIsBlock.pop() ?? false;
          regexAllowed = closedBlock;
          expectBlockBrace = closedBlock;
          lastWord = "";
        }
        continue;
      }
    }

    if (family === "c-rust") {
      const rustRaw = matchRustRawStringStart(source, i);
      if (rustRaw !== null) {
        advance(rustRaw.prefixLen);
        const endIdx = source.indexOf(rustRaw.closingSeq, i);
        advance(endIdx === -1 ? n - i : endIdx + rustRaw.closingSeq.length - i);
        regexAllowed = false;
        expectBlockBrace = false;
        lastWord = "";
        continue;
      }
      if (ch === "'") {
        const charLen = matchRustCharLiteralLen(source, i);
        if (charLen > 0) {
          advance(charLen);
          regexAllowed = false;
          expectBlockBrace = false;
          lastWord = "";
          continue;
        }
        advance();
        regexAllowed = false;
        expectBlockBrace = false;
        lastWord = "";
        continue;
      }
    }

    if (ch === '"' || ch === "'") {
      const quote = ch;
      advance();
      while (i < n && source[i] !== quote) {
        if (source[i] === "\\") {
          advance(2);
        } else {
          advance();
        }
      }
      if (i < n) {
        advance();
      }
      regexAllowed = false;
      expectBlockBrace = false;
      lastWord = "";
      continue;
    }

    if (allowTemplate && ch === "`") {
      advance();
      scanTemplateSegment();
      continue;
    }

    if (templateBraceDepths.length > 0 && ch === "{") {
      templateBraceDepths[templateBraceDepths.length - 1]++;
      braceIsBlock.push(expectBlockBrace);
      advance();
      regexAllowed = true;
      expectBlockBrace = true;
      lastWord = "";
      continue;
    }

    if (templateBraceDepths.length > 0 && ch === "}") {
      templateBraceDepths[templateBraceDepths.length - 1]--;
      advance();
      if (templateBraceDepths[templateBraceDepths.length - 1] === 0) {
        templateBraceDepths.pop();
        scanTemplateSegment();
      } else {
        const closedBlock = braceIsBlock.pop() ?? false;
        regexAllowed = closedBlock;
        expectBlockBrace = closedBlock;
        lastWord = "";
      }
      continue;
    }

    if (allowLine && ch === "/" && next === "/") {
      const startIdx = i;
      const startLine = line;
      const startCol = col;
      advance(2);
      while (i < n && source[i] !== "\n") {
        advance();
      }
      const raw = source.slice(startIdx, i);
      tokens.push({
        kind: "line",
        line: startLine,
        column: startCol,
        raw,
        body: raw.slice(2).trim(),
      });
      continue;
    }

    if (ch === "/" && next === "*") {
      const startIdx = i;
      const startLine = line;
      const startCol = col;
      advance(2);
      if (family === "c-rust") {
        let depth = 1;
        while (i < n && depth > 0) {
          if (source[i] === "/" && source[i + 1] === "*") {
            depth++;
            advance(2);
          } else if (source[i] === "*" && source[i + 1] === "/") {
            depth--;
            advance(2);
          } else {
            advance();
          }
        }
      } else {
        while (i < n && !(source[i] === "*" && source[i + 1] === "/")) {
          advance();
        }
        if (i < n) {
          advance(2);
        }
      }
      const raw = source.slice(startIdx, i);
      const isJsdoc = raw.startsWith("/**") && !raw.startsWith("/***") && raw.length >= 5;
      const inner = raw.slice(isJsdoc ? 3 : 2, raw.endsWith("*/") ? -2 : raw.length);
      const cleanedBody = inner
        .split(/\r?\n/)
        .map((ln) => ln.replace(/^\s*\*\s?/, "").trim())
        .filter((ln) => ln.length > 0)
        .join(" ");
      tokens.push({
        kind: isJsdoc ? "jsdoc" : "block",
        line: startLine,
        column: startCol,
        raw,
        body: cleanedBody,
      });
      continue;
    }

    if (allowRegex && ch === "/" && regexAllowed) {
      advance();
      let inClass = false;
      while (i < n) {
        if (source[i] === "\\") {
          advance(2);
          continue;
        }
        if (source[i] === "[") {
          inClass = true;
          advance();
          continue;
        }
        if (source[i] === "]") {
          inClass = false;
          advance();
          continue;
        }
        if (source[i] === "/" && !inClass) {
          advance();
          while (i < n && /[a-zA-Z]/.test(source[i])) {
            advance();
          }
          break;
        }
        if (source[i] === "\n") {
          break;
        }
        advance();
      }
      regexAllowed = false;
      expectBlockBrace = false;
      lastWord = "";
      continue;
    }

    if (/[A-Za-z_$]/.test(ch)) {
      const startIdx = i;
      while (i < n && /[A-Za-z0-9_$]/.test(source[i])) {
        advance();
      }
      const word = source.slice(startIdx, i);
      regexAllowed = REGEX_PREV_KEYWORDS.has(word);
      expectBlockBrace = BLOCK_BRACE_KEYWORDS.has(word);
      lastWord = word;
      continue;
    }

    if (/[0-9]/.test(ch)) {
      while (
        i < n &&
        (/[0-9A-Za-z._]/.test(source[i]) ||
          (family === "c-cpp" &&
            source[i] === "'" &&
            i + 1 < n &&
            /[0-9A-Fa-f]/.test(source[i + 1])))
      ) {
        advance();
      }
      regexAllowed = false;
      expectBlockBrace = false;
      lastWord = "";
      continue;
    }

    if (ch === "(") {
      parenIsControlFlow.push(CONTROL_PAREN_KEYWORDS.has(lastWord));
      regexAllowed = true;
      expectBlockBrace = false;
      lastWord = "";
      advance();
      continue;
    }

    if (ch === ")") {
      const isCtrl = parenIsControlFlow.pop() ?? false;
      regexAllowed = isCtrl;
      expectBlockBrace = isCtrl;
      lastWord = "";
      advance();
      continue;
    }

    if (ch === "{") {
      braceIsBlock.push(expectBlockBrace);
      regexAllowed = true;
      expectBlockBrace = true;
      lastWord = "";
      advance();
      continue;
    }

    if (ch === "}") {
      const closedBlock = braceIsBlock.pop() ?? false;
      regexAllowed = closedBlock;
      expectBlockBrace = closedBlock;
      lastWord = "";
      advance();
      continue;
    }

    if (ch === ";" || ch === ":") {
      regexAllowed = true;
      expectBlockBrace = ch === ";";
    } else if ("[,!?=&|+-*%^~<>".includes(ch)) {
      regexAllowed = true;
      expectBlockBrace = false;
    } else if ("].@".includes(ch)) {
      regexAllowed = false;
      expectBlockBrace = false;
    }
    lastWord = "";
    advance();
  }

  return tokens;
}

function scanHashAndPython(source: string, family: "python" | "hash" | "powershell"): CommentToken[] {
  const tokens: CommentToken[] = [];
  const n = source.length;
  let i = 0;
  let line = 1;
  let col = 1;
  let atLineStart = true;
  let parenDepth = 0;

  const advance = (count = 1): void => {
    for (let k = 0; k < count && i < n; k++) {
      if (source[i] === "\n") {
        line++;
        col = 1;
        atLineStart = true;
      } else {
        if (source[i] !== " " && source[i] !== "\t" && source[i] !== "\r") {
          atLineStart = false;
        }
        col++;
      }
      i++;
    }
  };

  while (i < n) {
    const ch = source[i];
    const next = i + 1 < n ? source[i + 1] : "";

    if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
      advance();
      continue;
    }

    if (family === "powershell" && ch === "<" && next === "#") {
      const startIdx = i;
      const startLine = line;
      const startCol = col;
      advance(2);
      while (i < n && !(source[i] === "#" && source[i + 1] === ">")) {
        advance();
      }
      if (i < n) {
        advance(2);
      }
      const raw = source.slice(startIdx, i);
      const inner = raw.slice(2, raw.endsWith("#>") ? -2 : raw.length).trim();
      tokens.push({
        kind: "block",
        line: startLine,
        column: startCol,
        raw,
        body: inner,
      });
      continue;
    }

    if (ch === "#") {
      const startIdx = i;
      const startLine = line;
      const startCol = col;
      while (i < n && source[i] !== "\n") {
        advance();
      }
      const raw = source.slice(startIdx, i);
      if (startLine === 1 && (startCol === 1 || (startCol === 2 && source.charCodeAt(0) === 0xfeff)) && raw.startsWith("#!")) {
        continue;
      }
      tokens.push({
        kind: "line",
        line: startLine,
        column: startCol,
        raw,
        body: raw.slice(1).trim(),
      });
      continue;
    }

    if (family === "python") {
      if (ch === "(" || ch === "[" || ch === "{") {
        parenDepth++;
        advance();
        continue;
      }
      if (ch === ")" || ch === "]" || ch === "}") {
        if (parenDepth > 0) {
          parenDepth--;
        }
        advance();
        continue;
      }
      const prefixLen = pyStringPrefixLen(source, i);
      const startsString =
        ch === '"' || ch === "'" || prefixLen > 0;
      if (startsString) {
        const wasLineStart = atLineStart;
        const startIdx = i;
        const startLine = line;
        const startCol = col;
        if (prefixLen > 0) {
          advance(prefixLen);
        }
        const quote = source[i];
        const isTriple = source[i + 1] === quote && source[i + 2] === quote;
        if (isTriple) {
          advance(3);
          while (
            i < n &&
            !(source[i] === quote && source[i + 1] === quote && source[i + 2] === quote)
          ) {
            if (source[i] === "\\") {
              advance(2);
            } else {
              advance();
            }
          }
          if (i < n) {
            advance(3);
          }
          let look = i;
          while (look < n && (source[look] === " " || source[look] === "\t" || source[look] === "\r")) {
            look++;
          }
          const endsStatement =
            look >= n || source[look] === "\n" || source[look] === ";" || source[look] === "#";
          if (parenDepth === 0 && wasLineStart && endsStatement) {
            const raw = source.slice(startIdx, i);
            const qStart = raw.indexOf(quote.repeat(3));
            const inner = qStart >= 0 ? raw.slice(qStart + 3, -3).trim() : raw;
            tokens.push({
              kind: "docstring",
              line: startLine,
              column: startCol,
              raw,
              body: inner,
            });
          }
          continue;
        }
        advance();
        while (i < n && source[i] !== quote && source[i] !== "\n") {
          if (source[i] === "\\") {
            advance(2);
          } else {
            advance();
          }
        }
        if (i < n && source[i] === quote) {
          advance();
        }
        continue;
      }
    } else if (ch === '"' || ch === "'") {
      const quote = ch;
      advance();
      while (i < n && source[i] !== quote) {
        if (source[i] === "\\" && family !== "powershell" && (quote === '"' || family !== "hash")) {
          advance(2);
        } else if (family === "powershell" && quote === '"' && source[i] === "`") {
          advance(2);
        } else {
          advance();
        }
      }
      if (i < n) {
        advance();
      }
      continue;
    }

    advance();
  }

  return tokens;
}

function classifyComment(token: CommentToken, resolveAnchor: AnchorResolver): Verdict | null {
  const body = token.body.trim();

  if (LINT_SUPPRESSION_RE.test(body)) {
    return {
      rule: "no-lint-suppression",
      message: "Lint or coverage suppression comments are forbidden; fix the underlying issue.",
    };
  }

  if (isTicketExplanation(body)) {
    return {
      rule: "no-ticket-comment",
      message: "A comment that explains any ticket belongs in the commit, the issue, or the MR, not in code comments.",
    };
  }

  if (TYPE_DIRECTIVE_RE.test(body)) {
    return null;
  }

  if (NARRATIVE_SIGNAL_RE.test(body)) {
    return null;
  }

  if (GENERATED_BANNER_RE.test(body)) {
    return null;
  }

  if (LEGAL_NOTICE_RE.test(body)) {
    return null;
  }

  if (token.kind === "line" && WHY_LEAD_RE.test(body)) {
    return classifyWhy(body, resolveAnchor);
  }

  switch (token.kind) {
    case "line":
      return {
        rule: "no-line-comment",
        message: "Ordinary line comments are forbidden; only one-line 'WHY(<kind>):' rationale or allowed directives/notices are permitted.",
      };
    case "block":
      return {
        rule: "no-block-comment",
        message: "Block comments are forbidden.",
      };
    case "jsdoc":
      return {
        rule: "no-jsdoc",
        message: "JSDoc comments are forbidden; types and names carry the meaning.",
      };
    case "docstring":
      return {
        rule: "no-docstring",
        message: "Docstrings are forbidden; names, types, and tests carry the meaning.",
      };
  }
}

function tokenize(filePath: string, source: string): CommentToken[] {
  const family = getLanguageFamily(filePath);
  if (!family) {
    return [];
  }
  return family === "c-js" ||
    family === "c-cpp" ||
    family === "c-csharp" ||
    family === "c-rust" ||
    family === "c-plain" ||
    family === "css" ||
    family === "scss"
    ? scanCLike(source, family)
    : scanHashAndPython(source, family);
}

export function checkSource(
  filePath: string,
  source: string,
  strict = false,
  context: AuditContext = "code",
  resolveAnchor: AnchorResolver = sameFileResolver(source),
): Violation[] {
  if (context === "commit" || context === "issue" || context === "mr") {
    return [];
  }
  const tokens = tokenize(filePath, source);
  if (tokens.some((token) => token.line <= GENERATED_FILE_HEADER_LINES && GENERATED_BANNER_RE.test(token.body))) {
    return [];
  }

  const violations: Violation[] = [];
  for (const token of tokens) {
    const verdict = classifyComment(token, resolveAnchor);
    if (verdict) {
      const firstLine = token.raw.split(/\r?\n/)[0].slice(0, 120);
      violations.push({
        file: normalizePosix(filePath),
        line: token.line,
        column: token.column,
        rule: verdict.rule,
        message: verdict.message,
        snippet: firstLine,
      });
    }
  }
  return violations;
}

function collectFilesFromPath(targetPath: string, rootDir: string, explicit: boolean): string[] {
  const resolved = path.resolve(rootDir, targetPath);
  if (!fs.existsSync(resolved)) {
    throw new Error(`Path not found: ${targetPath}`);
  }
  const stat = fs.statSync(resolved);
  if (stat.isFile()) {
    return [resolved];
  }
  if (!stat.isDirectory()) {
    return [];
  }
  const results: string[] = [];
  const stack: string[] = [resolved];
  while (stack.length > 0) {
    const cur = stack.pop()!;
    for (const entry of fs.readdirSync(cur, { withFileTypes: true })) {
      if (entry.isSymbolicLink()) {
        continue;
      }
      const full = path.join(cur, entry.name);
      const rel = normalizePosix(path.relative(rootDir, full));
      if (entry.isDirectory()) {
        if (IGNORED_DIRS.has(entry.name)) {
          continue;
        }
        if (!explicit && IGNORED_SUBTREES.some((prefix) => (rel + "/").startsWith(prefix))) {
          continue;
        }
        stack.push(full);
      } else if (entry.isFile()) {
        if (!explicit && IGNORED_SUBTREES.some((prefix) => rel.startsWith(prefix))) {
          continue;
        }
        if (getLanguageFamily(full) !== null) {
          results.push(full);
        }
      }
    }
  }
  return results.sort();
}

function isIgnoredAutoPath(relPosix: string): boolean {
  const parts = relPosix.split("/");
  if (parts.some((part) => IGNORED_DIRS.has(part))) {
    return true;
  }
  return IGNORED_SUBTREES.some((prefix) => relPosix.startsWith(prefix));
}

function gitTopLevel(cwd: string): string | null {
  try {
    const top = execFileSync("git", ["rev-parse", "--show-toplevel"], {
      cwd,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    return top || null;
  } catch {
    return null;
  }
}

function samePath(a: string, b: string): boolean {
  const left = path.resolve(a);
  const right = path.resolve(b);
  return process.platform === "win32" ? left.toLowerCase() === right.toLowerCase() : left === right;
}

function makeRepoResolver(topLevel: string | null): (absPath: string, source: string) => AnchorResolver {
  const cache = new Map<string, string[]>();
  const filesContaining = (anchor: string): string[] => {
    const cached = cache.get(anchor);
    if (cached) {
      return cached;
    }
    let files: string[] = [];
    if (topLevel) {
      try {
        const out = execFileSync(
          "git",
          [
            "grep",
            "--untracked",
            "-l",
            "-z",
            "-F",
            "-e",
            anchor,
            "--",
            ".",
            ...IGNORED_SUBTREES.map((prefix) => `:(exclude)${prefix}`),
          ],
          { cwd: topLevel, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], maxBuffer: 64 * 1024 * 1024 },
        );
        files = out
          .split("\0")
          .filter((rel) => rel.length > 0)
          .map((rel) => path.resolve(topLevel, rel));
      } catch {
        files = [];
      }
    }
    cache.set(anchor, files);
    return files;
  };
  return (absPath, source) => (anchor, rationale = "") => {
    if (countOccurrences(source, anchor) > countOccurrences(rationale, anchor)) {
      return true;
    }
    const base = topLevel ?? path.dirname(absPath);
    if (/[/\\.]/.test(anchor) && fs.existsSync(path.resolve(base, anchor))) {
      return true;
    }
    return filesContaining(anchor).some((file) => !samePath(file, absPath));
  };
}

interface DiffFileLines {
  oldPath: string | null;
  newPath: string | null;
  removed: Set<number>;
  added: Set<number>;
}

function stripDiffPath(raw: string, prefix: string): string | null {
  const value = raw.replace(/\t$/, "");
  if (value === "/dev/null") {
    return null;
  }
  return value.startsWith(prefix) ? value.slice(prefix.length) : value;
}

function parseZeroContextDiff(out: string): DiffFileLines[] {
  const entries: DiffFileLines[] = [];
  let current: DiffFileLines | null = null;
  let oldLine = 0;
  let newLine = 0;
  for (const line of out.split("\n")) {
    if (line.startsWith("diff --git ")) {
      current = { oldPath: null, newPath: null, removed: new Set(), added: new Set() };
      entries.push(current);
    } else if (!current) {
      continue;
    } else if (line.startsWith("--- ")) {
      current.oldPath = stripDiffPath(line.slice(4), "a/");
    } else if (line.startsWith("+++ ")) {
      current.newPath = stripDiffPath(line.slice(4), "b/");
    } else if (line.startsWith("@@")) {
      const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (hunk) {
        oldLine = Number(hunk[1]);
        newLine = Number(hunk[2]);
      }
    } else if (line.startsWith("-")) {
      current.removed.add(oldLine++);
    } else if (line.startsWith("+")) {
      current.added.add(newLine++);
    }
  }
  return entries;
}

function gitShow(topLevel: string, spec: string): string | null {
  try {
    return execFileSync("git", ["show", spec], {
      cwd: topLevel,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      maxBuffer: 64 * 1024 * 1024,
    });
  } catch {
    return null;
  }
}

function whyTokensOnLines(filePath: string, source: string | null, lines: Set<number>): CommentToken[] {
  if (source === null || lines.size === 0) {
    return [];
  }
  return tokenize(filePath, source).filter(
    (token) => token.kind === "line" && WHY_LEAD_RE.test(token.body.trim()) && lines.has(token.line),
  );
}

interface WhyDiff {
  added: WhyChange[];
  removed: WhyChange[];
  addedViolations: Violation[];
}

function collectWhyDiff(
  topLevel: string,
  diffArgs: string[],
  oldRev: string,
  newRev: string,
  resolverFor: (absPath: string, source: string) => AnchorResolver,
): WhyDiff {
  const out = execFileSync(
    "git",
    ["-c", "core.quotePath=false", "diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff", ...diffArgs],
    { cwd: topLevel, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], maxBuffer: 64 * 1024 * 1024 },
  );
  const added: WhyChange[] = [];
  const removed: WhyChange[] = [];
  const addedViolations: Violation[] = [];
  for (const entry of parseZeroContextDiff(out)) {
    if (entry.oldPath && !isIgnoredAutoPath(entry.oldPath) && getLanguageFamily(entry.oldPath)) {
      const oldSource = gitShow(topLevel, `${oldRev}:${entry.oldPath}`);
      for (const token of whyTokensOnLines(entry.oldPath, oldSource, entry.removed)) {
        removed.push({ file: entry.oldPath, line: token.line, text: token.body.trim() });
      }
    }
    if (entry.newPath && !isIgnoredAutoPath(entry.newPath) && getLanguageFamily(entry.newPath)) {
      const newSource = gitShow(topLevel, `${newRev}:${entry.newPath}`);
      for (const token of whyTokensOnLines(entry.newPath, newSource, entry.added)) {
        const text = token.body.trim();
        added.push({ file: entry.newPath, line: token.line, text });
        const verdict = classifyWhy(text, resolverFor(path.resolve(topLevel, entry.newPath), newSource ?? ""));
        if (verdict) {
          addedViolations.push({
            file: entry.newPath,
            line: token.line,
            column: token.column,
            rule: verdict.rule,
            message: verdict.message,
            snippet: token.raw.slice(0, 120),
          });
        }
      }
    }
  }
  const counts = new Map<string, number>();
  for (const { text } of added) counts.set(text, (counts.get(text) ?? 0) + 1);
  const unmatched = removed.filter(({ text }) => {
    const remaining = counts.get(text) ?? 0;
    if (!remaining) return true;
    counts.set(text, remaining - 1);
    return false;
  });
  return { added, removed: unmatched, addedViolations };
}

function parseArgs(argv: string[]): CliOptions {
  const opts: CliOptions = {
    strict: false,
    json: false,
    staged: false,
    diffRef: null,
    whyOnly: false,
    context: "code",
    paths: [],
  };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--strict") {
      opts.strict = true;
    } else if (arg === "--json") {
      opts.json = true;
    } else if (arg === "--staged") {
      opts.staged = true;
    } else if (arg === "--why-only") {
      opts.whyOnly = true;
    } else if (arg === "--context") {
      const next = argv[i + 1];
      if (next !== "code" && next !== "commit" && next !== "issue" && next !== "mr") {
        throw new Error("--context requires one of: code, commit, issue, mr");
      }
      opts.context = next;
      i++;
    } else if (arg === "--diff") {
      const next = argv[i + 1];
      if (!next || next.startsWith("-")) {
        throw new Error("--diff requires a git ref argument (e.g. --diff origin/main)");
      }
      opts.diffRef = next;
      i++;
    } else if (arg === "-h" || arg === "--help") {
      process.stdout.write(
        "Usage: node scripts/comment_rules.ts [--strict] [--json] [--why-only] [--context code|commit|issue|mr] [--staged | --diff <ref> | <paths...>]\n" +
          "--staged and --diff list added and removed WHY rationale; --diff fails unless each removed WHY has a 'WHY-Removed:' commit trailer.\n" +
          "--why-only (with --staged or --diff) checks only the WHY lines the change adds or removes, not whole files.\n",
      );
      process.exit(0);
    } else if (arg.startsWith("-")) {
      throw new Error(`Unknown flag: ${arg}`);
    } else {
      opts.paths.push(arg);
    }
  }
  return opts;
}

function main(argv: string[]): number {
  let opts: CliOptions;
  try {
    opts = parseArgs(argv);
  } catch (err) {
    process.stderr.write(`${err instanceof Error ? err.message : String(err)}\n`);
    return 2;
  }

  const cwd = process.cwd();
  const fileSet = new Set<string>();

  try {
    if (opts.whyOnly) {
      if (!opts.staged && opts.diffRef === null) {
        throw new Error("--why-only requires --staged or --diff <ref>.");
      }
    } else if (opts.staged || opts.diffRef !== null) {
      const revision = opts.staged ? "--cached" : opts.diffRef + "...HEAD";
      for (const file of changedPaths(cwd, revision, isIgnoredAutoPath)) fileSet.add(file);
    } else if (opts.paths.length > 0) {
      for (const target of opts.paths) {
        const isExplicitDir = fs.existsSync(path.resolve(cwd, target)) && fs.statSync(path.resolve(cwd, target)).isDirectory();
        for (const f of collectFilesFromPath(target, cwd, !isExplicitDir)) {
          fileSet.add(f);
        }
      }
    } else {
      process.stderr.write(
        "Provide one or more paths, --staged, or --diff <ref>.\n",
      );
      return 2;
    }
  } catch (err) {
    process.stderr.write(`${err instanceof Error ? err.message : String(err)}\n`);
    return 2;
  }

  const files = [...fileSet].sort();
  const allViolations: Violation[] = [];
  let checkedCount = 0;
  const topLevel = gitTopLevel(cwd);
  const gitMode = opts.staged || opts.diffRef !== null;
  if (gitMode && !topLevel) {
    process.stderr.write("Git mode requires a repository.\n");
    return 2;
  }
  const repoResolver = makeRepoResolver(topLevel);

  for (const absPath of files) {
    if (opts.context !== "code" || opts.whyOnly) {
      continue;
    }
    if (getLanguageFamily(absPath) === null) {
      continue;
    }
    checkedCount++;
    const relLabel = normalizePosix(path.relative(cwd, absPath) || path.basename(absPath));
    const source = gitMode && topLevel
      ? gitShow(topLevel, (opts.staged ? ":" : "HEAD:") + normalizePosix(path.relative(topLevel, absPath)))
      : fs.readFileSync(absPath, "utf8");
    if (source === null) {
      process.stderr.write("Unable to read Git snapshot for " + relLabel + "\n");
      return 2;
    }
    allViolations.push(...checkSource(relLabel, source, opts.strict, opts.context, repoResolver(absPath, source)));
  }

  let whyDiff: WhyDiff | null = null;
  let whyRemovalTrailers: number | null = null;
  if (opts.context === "code" && topLevel && (opts.staged || opts.diffRef !== null)) {
    try {
      if (opts.staged) {
        whyDiff = collectWhyDiff(topLevel, ["--cached"], "HEAD", "", repoResolver);
      } else {
        let base: string;
        try {
          base = execFileSync("git", ["merge-base", opts.diffRef!, "HEAD"], {
            cwd: topLevel,
            encoding: "utf8",
            stdio: ["ignore", "pipe", "pipe"],
          }).trim();
        } catch {
          throw new Error(
            `No merge base between ${opts.diffRef} and HEAD; fetch the target branch with history (scripts/ci_fetch_target_branch.sh <branch>).`,
          );
        }
        whyDiff = collectWhyDiff(topLevel, [base, "HEAD"], base, "HEAD", repoResolver);
        const messages = execFileSync("git", ["log", "--format=%B", `${base}..HEAD`], {
          cwd: topLevel,
          encoding: "utf8",
          stdio: ["ignore", "pipe", "pipe"],
        });
        whyRemovalTrailers = (messages.match(WHY_REMOVAL_TRAILER_RE) ?? []).length;

        if (whyDiff.removed.length > whyRemovalTrailers) {
          for (const change of whyDiff.removed) {
            allViolations.push({
              file: change.file,
              line: change.line,
              column: 1,
              rule: "no-unjustified-why-removal",
              message: `Removed WHY rationale needs one 'WHY-Removed: <why the constraint no longer holds>' commit trailer each (${whyDiff.removed.length} removed, ${whyRemovalTrailers} trailer(s) found).`,
              snippet: change.text.slice(0, 120),
            });
          }
        }
      }
    } catch (err) {
      process.stderr.write(`${err instanceof Error ? err.message : String(err)}\n`);
      return 2;
    }
  }

  if (opts.whyOnly && whyDiff) {
    allViolations.push(...whyDiff.addedViolations);
  }

  const valid = allViolations.length === 0;
  if (opts.json) {
    process.stdout.write(
      JSON.stringify(
        {
          valid,
          strict: opts.strict,
          context: opts.context,
          files_checked: checkedCount,
          violation_count: allViolations.length,
          violations: allViolations,
          why_added: whyDiff?.added ?? [],
          why_removed: whyDiff?.removed ?? [],
          why_removal_trailers: whyRemovalTrailers,
        },
        null,
        2,
      ) + "\n",
    );
  } else if (valid) {
    process.stdout.write(`comment_rules: OK (${checkedCount} file(s) checked, 0 violations)\n`);
  } else {
    for (const v of allViolations) {
      process.stderr.write(`${v.file}:${v.line}:${v.column} [${v.rule}] ${v.message} -> ${v.snippet}\n`);
    }
    process.stderr.write(
      `comment_rules: FAIL (${allViolations.length} violation(s) across ${checkedCount} file(s))\n`,
    );
  }

  if (!opts.json && whyDiff && (whyDiff.added.length > 0 || whyDiff.removed.length > 0)) {
    process.stdout.write(
      `comment_rules: WHY review (${whyDiff.added.length} added, ${whyDiff.removed.length} removed); reviewer must try to falsify each one:\n`,
    );
    for (const change of whyDiff.added) {
      process.stdout.write(`  + ${change.file}:${change.line} ${change.text}\n`);
    }
    for (const change of whyDiff.removed) {
      process.stdout.write(`  - ${change.file}:${change.line} ${change.text}\n`);
    }
  }

  return valid ? 0 : 1;
}

const isDirectRun =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));

if (isDirectRun) {
  process.exit(main(process.argv.slice(2)));
}
