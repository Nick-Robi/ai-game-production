import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/design-taste-frontend"
EFFECTS = "scripts/effects.mjs"
MOMENTS = "scripts/moments.mjs"
START = "scripts/start.mjs"
BACKGROUND = "assets/backgrounds/pick.mjs"
LAYOUT = "assets/layout/deal.mjs"
PICK = ("pick", "--page", "software", "--json", "--seed", "test")
DEAL = (START, "deal", "--page", "software")
COMMANDS = {
    "picks": (EFFECTS, *PICK, "--palette", "light", "--slots", "card"),
    "moments": (MOMENTS, *PICK),
    "grounds": (BACKGROUND, "--type", "software", "--roles", "hero,body", "--json"),
    "heroes": (LAYOUT, "--type", "software", "--json"),
    "dealt": DEAL,
    "types": (START, "css", "--page", "software", "--type", "face", "--palette", "paper"),
}


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}


class StudioHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / "work/project/site"
        self.site.mkdir(parents=True)
        self.hist = self.site / "history.json"
        self.recent = self.site / "recent.json"
        self.out = self.site / "published"
        for script in {cmd[0] for cmd in COMMANDS.values()} | {"scripts/studio-profile.mjs"}:
            target = self.root / script
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(SKILL / script, target)
        self.write("package.json", {"type": "module"})
        self.write("assets/effects/index.json", {"effects": [{"id": "glow", "family": "light"}]})
        self.write("assets/effects/pick.js", """
            export const SLOTS = ['card'], KINDS = ['light'];
            export function filterEffects(rows) { return rows; }
            export function pick(rows, {seed, slots}) { return {seed, slots, picks:rows, notes:[]}; }
        """)
        self.write("assets/effects/fx.js", """
            export const color = {
              chroma: () => 0, lch: () => [1, 0, 0], isDark: () => false,
              hex: c => c, mix: c => c, contrast: () => 10
            };
        """)
        self.write("assets/moments/index.json", {
            "moments": [{"id": "reveal", "kind": "text", "pages": ["software"], "fits": ["hero"]}]
        })
        self.write("assets/backgrounds/index.json", {
            "grounds": [{"id": role, "roles": [role], "types": ["software"]} for role in ("hero", "body")]
        })
        self.write("assets/layout/heroes.json", {"heroes": [{"id": "split", "types": {"software": 1}, "needs": []}]})
        self.write("library/type.json", [{
            "id": "face", "kinds": {"software": 1}, "moods": [], "class": "sans",
            "display": {"family": "Display", "tracking": 0}, "text": {"family": "Text"},
        }])
        self.write("library/palettes.json", [{
            "id": "paper", "bg": "#ffffff", "ink": "#121212", "accent": "#222222", "tags": [],
        }])

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
        return path

    def invoke(self, *args, recent=None, hook="", success=True):
        env = {k: v for k, v in os.environ.items() if k not in {"NODE_OPTIONS", "TASTE_SKILL_RECENT"}}
        if recent:
            env["TASTE_SKILL_RECENT"] = str(recent)
        node = ["node"]
        if hook:
            preload = self.write("fault.cjs", "const fs = require('node:fs'), path = require('node:path');\n" + hook)
            node.extend(["--require", str(preload)])
        result = subprocess.run(
            [*node, str(self.root / args[0]), *args[1:]], cwd=self.site, env=env, text=True, encoding="utf-8",
            capture_output=True, timeout=15, check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def record(self, key, *flags, **kwargs):
        return self.invoke(*COMMANDS[key], "--history", "history.json", *flags, **kwargs)

    def test_missing_and_bom_keep_every_sibling_across_deals(self):
        self.record("heroes")
        self.assertEqual(json.loads(self.hist.read_bytes()), {"heroes": ["split"]})
        expected = {"foreign": {"keep": ["café"]}, "picks": [{"id": "old", "extra": 1}]}
        self.hist.write_text(json.dumps(expected), encoding="utf-8-sig")
        for key in COMMANDS:
            with self.subTest(key=key):
                self.record(key)
                data = json.loads(self.hist.read_bytes())
                for sibling, value in expected.items():
                    if sibling != key and not (key == "types" and sibling == "palettes"):
                        self.assertEqual(data[sibling], value)
                self.assertTrue(data[key])
                expected = data
        self.assertEqual([p["id"] for p in data["picks"]], ["old", "glow"])
        self.assertEqual(data["picks"][0]["extra"], 1)
        self.assertEqual(data["palettes"], ["paper"])
        self.assertEqual(data["types"], ["face"])

    def test_effects_preserve_object_and_legacy_lists(self):
        for history in ({"picks": [], "moments": [{"id": "stay"}]}, ["legacy", {"id": "other"}]):
            with self.subTest(history=history):
                self.hist.write_text(json.dumps(history), encoding="utf-8")
                self.record("picks")
                saved = json.loads(self.hist.read_bytes())
                if isinstance(history, list):
                    self.assertEqual([p["id"] for p in saved["picks"]], ["legacy", "other", "glow"])
                else:
                    self.assertEqual(saved["moments"], history["moments"])

    def test_reject_corrupt_input_before_any_output(self):
        for key in COMMANDS:
            bad_field = json.dumps({key: "broken", "keep": 1}).encode()
            for raw in (b'{"keep":', b'{"keep":"\xff"}', b"null", bad_field):
                with self.subTest(key=key, raw=raw):
                    self.hist.write_bytes(raw)
                    before = snapshot(self.site)
                    self.record(key, success=False)
                    self.assertEqual(snapshot(self.site), before)

    def test_unreadable_is_not_missing(self):
        for key in COMMANDS:
            with self.subTest(key=key):
                self.hist.write_bytes(b'{"keep":1}')
                result = self.record(key, success=False, hook="""
                    const read = fs.readFileSync;
                    fs.readFileSync = (file, ...args) => {
                      if (path.basename(String(file)) === 'history.json')
                        throw Object.assign(new Error('read denied'), {code: 'EACCES'});
                      return read(file, ...args);
                    };
                """)
                self.assertIn("read denied", result.stderr)
                self.assertEqual(snapshot(self.site), {Path("history.json"): b'{"keep":1}'})

    def test_history_commit_failure_keeps_original(self):
        self.hist.write_bytes(b'{"heroes":["old"]}')
        before = snapshot(self.site)
        result = self.record("heroes", success=False, hook="""
            fs.renameSync = () => { throw new Error('history rename failed'); };
        """)
        self.assertIn("history rename failed", result.stderr)
        self.assertEqual(snapshot(self.site), before)

    def test_later_edit_is_not_replaced_with_a_stale_deal(self):
        self.hist.write_bytes(b'{"heroes":["old"]}')
        result = self.record("heroes", success=False, hook="""
            const read = fs.readFileSync;
            fs.readFileSync = (file, ...args) => {
              const data = read(file, ...args);
              if (String(file) === 'history.json') fs.writeFileSync(file, '{"keep":"newer"}');
              return data;
            };
        """)
        self.assertIn("changed during the deal", result.stderr)
        self.assertEqual(snapshot(self.site), {Path("history.json"): b'{"keep":"newer"}'})

    def test_bad_history_stops_index_regeneration(self):
        self.hist.write_bytes(b"{")
        for key, folder in (("picks", "effects"), ("moments", "moments")):
            with self.subTest(key=key):
                index = self.root / "assets" / folder / "index.json"
                index.rename(index.with_suffix(".saved"))
                result = self.record(key, success=False)
                self.assertIn("history", result.stderr)
                self.assertFalse(index.exists())

    def test_recent_save_failure_is_reported(self):
        original = b'{"photos":[1]}'
        self.recent.write_bytes(original)
        result = self.record("dealt", recent=self.recent, success=False, hook='''
            const rename = fs.renameSync;
            fs.renameSync = (next, file) => {
              if (file === process.env.TASTE_SKILL_RECENT) throw new Error('recent history locked');
              return rename(next, file);
            };
        ''')
        self.assertIn("recent history locked", result.stderr)
        self.assertEqual(self.recent.read_bytes(), original)

    def test_recent_validates_both_files_before_arming_the_gate(self):
        self.hist.write_bytes(b'{"keep":1}')
        for raw in (b"{", b"[]", b'{"palettes":[]}', b'{"palettes":{"software":false}}'):
            with self.subTest(raw=raw):
                self.recent.write_bytes(raw)
                before = snapshot(self.site)
                self.record("dealt", recent=self.recent, success=False)
                self.assertEqual(snapshot(self.site), before)
        self.record("dealt", "--no-recent", recent=self.recent)
        self.assertEqual(self.recent.read_bytes(), raw)
        self.assertTrue((self.site / ".taste-skill/build.json").exists())
        self.recent.write_text('{"photos":[1],"palettes":{"cafe":["old"]}}', encoding="utf-8-sig")
        self.record("dealt", recent=self.recent)
        self.assertEqual(json.loads(self.recent.read_bytes()), {
            "photos": [1], "palettes": {"cafe": ["old"], "software": ["paper"]}
        })
        before = snapshot(self.site)
        self.record("dealt", "--no-record", recent=self.recent)
        self.assertEqual(snapshot(self.site), before)

    def publication(self):
        self.write("scripts/fx-gallery.template.html", (
            '<script id="paths" type="application/json">{"root": "../"}</script>'
            '<!--assets--><link href="../system.css"><!--/assets-->/*PRESETS*/'
        ))
        self.write("scripts/fx-lab.template.html", "/*PRESETS*/ /*PALETTES*/")
        for name in ("system.css", "effects/glow/effect.js", "ui/cards.html", "ui/base.css", "ui/cards.css",
                     "ui/ui.js", "components/base.css", "components/shared.js", "objects/scene.js"):
            self.write("assets/" + name, name)
        self.write("assets/ui/index.json", {})
        self.write("assets/objects/demo.html", "excluded")
        self.write("assets/effects/unlisted/effect.js", "excluded")
        self.write(self.out / "shots/reference.jpg", "unrelated")
        self.write(self.out / "objects/private/photo.jpg", "unrelated")

    def publish(self, **kwargs):
        return self.invoke(EFFECTS, "publish", "--out", str(self.out), **kwargs)

    def test_listed_photo_requires_matching_previous_content(self):
        self.publication()
        key = "objects/portrait.jpg"
        self.write("assets/" + key, "stock photo")
        self.publish()
        self.write(self.out / key, "user photo")
        before = snapshot(self.site)
        self.publish(success=False)
        self.assertEqual(snapshot(self.site), before)

    def test_legacy_manifest_adopts_identical_files_only(self):
        self.publication()
        key = "objects/portrait.jpg"
        source = self.write("assets/" + key, "first")
        self.publish()
        manifest = self.out / "files.json"
        legacy = json.loads(manifest.read_bytes())
        legacy.pop("sha256", None)
        self.write(manifest, legacy)
        source.write_bytes(b"second")
        before = snapshot(self.site)
        self.publish(success=False)
        self.assertEqual(snapshot(self.site), before)
        source.write_bytes(b"first")
        self.publish()
        record = json.loads(manifest.read_bytes())
        self.assertEqual(record["sha256"], {
            name: hashlib.sha256((self.out / name).read_bytes()).hexdigest()
            for name in [record["page"], *record["files"]]
        })
        source.write_bytes(b"second")
        self.publish()
        self.assertEqual((self.out / key).read_bytes(), b"second")

    def test_rollback_retains_concurrent_photo_and_recovery(self):
        self.publication()
        key = "objects/portrait.jpg"
        self.write("assets/" + key, "first")
        self.publish()
        self.write("assets/" + key, "second")
        result = self.publish(success=False, hook="""
            const rename = fs.renameSync;
            fs.renameSync = (from, to) => {
              if (path.resolve(to) === path.resolve('published/files.json')) {
                const photo = 'published/objects/portrait.jpg';
                if (fs.readFileSync(photo, 'utf8') !== 'second') throw new Error('not installed');
                fs.writeFileSync(photo, 'user photo');
                throw new Error('manifest rename failed');
              }
              rename(from, to);
            };
        """)
        self.assertEqual((self.out / key).read_bytes(), b"user photo")
        self.assertIn("incomplete rollback", result.stderr)
        recovery, = self.site.glob(".taste-publish-*")
        self.assertEqual((recovery / "previous" / key).read_bytes(), b"first")

    def test_publish_is_file_scoped_and_repeatable(self):
        self.publication()
        self.publish()
        self.write("assets/system.css", "revision")
        self.publish()
        tree = snapshot(self.out)
        manifest = json.loads(tree[Path("files.json")])
        self.assertEqual(tree[Path("system.css")], b"revision")
        self.assertEqual(tree[Path("objects/private/photo.jpg")], b"unrelated")
        self.assertEqual(tree[Path("shots/reference.jpg")], b"unrelated")
        self.assertIn(b'href="./system.css"', tree[Path("index.html")])
        self.assertIn(b'"paper"', tree[Path("effects/lab.html")])
        self.assertIn("effects/glow/effect.js", manifest["files"])
        self.assertNotIn("effects/unlisted/effect.js", manifest["files"])
        self.assertNotIn("objects/demo.html", manifest["files"])
        self.assertNotIn("objects/private/photo.jpg", manifest["files"])
        self.assertEqual(manifest["count"], len(manifest["files"]))
        self.assertEqual(manifest["bytes"], sum(len(tree[Path(key)]) for key in ["index.html", *manifest["files"]]))

    def test_late_input_error_leaves_publication_intact(self):
        self.publication()
        self.publish()
        before = snapshot(self.site)
        self.write("assets/system.css", "changed")
        self.write("library/palettes.json", "{")
        self.publish(success=False)
        self.assertEqual(snapshot(self.site), before)

    def test_missing_part_preserves_output_and_does_not_create_a_new_one(self):
        self.publication()
        self.publish()
        before = snapshot(self.site)
        objects = self.root / "assets/objects"
        objects.rename(objects.with_name("omitted"))
        for target in (self.out, self.site / "new/publication"):
            with self.subTest(target=target):
                result = self.invoke(EFFECTS, "publish", "--out", str(target), success=False)
                self.assertIn("assets/objects", result.stderr)
                self.assertEqual(snapshot(self.site), before)

    def test_stage_failure_precedes_every_replacement(self):
        self.publication()
        self.publish()
        before = snapshot(self.site)
        self.write("assets/system.css", "new")
        result = self.publish(success=False, hook="""
            const write = fs.writeFileSync;
            fs.writeFileSync = (file, data, ...args) => {
              if (String(data).includes('"page": "index.html"')) throw new Error('manifest staging failed');
              write(file, data, ...args);
            };
            fs.renameSync = () => { throw new Error('premature replacement'); };
        """)
        self.assertIn("manifest staging failed", result.stderr)
        self.assertEqual(snapshot(self.site), before)

    def test_publish_rolls_back_a_mid_commit_failure(self):
        self.publication()
        self.publish()
        before = snapshot(self.site)
        self.write("assets/system.css", "changed")
        self.write("assets/components/new/data.js", "new")
        result = self.publish(success=False, hook="""
            const rename = fs.renameSync;
            fs.renameSync = (from, to) => {
              if (path.resolve(to) === path.resolve('published/files.json'))
                throw new Error('manifest rename failed');
              rename(from, to);
            };
        """)
        self.assertIn("manifest rename failed", result.stderr)
        self.assertEqual(snapshot(self.site), before)

    def test_refuse_output_collision_without_ownership(self):
        self.publication()
        self.write(self.out / "index.html", "unrelated")
        before = snapshot(self.site)
        self.publish(success=False)
        self.assertEqual(snapshot(self.site), before)
        self.write(self.out / "files.json", {"page": "index.html", "count": 0, "files": []})
        before = snapshot(self.site)
        self.publish(success=False)
        self.assertEqual(snapshot(self.site), before)

    def test_protected_source_is_never_a_destination(self):
        self.publication()
        before = snapshot(self.root)
        for target in (self.root, self.root / "assets/site", self.root / "scripts/site"):
            with self.subTest(target=target):
                self.invoke(EFFECTS, "publish", "--out", str(target), success=False)
                self.assertEqual(snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
