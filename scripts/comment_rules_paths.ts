import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

export const GIT_MAX_BUFFER = 128 * 1024 * 1024;
const DIFF_PATH_CHUNK_SIZE = 64;
const ANCHOR_GREP_CHUNK_SIZE = 64;

const BINARY_GREP_EXCLUDES = [
  "*.png", "*.jpg", "*.jpeg", "*.webp", "*.glb", "*.gltf", "*.fbx", "*.blend",
  "*.exr", "*.tif", "*.tiff", "*.wav", "*.ogg", "*.mp3", "*.mp4",
  "*.ttf", "*.otf", "*.zip", "*.obj", "*.meta", "*.dvc", "*.asset",
];

export interface DiffFileLines {
  oldPath: string | null;
  newPath: string | null;
  removed: Set<number>;
  added: Set<number>;
  hasWhyRemoved: boolean;
  hasWhyAdded: boolean;
}

export function changedPaths(cwd: string, revision: string, ignored: (name: string) => boolean): string[] {
  const options = {
    cwd,
    encoding: "utf8" as const,
    stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"],
    maxBuffer: GIT_MAX_BUFFER,
  };
  const root = execFileSync("git", ["rev-parse", "--show-toplevel"], options).trim();
  const names = execFileSync(
    "git",
    ["-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", "--diff-filter=ACMR", revision, "-z"],
    { ...options, cwd: root },
  );
  return names.split("\0").filter((name) => name && !ignored(name)).map((name) => path.resolve(root, name));
}

export function gitShow(topLevel: string, spec: string): string | null {
  try {
    return execFileSync("git", ["show", spec], {
      cwd: topLevel,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      maxBuffer: GIT_MAX_BUFFER,
    });
  } catch {
    return null;
  }
}

export function gitMergeBase(topLevel: string, diffRef: string): string {
  try {
    return execFileSync("git", ["merge-base", diffRef, "HEAD"], {
      cwd: topLevel,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    }).trim();
  } catch {
    throw new Error(
      `No merge base between ${diffRef} and HEAD; fetch the target branch with history (scripts/ci_fetch_target_branch.sh <branch>).`,
    );
  }
}

export function gitCommitMessages(topLevel: string, base: string): string {
  return execFileSync("git", ["log", "--format=%B", `${base}..HEAD`], {
    cwd: topLevel,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    maxBuffer: GIT_MAX_BUFFER,
  });
}

export function gitGrepAnchorsBatch(
  topLevel: string,
  anchors: readonly string[],
  ignoredSubtrees: readonly string[],
): Map<string, string[]> {
  const result = new Map<string, string[]>();
  const unique: string[] = [];
  for (const anchor of anchors) {
    if (anchor.length > 0 && !result.has(anchor)) {
      result.set(anchor, []);
      unique.push(anchor);
    }
  }
  if (unique.length === 0) return result;
  const excludes = [
    ...ignoredSubtrees.map((prefix) => `:(exclude)${prefix}`),
    ...BINARY_GREP_EXCLUDES.map((glob) => `:(exclude)${glob}`),
  ];
  for (let offset = 0; offset < unique.length; offset += ANCHOR_GREP_CHUNK_SIZE) {
    const chunk = unique.slice(offset, offset + ANCHOR_GREP_CHUNK_SIZE);
    const args = ["grep", "-I", "--untracked", "-l", "-z", "-F"];
    for (const anchor of chunk) args.push("-e", anchor);
    args.push("--", ".", ...excludes);
    let out = "";
    try {
      out = execFileSync("git", args, {
        cwd: topLevel,
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
        maxBuffer: GIT_MAX_BUFFER,
      });
    } catch {
      continue;
    }
    const matchedFiles = out.split("\0").filter((rel) => rel.length > 0).map((rel) => path.resolve(topLevel, rel));
    if (chunk.length === 1) {
      result.set(chunk[0], matchedFiles);
      continue;
    }
    const remaining = new Map<string, Buffer>(chunk.map((anchor) => [anchor, Buffer.from(anchor, "utf8")]));
    for (const absFile of matchedFiles) {
      if (remaining.size === 0) break;
      let buf: Buffer;
      try {
        buf = fs.readFileSync(absFile);
      } catch {
        continue;
      }
      for (const [anchor, needle] of remaining) {
        if (buf.indexOf(needle) !== -1) {
          const hits = result.get(anchor)!;
          hits.push(absFile);
          if (hits.length >= 2) remaining.delete(anchor);
        }
      }
    }
  }
  return result;
}

function stripDiffPath(raw: string, prefix: string): string | null {
  const value = raw.replace(/\t$/, "");
  if (value === "/dev/null") return null;
  return value.startsWith(prefix) ? value.slice(prefix.length) : value;
}

export function parseZeroContextDiff(out: string): DiffFileLines[] {
  const entries: DiffFileLines[] = [];
  let current: DiffFileLines | null = null;
  let oldLine = 0;
  let newLine = 0;
  for (const line of out.split("\n")) {
    if (line.startsWith("diff --git ")) {
      current = { oldPath: null, newPath: null, removed: new Set(), added: new Set(), hasWhyRemoved: false, hasWhyAdded: false };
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
      if (line.includes("WHY")) current.hasWhyRemoved = true;
      current.removed.add(oldLine++);
    } else if (line.startsWith("+")) {
      if (line.includes("WHY")) current.hasWhyAdded = true;
      current.added.add(newLine++);
    }
  }
  return entries;
}

export function diffChangedCodeFiles(
  topLevel: string,
  diffArgs: string[],
  includePath: (relPath: string) => boolean,
): DiffFileLines[] {
  const nameOut = execFileSync(
    "git",
    ["-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", "-z", ...diffArgs],
    { cwd: topLevel, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], maxBuffer: GIT_MAX_BUFFER },
  );
  const codePaths = [...new Set(nameOut.split("\0").filter((rel) => rel.length > 0 && includePath(rel)))];
  const entries: DiffFileLines[] = [];
  for (let i = 0; i < codePaths.length; i += DIFF_PATH_CHUNK_SIZE) {
    const chunk = codePaths.slice(i, i + DIFF_PATH_CHUNK_SIZE);
    const out = execFileSync(
      "git",
      [
        "-c", "core.quotePath=false", "--literal-pathspecs",
        "diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff",
        ...diffArgs, "--", ...chunk,
      ],
      { cwd: topLevel, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], maxBuffer: GIT_MAX_BUFFER },
    );
    entries.push(...parseZeroContextDiff(out));
  }
  return entries;
}
