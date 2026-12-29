import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const profiles = new Map();

function within(root, target) {
  const rel = path.relative(root, target);
  return !path.isAbsolute(rel) && rel !== '..' && !rel.startsWith('..' + path.sep);
}

function identity(dir) {
  const stat = fs.lstatSync(dir, { bigint: true });
  if (!stat.isDirectory() || stat.isSymbolicLink() || path.relative(dir, fs.realpathSync.native(dir))) {
    throw new Error('Unsafe Chrome profile path');
  }
  return [stat.dev, stat.ino, stat.birthtimeNs].join('/');
}

export function createProfile(base) {
  const target = path.resolve(base);
  const project = process.cwd();
  const temp = path.resolve(os.tmpdir());
  const allowed = within(path.join(project, '.taste-skill'), target);
  if (!base || target === project || (!allowed && (!within(temp, target) || within(project, target)))) {
    throw new Error('--profile must be in the OS temp folder or the project .taste-skill folder');
  }
  const root = allowed ? project : temp;
  let parent = fs.realpathSync.native(root);
  for (const part of path.relative(root, target).split(path.sep).filter(Boolean)) {
    if (process.platform === 'win32' && /:|[. ]$/.test(part)) throw new Error('Unsafe Chrome profile path');
    parent = path.join(parent, part);
    try { fs.mkdirSync(parent, { mode: 0o700 }); }
    catch (e) { if (e.code !== 'EEXIST') throw e; }
    identity(parent);
  }
  const dir = fs.mkdtempSync(path.join(parent, 'studio-browser-'));
  profiles.set(dir, identity(dir));
  return dir;
}

export function removeProfile(dir, child) {
  if (!profiles.has(dir) || !child?.spawnargs?.includes('--user-data-dir=' + dir)) return false;
  if (child.exitCode == null && child.signalCode == null) return false;
  try {
    if (identity(dir) !== profiles.get(dir)) return false;
    if (fs.readdirSync(dir).some(name => /^(Singleton(Lock|Cookie|Socket)|lockfile)$/i.test(name))) return false;
    fs.rmSync(dir, { recursive: true });
    profiles.delete(dir);
    return true;
  } catch {
    return false;
  }
}
