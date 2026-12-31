import { spawn, spawnSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import fs from "node:fs";
import { registerHooks } from "node:module";
import os from "node:os";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

export const DEFAULT_MAX_PUBLISH_ATTEMPTS = 40;
export const DEFAULT_PUBLISH_RETRY_MS = 250;
const WORKSPACE_RE = /^[A-Za-z0-9@._/-]+$/;
const TOOL_NAME_RE = /[^A-Za-z0-9._-]+/g;

export function defaultCacheBase(platform = process.platform, env = process.env, homeDir = os.homedir()) {
  if (platform === "win32" && env.LOCALAPPDATA) return env.LOCALAPPDATA;
  if (platform === "darwin") return path.join(homeDir, "Library", "Caches");
  return env.XDG_CACHE_HOME || path.join(homeDir, ".cache");
}

function readManifest(manifestPath) {
  if (!manifestPath || !fs.existsSync(manifestPath)) return {};
  const parsed = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`Launcher manifest must be a JSON object: ${manifestPath}`);
  }
  return parsed;
}

export function resolveLauncherConfig(overrides = {}, env = process.env) {
  const launcherPath = path.resolve(overrides.launcherPath || fileURLToPath(import.meta.url));
  const launcherDir = path.dirname(launcherPath);
  const manifestPath = overrides.manifestPath || env.MCP_LAUNCHER_CONFIG || path.join(launcherDir, "launcher.config.json");
  const manifest = readManifest(manifestPath);
  const manifestDir = path.dirname(path.resolve(manifestPath));
  const rawToolName = overrides.toolName || env.MCP_TOOL_NAME || manifest.toolName || path.basename(launcherDir);
  const toolName = String(rawToolName).replace(TOOL_NAME_RE, "-").replace(/^-+|-+$/g, "") || "studio-mcp";
  const storeRoot = path.resolve(
    overrides.storeRoot || env.MCP_SHARED_CACHE_ROOT || manifest.storeRoot || path.join(defaultCacheBase(process.platform, env), toolName)
  );
  const packageRoot = path.resolve(
    overrides.packageRoot || env.MCP_PACKAGE_ROOT || (manifest.packageRoot ? path.resolve(manifestDir, manifest.packageRoot) : launcherDir)
  );
  const workspace = String(overrides.workspace ?? env.MCP_WORKSPACE ?? manifest.workspace ?? "").trim();
  if (workspace && !WORKSPACE_RE.test(workspace)) throw new Error(`Unsafe npm workspace identifier: ${workspace}`);
  const serverEntry = path.resolve(
    overrides.serverEntry || env.MCP_SERVER_ENTRY || (manifest.serverEntry ? path.resolve(manifestDir, manifest.serverEntry) : path.join(launcherDir, "server.mjs"))
  );
  return { launcherPath, toolName, storeRoot, packageRoot, workspace, serverEntry, toolDir: path.resolve(overrides.toolDir || path.dirname(serverEntry)) };
}

export function hashLockfileContent(lockText) {
  return createHash("sha256").update(String(lockText).replaceAll("\r\n", "\n"), "utf8").digest("hex");
}

export function computeDependencyDir(config) {
  const lock = fs.readFileSync(path.join(config.packageRoot, "package-lock.json"), "utf8");
  return path.join(config.storeRoot, hashLockfileContent(lock).slice(0, 16));
}

export function installRecordPath(dir) {
  return path.join(dir, "node_modules", ".package-lock.json");
}

export function isCacheComplete(dir) {
  try {
    const packages = JSON.parse(fs.readFileSync(installRecordPath(dir), "utf8"))?.packages;
    if (!packages || typeof packages !== "object" || Array.isArray(packages)) return false;
    return Object.entries(packages).every(
      ([loc, meta]) => !loc || Boolean(meta?.link) || fs.existsSync(path.join(dir, loc, "package.json"))
    );
  } catch {
    return false;
  }
}

function expandWorkspaceManifests(packageRoot, workspaces) {
  const list = Array.isArray(workspaces) ? workspaces : Array.isArray(workspaces?.packages) ? workspaces.packages : [];
  const manifests = [];
  for (const entry of list) {
    if (typeof entry !== "string" || !entry.trim() || entry.startsWith("!")) continue;
    if (entry.endsWith("/*")) {
      const parentRel = entry.slice(0, -2);
      const parentAbs = path.resolve(packageRoot, parentRel);
      if (!fs.existsSync(parentAbs)) continue;
      for (const dirent of fs.readdirSync(parentAbs, { withFileTypes: true })) {
        const rel = path.join(parentRel, dirent.name, "package.json");
        if (dirent.isDirectory() && fs.existsSync(path.join(packageRoot, rel))) manifests.push(rel);
      }
    } else {
      const rel = path.join(entry, "package.json");
      if (fs.existsSync(path.join(packageRoot, rel))) manifests.push(rel);
    }
  }
  return manifests;
}

export function stageManifests(packageRoot, staging) {
  const rootPkg = JSON.parse(fs.readFileSync(path.join(packageRoot, "package.json"), "utf8"));
  const rootResolved = path.resolve(packageRoot);
  for (const rel of ["package.json", "package-lock.json", ...expandWorkspaceManifests(packageRoot, rootPkg.workspaces)]) {
    const src = path.resolve(rootResolved, rel);
    if (!src.startsWith(rootResolved + path.sep)) throw new Error(`Workspace manifest escapes packageRoot: ${rel}`);
    const dest = path.join(staging, rel);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.copyFileSync(src, dest);
  }
}

export function buildNpmCiArgs(workspace = "") {
  const args = ["ci"];
  if (workspace) args.push(`--workspace=${workspace}`);
  args.push("--omit=dev", "--ignore-scripts", "--prefer-offline", "--no-audit", "--no-fund", "--loglevel=error");
  return args;
}

function defaultInstallRunner(staging, config) {
  const npmArgs = buildNpmCiArgs(config.workspace);
  // WHY(platform): Node.js on Windows requires `cmd.exe /d /s /c` to invoke `npm` batch shims without shell metacharacter parsing.
  const result = process.platform === "win32"
    ? spawnSync(process.env.ComSpec || "cmd.exe", ["/d", "/s", "/c", "npm", ...npmArgs], { cwd: staging, stdio: ["ignore", 2, 2], windowsHide: true })
    : spawnSync("npm", npmArgs, { cwd: staging, stdio: ["ignore", 2, 2] });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`"npm ${npmArgs.join(" ")}" ended with exit code ${result.status}`);
}

export function installInto(staging, config, installRunner = defaultInstallRunner) {
  stageManifests(config.packageRoot, staging);
  installRunner(staging, config);
  if (!isCacheComplete(staging)) throw new Error(`[${config.toolName}] staged cache failed integrity verification in ${staging}`);
}

export async function publishCache(
  staging, damaged, target,
  { maxAttempts = DEFAULT_MAX_PUBLISH_ATTEMPTS, retryDelayMs = DEFAULT_PUBLISH_RETRY_MS, renameFn = fs.renameSync, sleepFn = sleep } = {}
) {
  for (let attempt = 1; !isCacheComplete(target); attempt += 1) {
    try {
      if (fs.existsSync(target)) renameFn(target, damaged);
      renameFn(staging, target);
    } catch (error) {
      if (attempt >= maxAttempts) throw error;
      // WHY(platform): Windows refuses `renameSync` while an antivirus scanner still reads newly written files.
      await sleepFn(retryDelayMs);
    }
  }
}

export async function prepare(config, options = {}) {
  const target = computeDependencyDir(config);
  fs.mkdirSync(config.storeRoot, { recursive: true });
  const staging = `${target}.${randomUUID()}`;
  const damaged = `${staging}.damaged`;
  try {
    installInto(staging, config, options.installRunner || defaultInstallRunner);
    await publishCache(staging, damaged, target, options);
  } finally {
    for (const leftover of [staging, damaged]) fs.rmSync(leftover, { recursive: true, force: true, maxRetries: 5 });
  }
  return target;
}

export async function ensureDependencies(config, options = {}) {
  const target = computeDependencyDir(config);
  if (isCacheComplete(target)) return target;
  if (options.installRunner) return prepare(config, options);
  console.error(`[${config.toolName}] preparing shared packages in ${target}`);
  fs.mkdirSync(config.storeRoot, { recursive: true });
  const logPath = `${target}.log`;
  const logFd = fs.openSync(logPath, "a");
  const childEnv = {
    ...process.env, MCP_TOOL_NAME: config.toolName, MCP_SHARED_CACHE_ROOT: config.storeRoot,
    MCP_PACKAGE_ROOT: config.packageRoot, MCP_WORKSPACE: config.workspace, MCP_SERVER_ENTRY: config.serverEntry,
  };
  let installer;
  try {
    // WHY(invariant): `detached` lets `prepare` finish populating `storeRoot` when an MCP client aborts a cold start.
    installer = spawn(process.execPath, [config.launcherPath, "--prepare"], {
      detached: true, stdio: ["ignore", logFd, logFd], windowsHide: true, env: childEnv,
    });
  } finally {
    fs.closeSync(logFd);
  }
  const sleepFn = options.sleepFn || sleep;
  while (!isCacheComplete(target)) {
    if ((installer.exitCode !== null || installer.signalCode !== null) && !isCacheComplete(target)) {
      throw new Error(`[${config.toolName}] could not prepare shared packages, see ${logPath}`);
    }
    await sleepFn(options.pollMs ?? 200);
  }
  installer.unref();
  return target;
}

export function resolvePackagesFrom(dependencies, toolDir) {
  const toolUrl = pathToFileURL(path.resolve(toolDir) + path.sep).href;
  const parentURL = pathToFileURL(path.join(dependencies, "package.json")).href;
  return registerHooks({
    resolve(specifier, context, nextResolve) {
      const isBare = !specifier.startsWith(".") && !specifier.startsWith("/") && !specifier.startsWith("file:") && !specifier.startsWith("node:");
      return nextResolve(specifier, isBare && context.parentURL?.startsWith(toolUrl) ? { ...context, parentURL } : context);
    },
  });
}

export async function serve(config, options = {}) {
  const dependencies = await ensureDependencies(config, options);
  const hooks = resolvePackagesFrom(dependencies, config.toolDir);
  const importFn = options.importFn || ((url) => import(url));
  try {
    return await importFn(pathToFileURL(config.serverEntry).href);
  } catch (error) {
    // WHY(invariant): removing `installRecordPath` marks a damaged cache incomplete so `ensureDependencies` rebuilds it.
    if (error?.code === "ERR_MODULE_NOT_FOUND") fs.rmSync(installRecordPath(dependencies), { force: true });
    throw error;
  } finally {
    if (options.deregisterHooks) hooks?.deregister?.();
  }
}

if (Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  const config = resolveLauncherConfig();
  await (process.argv.includes("--prepare") ? prepare(config) : serve(config));
}
