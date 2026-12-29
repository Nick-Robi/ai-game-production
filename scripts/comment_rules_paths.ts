import { execFileSync } from "node:child_process";
import path from "node:path";

export function changedPaths(cwd: string, revision: string, ignored: (name: string) => boolean): string[] {
  const options = { cwd, encoding: "utf8" as const, stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"], maxBuffer: 128 * 1024 * 1024 };
  const root = execFileSync("git", ["rev-parse", "--show-toplevel"], options).trim();
  const names = execFileSync("git", ["diff", "--name-only", "--diff-filter=ACMR", revision, "-z"], { ...options, cwd: root });
  return names.split("\0").filter(name => name && !ignored(name)).map(name => path.resolve(root, name));
}
