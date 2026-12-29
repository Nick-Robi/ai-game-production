import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/design-taste-frontend"
HARNESS = r"""
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { pathToFileURL } from 'node:url';
const skill = process.argv[2];
const profileModule = path.join(skill, 'scripts/studio-profile.mjs');
const { createProfile, removeProfile } = fs.existsSync(profileModule) ? await import(pathToFileURL(profileModule)) : {};
const source = file => fs.readFileSync(path.join(skill, file), 'utf8').replaceAll('\r\n', '\n');
const consistency = source('scripts/consistency.mjs');
const perf = source('scripts/perf.mjs');
const layout = source('assets/layout/check.mjs');
const run = (body, vars) => new Function(...Object.keys(vars), body)(...Object.values(vars));
const between = (file, start, end) => {
  const a = file.indexOf(start), b = file.indexOf(end, a);
  assert(a >= 0 && b > a, 'Missing production block ' + start);
  return file.slice(a, b);
};
const project = process.cwd();
const temp = os.tmpdir();
const outside = path.resolve(project, '../outside');
const own = path.resolve(project, '.taste-skill', 'profile');
const trap = () => { throw new Error('Unexpected network or process action'); };
globalThis.fetch = globalThis.WebSocket = trap;
const stopped = dir => ({ spawnargs: ['mock', '--user-data-dir=' + dir], exitCode: 0, signalCode: null });
"""


class BrowserStudioTests(unittest.TestCase):
    def check_js(self, code):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project"
            project.mkdir()
            scratch = root / "temp"
            scratch.mkdir()
            env = {key: value for key, value in os.environ.items()
                   if key.upper() in {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC"}}
            env.update(TEMP=str(scratch), TMPDIR=str(scratch), TMP=str(scratch))
            result = subprocess.run(
                ["node", "--input-type=module", "-", str(SKILL)], cwd=project, env=env,
                text=True, encoding="utf-8", input=HARNESS + code, capture_output=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_local_forms_require_confirmed_isolation_until_close(self):
        self.check_js(r"""
const tabClass = between(consistency, 'class Tab {', '\n// ---------------------------------------------------------------- the in-page probe');
const Tab = run(tabClass + '\nreturn Tab;', {});
const isolate = consistency.includes('async function isolateForms(')
  ? between(consistency, 'async function isolateForms(', 'async function runWidth(') : '';
const forms = between(consistency, "const forms = (await safe('forms'", '\n    }\n    if (docWidth > vw');
const url = 'http://127.0.0.1:5200/';
const scenario = async (fault = '') => {
  const calls = [], errors = [], report = {}, listeners = new Map(), tab = new Tab();
  const pause = () => listeners.get('Fetch.requestPaused')?.({
    requestId: 'synthetic', request: { method: 'POST', url: '/test' }, resourceType: 'Fetch'
  });
  const cdp = {
    on(sid, key, fn) {
      assert.equal(sid, 'test');
      listeners.set(key, fn);
      return () => listeners.delete(key);
    },
    async send(method, options) {
      calls.push(method);
      if (method === fault) throw new Error('deliberate rejection');
      if (method === 'Fetch.enable') {
        assert.deepEqual(options.patterns, [{urlPattern:'*'}]);
        if (fault === 'no acknowledgement') return undefined;
      }
      if (method === 'Network.setBypassServiceWorker') assert.equal(options.bypass, true);
      if (method === 'Network.emulateNetworkConditions') assert.equal(options.offline, true);
      if (method === 'Page.getFrameTree') return {frameTree: {frame: {url: fault === 'redirect' || (fault === 'late redirect' && calls.includes('scroll')) ? 'https://remote.invalid/' : url}}};
      if (method === 'Target.closeTarget') return {success: fault !== 'close'};
      return {};
    }
  };
  Object.assign(tab, { sid:'test', cdp, targetId:'mock', async eval(expr) {
    if (expr.includes('formsList')) return [1, 2].map(id => ({ id, doc: {top: 0} }));
    if (expr.includes('navigator.onLine')) return fault !== 'online';
    if (expr.includes('scrollTo')) calls.push('scroll');
    if (expr.includes('trySubmit')) {
      calls.push('submit');
      if (fault === 'evaluation') throw new Error('deliberate evaluation fault');
      if (fault !== 'native') pause();
      return {native: true, action: '/post', actionUrl: url + 'post', opened: []};
    }
  }});
  const lose = () => errors.push('lost');
  const safe = async (_, fn) => { try { return await fn(); } catch { lose(); return null; } };
  await run(isolate + '\nreturn (async () => { ' + forms + '\n})();', {
    tab, cdp, url, report, errors, safe, lose, vh: 800, isLocal: () => fault !== 'remote',
    sleep: async () => {}, server: null, serveRoot: null, pageExists: trap, F: [], place: () => ({}),
  });
  const early = calls.filter(x => x === 'submit' || x === 'scroll');
  assert(!calls.includes('Fetch.disable'));
  if (['', 'close', 'native', 'evaluation'].includes(fault)) {
    assert.deepEqual(early, fault === 'evaluation' ? ['scroll','submit'] : ['scroll','submit','scroll','submit']);
    const held = calls.filter(x => x === 'Fetch.fulfillRequest').length;
    pause();
    assert.equal(calls.filter(x => x === 'Fetch.fulfillRequest').length, held + 1);
    assert.equal(errors.length > 0, ['native','evaluation'].includes(fault));
  } else {
    assert.deepEqual(early, fault === 'late redirect' ? ['scroll'] : [], fault);
    assert(errors.length || report.notChecked?.length, fault);
  }
  await tab.close();
  assert.equal(listeners.size, fault === 'close' ? 2 : 0);
};
for (const fault of ['Fetch.enable','Network.enable','Network.setBypassServiceWorker','Network.emulateNetworkConditions',
                      'no acknowledgement','online','redirect','late redirect','remote','evaluation','native','close','']) await scenario(fault);
""")

    def test_consistency_preserves_existing_jpegs_and_repeated_crops(self):
        self.check_js(r"""
const outDir = path.join(project, 'photos');
fs.mkdirSync(outDir);
const originals = ['320-photo.jpg','sweep-390-example.jpg','1440-stop-00.jpg','390-01-visual.jpg','narrow-320-old.jpg'];
for (const file of originals) fs.writeFileSync(path.join(outDir, file), 'original');
const startup = between(consistency, 'mkdirSync(outDir, { recursive: true });', 'function findChrome()');
const crop = between(consistency, 'async function cropTo(', 'const MOD_DONE');
const keep = consistency.split('\n').find(line => line.includes('if (keepStops)') && line.includes('stop-'));
assert(keep);
const writes = [], attempts = [];
const launch = () => run(startup + '\n' + crop + '\nreturn { cropTo, stop() { ' + keep + ' } };', {
  ...fs, ...path, outDir, Buffer, region: () => ({}), unlinkSync: file => attempts.push(file),
  keepStops:true, width:1440, k:0, shots:['bmV3'],
  writeFileSync(file, data, opts) { assert.equal(opts?.flag, 'wx'); writes.push(file); fs.writeFileSync(file,data,opts); }
});
launch();
assert.deepEqual(attempts, []);
for (let i = 0; i < 2; i++) {
  const api = launch(), finding = {rects:[{}]};
  await api.cropTo({eval:async () => 'bmV3'}, 'mock', finding, 390, 800, '390-01-visual.jpg');
  assert.equal(fs.readFileSync(path.join(outDir, finding.crop),'utf8'), 'new');
  api.stop();
  await assert.rejects(api.cropTo({eval:async () => 'bmV3'}, 'mock', finding, 390, 800, '../escape.jpg'));
}
assert.equal(new Set(writes).size, 4);
for (const file of originals) assert.equal(fs.readFileSync(path.join(outDir, file), 'utf8'), 'original');
""")

    def test_consistency_retries_interrupted_walk_after_first_measurement(self):
        self.check_js(r"""
const width = between(consistency, 'async function runWidth(', 'async function sweepWidth(').replaceAll('import.meta.url', 'undefined');
const retry = between(consistency, '    let r = null;\n    for (let t = 0;', '    // gl-fallback: once');
const sleep = async () => {};
for (const failures of [1, 2]) {
  let attempts = 0, shots = 0, closed = 0;
  const report = {widths: []}, w = {w:390, h:844};
  const tab = {
    async send() {}, async goto() {},
    async eval(expr) {
      if (expr === 'window.__cc.measure(0)') return {vw:390, vh:844, docWidth:390, scrollY:0, sections:[]};
    },
    async shot() { shots++; throw new Error('interrupted capture'); },
    async close() { closed++; }
  };
  const walk = run(width + '\nreturn runWidth;', {
    Tab:{open:async () => tab}, url:'about:blank', waitReady:sleep, sleep, lib:()=>{}, quick:true, PROBE:null,
    FAMILIES:[], moreFindings:()=>{}, bySev:()=>0, clean:f=>f, lose:trap
  });
  const complete = {width:390, height:844, screens:3, findings:[], errors:[]};
  await run('return (async () => {\n' + retry + '\n})();', {
    report, w, i:1, cdp:{}, helper:{}, console:{error() {}}, sleep,
    runWidth:(...args) => ++attempts <= failures ? walk(...args) : complete
  });
  assert.equal(shots, failures);
  assert.equal(closed, failures);
  assert.equal(attempts, 2);
  assert.equal(report.widths.length, 1);
  if (failures === 1) assert.deepEqual(report.widths[0], complete);
  else {
    assert.equal(report.widths[0].failed, true);
    assert.equal(report.widths[0].screens, 0);
    assert.deepEqual(report.widths[0].errors, ['interrupted capture']);
  }
}
""")

    def test_layout_pngs_preserve_prior_captures_and_report_paths(self):
        self.check_js(r"""
const snap = between(layout, '  const snap = ', '  for (const [W, H] of sizes)');
const capture = between(layout, '    if (shots && shots !== true)', "    if (!opt('no-stress'))");
const print = between(layout, "if (opt('json')) console.log", 'const n = report.reduce');
const shots = path.join(project, 'layout');
const originals = ['first-390.png', 'screen-390-1.png'].map(name => path.join(shots, name));
const launch = async (label, io = fs) => {
  const res = {size:'390x844', sections:[{where:'a',frame:0}, {where:'b',frame:800}], findings:[]};
  let calls = 0;
  await run('return (async () => {\n' + snap + capture + '\n})();', {
    fs:io, path, randomUUID, shots, res, W:390, ev:async () => {}, sleep:async () => {},
    S: async (command, options) => {
      assert.equal(command, 'Page.captureScreenshot');
      assert.equal(options.format, 'png');
      return {data:Buffer.from(label + calls++).toString('base64')};
    }
  });
  assert.equal(calls, 2);
  return res;
};
const first = await launch('first');
const later = await launch('second');
const again = await launch('third', {...fs, writeFileSync(file, bytes, opts) {
  assert.equal(opts?.flag, 'wx');
  fs.writeFileSync(file, bytes, opts);
}});
assert.deepEqual(originals.map(file => fs.readFileSync(file,'utf8')), ['first0','first1']);
assert.deepEqual(first.shots, originals);
const files = new Set();
for (const [label, res] of [['first', first], ['second', later], ['third', again]]) {
  assert.equal(res.shots.length, 2);
  for (const [i, file] of res.shots.entries()) {
    assert.equal(path.dirname(file), shots);
    assert.equal(path.extname(file), '.png');
    assert.equal(fs.readFileSync(file, 'utf8'), label + i);
    files.add(file);
  }
  const output = json => {
    const lines = [];
    run(print, {report:[res], opt:() => json, console:{log:line=>lines.push(line)}});
    return lines.join('\n');
  };
  assert.deepEqual(JSON.parse(output(true))[0].shots, res.shots);
  for (const file of res.shots) assert(output(false).includes(file));
}
assert.equal(files.size, 6);
let writes = 0;
await assert.rejects(launch('denied', {...fs, writeFileSync() {
  writes++;
  throw Object.assign(new Error('denied'), {code:'EACCES'});
}}), {code:'EACCES'});
assert.equal(writes, 1);
""")

    def test_profile_boundaries_and_fresh_launches(self):
        self.check_js(r"""
const removals = [];
const stub = {...fs, rmSync:file=>removals.push(file)};
const prepare = (src, profileArg) => {
  const check = between(src, 'const inProject = ', '\n};') + '\n};\n';
  const allocate = src === perf ? between(src, 'const profileBase = ', 'const portFile = ') :
    src === shoot || src === effects || src === moments ? between(src, 'const profile = ', ';\n') + ';\n' :
    src === layout ? between(src, 'const profile = ', 'const [w0, h0]') :
    'const PROFILE = inProject(profileArg, "consistency");\n' + between(src.slice(src.indexOf('async function launch()')), '  const dir = ', '  const proc = spawn(exe,');
  return run(check + allocate + (src === consistency ? '\nreturn dir;' : '\nreturn profile;'),
    {...path, path, fs:stub, profileArg, a: {profile: profileArg}, createProfile, os, mkdirSync:fs.mkdirSync});
};
const shoot = source('scripts/shoot.mjs');
const effects = source('scripts/effects.mjs');
const moments = source('scripts/moments.mjs');
for (const src of [layout, perf, consistency, shoot, effects, moments]) {
  for (const base of [outside, temp + '-suffix', path.join(project,'unowned')]) {
    assert.throws(() => prepare(src,base), /profile/i);
    assert.equal(fs.existsSync(base), false);
  }
  fs.mkdirSync(own, {recursive:true});
  const portFile = path.join(own, 'DevToolsActivePort');
  fs.writeFileSync(portFile, 'existing');
  const first = prepare(src,own), next = prepare(src,own), scratch = prepare(src,path.join(temp,'chrome'));
  assert.notEqual(first, next);
  for (const dir of [first,next,scratch]) {
    assert(fs.statSync(dir).isDirectory());
    assert.equal(path.dirname(dir), fs.realpathSync.native(dir === scratch ? path.join(temp,'chrome') : own));
    assert.equal(fs.existsSync(path.join(dir, 'DevToolsActivePort')), false);
  }
  assert.equal(fs.readFileSync(portFile,'utf8'),'existing');
}
assert.deepEqual(removals, []);
fs.mkdirSync(outside);
const link = path.join(own,'link');
fs.symlinkSync(outside, link, process.platform === 'win32' ? 'junction' : 'dir');
assert.throws(() => createProfile(path.join(link, 'unsafe')), /profile/i);
assert.deepEqual(fs.readdirSync(outside), []);
""")

    def test_perf_cleanup_requires_owned_inactive_identity(self):
        self.check_js(r"""
fs.mkdirSync(own, {recursive:true});
const old = path.join(own, 'run-' + process.pid);
fs.mkdirSync(old);
fs.writeFileSync(path.join(old, 'sentinel'), 'old');
const attempts = [];
const block = between(perf, 'const profileBase = ', 'const portFile = ');
const prelude = between(perf, 'const inProject = ', '\n};') + '\n};\n';
const profile = run(prelude + block + '\nreturn profile;', {
  path, os, createProfile, profileArg: own, fs: {...fs, rmSync: file => attempts.push(file)}
});
assert.deepEqual(attempts, []);
assert.notEqual(profile, old);
assert(perf.includes('removeProfile(profile, child)'));
assert.equal(removeProfile(old, stopped(old)), false);
assert.equal(removeProfile(profile, {...stopped(profile),exitCode:null}), false);
assert.equal(removeProfile(profile, stopped(old)), false);
const locked = createProfile(own);
fs.writeFileSync(path.join(locked, 'SingletonLock'), '');
assert.equal(removeProfile(locked, stopped(locked)), false);
const moved = profile + '-moved';
fs.renameSync(profile, moved);
fs.mkdirSync(profile);
fs.writeFileSync(path.join(profile, 'sentinel'), 'new');
assert.equal(removeProfile(profile, stopped(profile)), false);
assert.equal(fs.readFileSync(path.join(old, 'sentinel'),'utf8'),'old');
assert.equal(fs.readFileSync(path.join(profile, 'sentinel'),'utf8'),'new');
const disposable = createProfile(own);
fs.writeFileSync(path.join(disposable, 'synthetic'), 'owned');
assert.equal(removeProfile(disposable, stopped(disposable)), true);
assert(!fs.existsSync(disposable));
assert(fs.existsSync(locked));
""")


if __name__ == "__main__":
    unittest.main()
