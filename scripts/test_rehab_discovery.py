import ast
import sys
import unittest
from graphlib import TopologicalSorter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPTS.parent))

from scripts import studio_orchestrator as so


def _local_imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "scripts" or (node.level == 1 and not node.module):
                names.update(alias.name for alias in node.names)
            elif node.module:
                names.add(node.module)
    return {name.removeprefix("scripts.").split(".")[0] for name in names}


class DiscoveryTests(unittest.TestCase):
    def test_portable_workspace_reaches_artist_briefs_and_pipeline_routes(self):
        root = SCRIPTS.parent
        layout = "../_colab-shared/{inbox,outbox/<project>,scripts,logs}"
        capability = so.build_capability_map(root, include_global=False)
        surfaces = [so.format_capability_map_markdown(capability)]
        for name in ("3d-character", "3d-prop", "audio-voice"):
            route = so.route_pipeline(root, name)
            self.assertEqual(route["colab_blackwell_compute"]["shared_workspace"], layout)
            surfaces.append(so.format_route_pipeline_markdown(route))
        for surface in surfaces:
            self.assertIn(layout, surface)
        for role in capability["colab_blackwell_compute"]["eligible_roles"]:
            brief = so.build_delegation_brief(root, role, "Run heavy asset compute")
            surfaces.append(brief["part_4_acceptance_and_oracles"]["colab_blackwell_compute"])
        for surface in surfaces:
            self.assertNotRegex(surface, r"\b[A-Za-z]:[\\/]")
            for required in ("COLAB_SHARED_ROOT", "../_colab-shared/", "primary checkout", "Stop if the directory or wrapper is missing"):
                self.assertIn(required, surface)

    def test_studio_import_graph_is_acyclic(self):
        modules = {path.stem: path for path in SCRIPTS.glob("*.py")}
        pending = {"check_repository", "done_contract", "studio_orchestrator", "model_efficiency"}
        graph = {}
        while pending:
            name = pending.pop()
            graph[name] = _local_imports(modules[name]) & modules.keys()
            pending.update(graph[name] - graph.keys())
        TopologicalSorter(graph).prepare()

    def test_mixed_acl_keeps_readable_skills_then_falls_back_when_all_denied(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            denied = root / "blender-bad" / "SKILL.md"
            readable = root / "blender-good" / "SKILL.md"
            for path in (denied, readable):
                path.parent.mkdir()
                path.write_text(f"---\nname: {path.parent.name}\n---\n", encoding="utf-8")
            blocked = {denied}
            read_text = Path.read_text

            def guarded_read(path, *args, **kwargs):
                if path in blocked:
                    raise PermissionError("ACL denied")
                return read_text(path, *args, **kwargs)

            with patch.object(Path, "read_text", guarded_read):
                mixed = so._scan_global_toolkits(root, include_all=True)
                self.assertEqual(mixed["source"], "live_scan")
                self.assertEqual([item["name"] for item in mixed["toolkits"]], ["blender-good"])
                blocked.add(readable)
                fallback = so._scan_global_toolkits(root, include_all=True)
                self.assertEqual(fallback["source"], "advisory_fallback")
                self.assertTrue(fallback["toolkits"])


class CatalogProfileTests(unittest.TestCase):
    def setUp(self):
        from scripts import check_repository

        self.check = check_repository
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.profile = self.root / ".gemini/agents/reviewer.md"
        self.profile.parent.mkdir(parents=True)
        (self.root / "studio").mkdir()
        for path in (*self.check.REQUIRED_STUDIO_FILES, ".gitlab-ci.yml"):
            (self.root / path).touch()
        (self.root / "studio/ROSTER.md").write_text(
            "| Role ID | Owns |\n|---|---|\n| [reviewer](../.agents/skills/reviewer/SKILL.md) | Review |\n",
            encoding="utf-8",
        )
        skill = self.root / ".agents/skills/reviewer/SKILL.md"
        skill.parent.mkdir(parents=True)
        sections = "".join(f"## {heading}\nReview reports.\n" for heading in self.check.REQUIRED_ROLE_SKILL_SECTIONS)
        skill.write_text(
            "---\nname: reviewer\ndescription: Review reports\n---\n" + sections + "External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )

    def write_profile(self, permissions):
        self.profile.write_text(
            "---\nname: reviewer\ndescription: Review reports\nkind: local\nmodel: inherit\n"
            f"{permissions}\n---\nFollow .agents/skills/reviewer/SKILL.md.\n",
            encoding="utf-8",
        )

    def test_catalog_inspection_does_not_authorize_writes(self):
        self.write_profile("read_only: false\ntools: [read_file]\nwrite_globs: [reports/**]")
        self.assertEqual(self.check.validate(self.root), [])
        data, _ = self.check.parse_frontmatter(self.profile.read_text(encoding="utf-8"))
        self.assertEqual(self.check.profile_errors(data, "reviewer"), ["write_globs require a write tool"])
        with self.assertRaisesRegex(ValueError, "write_globs require a write tool"):
            so.load_studio_agents(self.root)
        (self.root / "scripts").mkdir()
        self.assertEqual(self.check.validate(self.root), ["reviewer.md: write_globs require a write tool"])
        self.write_profile("read_only: false\ntools: [edit_file]\nwrite_globs: [reports/**]")
        self.assertEqual(self.check.validate(self.root), [])

    def test_catalog_keeps_permission_and_glob_checks(self):
        for fields, error in (
            ("read_only: true\ntools: [read_file]", "must declare empty write_globs"),
            ("read_only: maybe\ntools: [read_file]", "read_only must be true or false"),
            ("tools: [read_file]", "write_globs require a write tool"),
            ("read_only: false", "write_globs require a write tool"),
            ("read_only: false\ntools: []", "write_globs require a write tool"),
            ("read_only: false\ntools: [read_file, run_command]", "write_globs require a write tool"),
            ("read_only: false\ntools: read_file", "tools must be a YAML list"),
        ):
            with self.subTest(fields=fields):
                self.write_profile(f"{fields}\nwrite_globs: [reports/**]")
                self.assertIn(error, "\n".join(self.check.validate(self.root)))
        self.write_profile("read_only: false\ntools: [read_file]\nwrite_globs: [reports/**, ../outside]")
        self.assertIn("reviewer.md: Unsafe write_glob '../outside'", self.check.validate(self.root))
        self.write_profile("read_only: false\ntools: [write_file]\nwrite_globs: []")
        self.assertIn("reviewer.md: write tools require nonempty write_globs", self.check.validate(self.root))


if __name__ == "__main__":
    unittest.main()
