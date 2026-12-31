from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import engine_qa_pipeline as qa


class WebConfigTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "web"
        self.package = "node_modules/@studio/base/"
        self.strict = {"compilerOptions": {"strict": True}}
        self.loose = {"compilerOptions": {"strict": False}}
        self.solution = self.strict | {"files": [], "references": [{"path": "./app.json"}]}
        self.app = {"compilerOptions": {"composite": True}, "files": ["src/app.ts"]}
        self.write("package.json", {"version": "1.0.0", "scripts": {"build": "tsc -b"},
                                    "devDependencies": {"typescript": "5.9.3"}})
        self.write("tsconfig.json", self.solution)
        self.write("src/app.ts", b"export const n: number = 2;")

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return path

    def verify(self, valid, message=None):
        with redirect_stdout(StringIO()) as output:
            code = qa.main(["verify-web", str(self.root)])
        report = json.loads(output.getvalue())
        self.assertIs(report["valid"], valid, report)
        self.assertEqual(code, 0 if valid else 1)
        self.assertEqual(bool(report["errors"]), not valid)
        if message:
            self.assertIn(message, "\n".join(report["errors"]))

    def test_bom_and_bad_bytes(self):
        for strict in (True, False):
            with self.subTest(strict=strict):
                doc = self.app | {"compilerOptions": {"composite": True, "strict": strict}}
                self.write("app.json", json.dumps(doc).encode("utf-8-sig"))
                self.verify(strict)
        self.write("app.json", b"\xff")
        self.verify(False, "app.json: invalid JSON")
        self.write("app.json", self.strict)
        self.write("tsconfig.json", json.dumps(self.solution).encode("utf-8-sig"))
        self.verify(True)

    def test_installed_strict_and_overrides(self):
        self.write(self.package + "package.json", {"name": "@studio/base", "version": "1.0.0"})
        self.write(self.package + "strict.json", self.strict)
        inherited = self.app | {"extends": "@studio/base/strict.json"}
        self.write("app.json", inherited)
        self.verify(True)
        self.write("app.json", inherited | self.loose)
        self.verify(False, "compilerOptions.strict")
        self.write("app.json", inherited)
        self.write(self.package + "strict.json", self.loose)
        self.verify(False, "compilerOptions.strict")
        self.write(self.package + "strict.json", b"\xff")
        self.verify(False, "strict.json: invalid JSON")

    def test_nearest_package_and_ordered_bases(self):
        self.write("tsconfig.json", self.solution | {"references": [{"path": "./client"}]})
        self.write(self.package + "tsconfig.json", self.strict)
        self.write("client/tsconfig.json", {"extends": "@studio/base"})
        self.verify(True)
        self.write("client/" + self.package + "package.json", {"tsconfig": "configs/entry.json"})
        self.write("client/" + self.package + "configs/entry.json", {"extends": "./defaults"})
        self.write("client/" + self.package + "configs/defaults.json", self.loose)
        self.verify(False, "compilerOptions.strict")
        self.write("node_modules/shared/strict.json", self.strict)
        self.write("client/tsconfig.json", {"extends": ["@studio/base", "shared/strict"]})
        self.verify(True)
        self.write("client/tsconfig.json", {"extends": ["shared/strict", "@studio/base"]})
        self.verify(False, "compilerOptions.strict")

    def test_package_files_and_fallbacks(self):
        self.write("node_modules/base.json", self.strict)
        self.write("node_modules/base/tsconfig.json", self.loose)
        for ref in ("base", "base.json"):
            with self.subTest(ref=ref):
                self.write("app.json", {"extends": ref})
                self.verify(True)
        self.write(self.package + "package.json", {"tsconfig": "missing"})
        self.write(self.package + "tsconfig.json", self.strict)
        self.write("app.json", {"extends": "@studio/base"})
        self.verify(True)
        self.write("tsconfig.json", self.solution | {"references": [{"path": "./client"}]})
        self.write("client/tsconfig.json", {"extends": "@studio/base/strict.json"})
        self.write("client/" + self.package + "package.json", {"exports": {".": "./entry.json"}})
        self.write(self.package + "strict.json", self.strict)
        self.verify(True)

    def test_package_exports(self):
        self.write(self.package + "strict.json", self.loose)
        self.write(self.package + "actual.json", self.strict)
        self.write("app.json", {"extends": "@studio/base/strict.json"})
        self.write(self.package + "package.json", {"exports": {"./strict.json": "./actual.json"}})
        self.verify(True)
        self.write(self.package + "package.json", {"exports": {".": "./actual.json"}})
        self.write(self.package + "strict.json", self.strict)
        self.verify(False)

    def test_malformed_and_missing_bases(self):
        self.write(self.package + "strict.json", self.strict)
        for value in ("missing/strict.json", "not-installed", "@studio/base/absent", "", 42, None,
                      ["@studio/base/strict.json", {}], "./bad\0file", "@studio/base/../base/strict.json"):
            with self.subTest(value=value):
                self.write("app.json", self.strict | {"extends": value})
                self.verify(False, "extends")
        self.write("app.json", {"extends": "@studio/base"})
        self.write(self.package + "tsconfig.json", self.strict)
        for manifest in (b"\xff", b"{", [], {"tsconfig": 3}, {"tsconfig": "/outside.json"}):
            with self.subTest(manifest=manifest):
                self.write(self.package + "package.json", manifest)
                self.verify(False)

    def test_no_escape_or_external_package_lookup(self):
        self.write("../node_modules/base/tsconfig.json", self.strict)
        self.write("app.json", {"extends": "base"})
        self.verify(False)
        outside = self.write("../outside.json", self.strict).resolve()
        self.write("app.json", {"extends": "../outside.json"})
        self.verify(False, "escapes project root")
        self.write("app.json", {"extends": "@studio/base"})
        self.write(self.package + "package.json", {"tsconfig": "../../../../outside.json"})
        self.verify(False)
        self.write(self.package + "package.json", {"tsconfig": "strict.json"})
        linked = self.write(self.package + "strict.json", self.strict)
        resolve = Path.resolve
        with patch.object(Path, "resolve", lambda path: outside if path == linked else resolve(path)):
            self.verify(False)
        self.write("tsconfig.json", self.solution | {"references": [{"path": "bad\0name"}]})
        self.verify(False)

    def test_nested_reference_cycles_and_shared_projects(self):
        def project(*paths):
            return self.strict | {"references": [{"path": name} for name in paths]}

        self.write("tsconfig.json", project("./client", "./lib") | {"files": []})
        self.write("client/tsconfig.json", project("../shared"))
        self.write("lib/tsconfig.json", project("../shared/tsconfig.json"))
        self.write("shared/tsconfig.json", self.strict)
        self.verify(True)
        for edge in ("../client", "..", "../lib"):
            with self.subTest(edge=edge):
                self.write("shared/tsconfig.json", project(edge))
                self.verify(False, "cyclic")

    def test_nested_reference_validation(self):
        self.write("app.json", self.strict | {"references": [{"path": "./lib"}]})
        self.verify(False, "does not exist")
        self.write("lib/tsconfig.json", self.loose)
        self.verify(False, "compilerOptions.strict")
        self.write("lib/tsconfig.json", {"files": [], "references": [{"path": "./leaf.json"}]})
        self.write("lib/leaf.json", self.strict)
        self.verify(True)
        self.write("lib/leaf.json", self.strict | {"references": [{}]})
        self.verify(False, "requires a non-empty path")
        self.write("lib/leaf.json", self.strict | {"references": [{"path": "../../outside.json"}]})
        self.verify(False, "escapes project root")

    def test_solution_cannot_reference_itself(self):
        for ref in (".", "./tsconfig.json"):
            with self.subTest(ref=ref):
                self.write("tsconfig.json", self.solution | {"references": [{"path": ref}]})
                self.verify(False, "cyclic")

    def test_malformed_options_and_decoding(self):
        self.write("app.json", self.strict | {"extends": "@studio/base"})
        for doc in ([], {"compilerOptions": None}, {"compilerOptions": {"strict": "true"}},
                    b'{"compilerOptions":{"strict":true},"value":NaN}', b'{"compilerOptions":{"strict":tr/**/ue}}'):
            with self.subTest(doc=doc):
                self.write(self.package + "tsconfig.json", doc)
                self.verify(False)
        self.write("app.json", self.strict)
        self.write("package.json", b"\xff")
        self.verify(False, "package.json: invalid JSON")

    def test_cycle_and_jsonc(self):
        self.write("app.json", {"extends": "@studio/base"})
        self.write(self.package + "tsconfig.json", {"extends": "@studio/base", **self.strict})
        self.verify(False, "cyclic")
        note = 'https://host/a/*keep*/ "escaped" , ] // end'
        content = '{"compilerOptions":{"strict":true,"note":' + json.dumps(note) + ',/* end */}, // line\n}'
        base = self.write(self.package + "tsconfig.json", content.encode("utf-8-sig"))
        self.verify(True)
        options, _, errors = qa._load_tsconfig_compiler_options(base, self.root)
        self.assertEqual(errors, [])
        self.assertEqual(options["note"], note)
