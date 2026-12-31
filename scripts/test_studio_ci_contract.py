import re
from pathlib import Path
from unittest import TestCase

from scripts import studio_curator as curator


WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"
JOBS = {
    "studio-ci": {"validate-linux": "ubuntu-latest", "validate-windows": "windows-latest"},
    "studio-curator-check": {"studio-curator-audit": "ubuntu-slim"},
    "model-efficiency-check": {"verify-model-efficiency": "ubuntu-slim"},
}
OWNER_LOCAL = "github.actor != github.repository_owner || github.event_name == 'workflow_dispatch'"
PR = "github.event_name == 'pull_request'"
WINDOWS = (
    f"({OWNER_LOCAL}) && (vars.CI_WINDOWS_RUNNER != '' || github.ref == 'refs/heads/main'"
    " || startsWith(github.ref, 'refs/heads/release/') || github.event_name == 'workflow_dispatch')"
)
FAST_TESTS = "python -m unittest scripts.test_tool_references scripts.test_studio_ci_contract scripts.test_agent_scope.HookContracts -v"
DISCOVERY = 'python -m unittest discover -s scripts -p "test_*.py" --durations 15'
SHARED_GATES = (
    "python scripts/check_repository.py",
    "python scripts/sync_terminology.py --check",
    "python scripts/done_contract.py ci-check",
    "python scripts/wiki_sync.py index --check",
    "python scripts/model_efficiency.py audit",
    "python scripts/model_efficiency.py sync-agents --check",
    "python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200",
    "python scripts/studio_orchestrator.py audit-roster --format json",
    "python scripts/studio_orchestrator.py audit-pipelines --format json",
    "python scripts/grading_rubric.py anchors --format json",
    "python scripts/studio_curator.py check",
    "python scripts/shader_vfx_pipeline.py toolkit-audit",
    "python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share",
    "python scripts/studio_benchmark.py --strict",
    "python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json",
    FAST_TESTS,
)


def values(text: str, key: str) -> list[str]:
    lines = curator._iter_yaml_non_block_lines(text)
    fields = [clean.strip().removeprefix("- ").partition(":") for _, _, clean in lines]
    return [value.strip() for name, _, value in fields if name == key]


class StudioCIContract(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflows = {name: (WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8") for name in JOBS}
        cls.jobs = {}
        for text in cls.workflows.values():
            sections = re.split(r"(?m)^  ([\w-]+): *$", text.split("\njobs:\n", 1)[1])
            cls.jobs.update(zip(sections[1::2], sections[2::2], strict=True))

    def test_trigger_scope(self):
        text = self.workflows["studio-ci"]
        self.assertEqual(values(text, "branches"), ['["main"]', '["main", "staging"]'])
        self.assertEqual(values(text, "types"), ["[checks_requested]"])
        self.assertEqual(values(self.jobs["validate-windows"], "if"), [WINDOWS])
        for name, text in self.workflows.items():
            triggers = re.findall(r"(?m)^  ([\w-]+):", text.split("\non:\n")[1].split("\nconcurrency:")[0])
            expected = ["push", "pull_request", "merge_group"] if name == "studio-ci" else ["schedule"]
            self.assertEqual(triggers, [*expected, "workflow_dispatch"], name)

    def test_runner_limits(self):
        self.assertCountEqual(self.jobs, [job for jobs in JOBS.values() for job in jobs])
        for name, jobs in JOBS.items():
            text = self.workflows[name]
            self.assertEqual(values(text, "group"), [name + "-${{ github.ref }}"])
            self.assertEqual(values(text, "cancel-in-progress"), ["true"])
            self.assertEqual(values(text, "permissions"), [""])
            self.assertEqual(values(text, "contents"), ["read"])
            self.assertEqual(values(text, "continue-on-error"), [])
            for job, runner in jobs.items():
                with self.subTest(job=job):
                    body = self.jobs[job]
                    variable = "CI_WINDOWS_RUNNER" if runner == "windows-latest" else "CI_LINUX_RUNNER"
                    expected = "${{ fromJSON(vars.%s || '\"%s\"') }}" % (variable, runner)
                    self.assertEqual(values(body, "runs-on"), [expected])
                    self.assertRegex(" ".join(values(body, "timeout-minutes")), r"^[1-9]\d?$")

    def test_pinned_workflows(self):
        for job, body in self.jobs.items():
            with self.subTest(job=job):
                actions = [
                    "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1",
                    "actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0",
                ]
                if job == "validate-linux":
                    actions.append("actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0")
                active = curator._iter_yaml_non_block_lines(body)
                self.assertEqual([raw.split("uses: ", 1)[1] for _, raw, line in active if "uses: " in line], actions)

    def test_runtime_and_credentials(self):
        for job, body in self.jobs.items():
            with self.subTest(job=job):
                self.assertEqual(values(body, "python-version"), ['"3.12"'])
                self.assertEqual(values(body, "cache"), [])
                credentials = "${{ " + PR + " }}" if job == "validate-linux" else "false"
                self.assertEqual(values(body, "persist-credentials"), [credentials])
        linux = self.jobs["validate-linux"]
        self.assertEqual(values(linux, "node-version"), ['"24"'])
        self.assertEqual(values(linux, "package-manager-cache"), ["false"])

    def test_fast_gates_before_discovery(self):
        for job in JOBS["studio-ci"]:
            with self.subTest(job=job):
                commands = curator._extract_workflow_command_lines(self.jobs[job])
                self.assertEqual(commands[-1], DISCOVERY)
                for gate in SHARED_GATES:
                    self.assertEqual(commands.count(gate), 1, gate)

    def test_windows_commands_fail_independently(self):
        steps = self.jobs["validate-windows"].split("\n      - ")
        for step in steps:
            commands = curator._extract_workflow_command_lines(step)
            self.assertLessEqual(len(commands), 1, commands)

    def test_scheduled_audits(self):
        model = curator._extract_workflow_command_lines(self.jobs["verify-model-efficiency"])
        for gate in SHARED_GATES:
            if "model_efficiency.py" in gate:
                self.assertIn(gate, model)
        self.assertIn("python scripts/model_efficiency.py sync-gemini", model)
        audit = curator._extract_workflow_command_lines(self.jobs["studio-curator-audit"])
        self.assertIn('python scripts/studio_curator.py "${args[@]}"', audit)
        self.assertEqual(audit[-1], 'exit "${rc}"')

    def test_linux_native_and_node_suites(self):
        commands = curator._extract_workflow_command_lines(self.jobs["validate-linux"])
        for command in (
            "node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs",
            "node scripts/comment_rules.ts --strict .",
            "node --test scripts/test_*.mjs",
            '"g++",', '"-std=c++17",',
            'subprocess.run(["python", "scripts/telemetry_pipeline.py", "validate", str(spool)], check=True)',
        ):
            self.assertIn(command, commands)

    def test_pull_request_diff(self):
        linux = self.jobs["validate-linux"]
        header, *steps = linux.split("\n      - ")
        self.assertEqual(values(header, "if"), [OWNER_LOCAL])
        self.assertEqual([cond for step in steps for cond in values(step, "if")], [PR, PR])
        guarded = [step for step in steps if values(step, "if") == [PR]]
        for step in guarded:
            self.assertEqual(values(step, "BASE_REF"), ["${{ github.base_ref }}"])
        self.assertEqual([values(step, "run") for step in guarded], [
            ['sh scripts/ci_fetch_target_branch.sh "$BASE_REF"'],
            ['node scripts/comment_rules.ts --diff "origin/$BASE_REF" --why-only'],
        ])
