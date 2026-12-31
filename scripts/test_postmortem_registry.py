from __future__ import annotations
import copy, functools, io, json, subprocess, sys, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch
WORKSPACE = Path(__file__).resolve().parents[1]
if str(WORKSPACE) not in sys.path: sys.path.insert(0, str(WORKSPACE))
from scripts import postmortem_registry as pr
CID_FAC, CID_D3 = "factorio-gui-autosave-invalidation", "diablo-iii-auction-house-reward-displacement"
CID_D2R, CID_CON = "diablo-ii-resurrected-reconnect-outages", "concord-commercial-withdrawal"
POL_CON, SID_FAC = "publisher_commercial_notice_no_root_cause", "pm_factorio_gui_autosave_invalidation"
SONY_NORM = "https://SONYINTERACTIVE.COM:443/en/news/blog/x/../an-%75pdate-from-playstation-studios/?a=1#b"
S0, T0 = (lambda c: c["primary_sources"][0]), (lambda c: c["regression_templates"][0])
STARTER_CASE_IDS = {CID_FAC, CID_D3, CID_D2R, CID_CON}
STARTER_SCENARIO_IDS = {SID_FAC, "pm_d3_reward_displacement", "pm_d2r_reconnect_storm_loss",
                        "pm_concord_early_uptake_and_retention_gate"}
def _invoke(argv: list[str]) -> tuple[int, str]:
    sink, err = io.StringIO(), io.StringIO()
    with redirect_stdout(sink), redirect_stderr(err): code = pr.main(argv)
    if err.getvalue(): raise AssertionError(f"unexpected_stderr:{err.getvalue()}")
    return code, sink.getvalue()
class PostmortemRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        tmpdir = TemporaryDirectory(prefix="astra-pm-test-"); self.addCleanup(tmpdir.cleanup)
        self.tmp, self.catalog_doc = Path(tmpdir.name), pr.load_catalog(pr.DEFAULT_CATALOG)
    def _write_mutated(self, filename: str, doc: dict) -> Path:
        (out := self.tmp / filename).write_text(json.dumps(doc, indent=2), encoding="utf-8"); return out
    def _audit(self, path: Path) -> dict: return pr.audit_catalog(path, repo_root=WORKSPACE)
    def _audit_mutated(self, filename: str, doc: dict) -> dict: return self._audit(self._write_mutated(filename, doc))
    def _case_by_id(self, doc: dict, cid: str) -> dict: return next(c for c in doc["cases"] if c["id"] == cid)
    def _mut_case(self, filename: str, cid: str, fn: Any) -> tuple[Path, dict]:
        doc = copy.deepcopy(self.catalog_doc); case = self._case_by_id(doc, cid); fn(case)
        return self._write_mutated(filename, doc), case
    def _audit_case(self, name: str, cid: str, fn: Any) -> dict: return self._audit(self._mut_case(name, cid, fn)[0])
    def _assert_blocked(self, path: Path) -> None:
        with self.assertRaises(pr.CatalogValidationError): pr.search_cases(path, query="concord", repo_root=WORKSPACE)
        with self.assertRaises(pr.CatalogValidationError): pr.emit_regressions(path, repo_root=WORKSPACE)
    def _assert_fail_all(self, path: Path, label: str, *req_errs: str, no_leak: str = "") -> None:
        res = self._audit(path)
        self.assertTrue((res["valid"], res["verdict"]) == (False, "FAIL")
                        and all(e in res["errors"] for e in req_errs), (label, res["errors"]))
        self._assert_blocked(path)
        for sub in ("audit", "search", "emit-regressions"):
            code, out = _invoke([sub, "--catalog", str(path)]); pay = json.loads(out)
            self.assertTrue((code, pay["verdict"], pay["valid"]) == (1, "FAIL", False)
                            and all(e in pay["errors"] for e in req_errs), (label, sub, pay))
            if no_leak: self.assertNotIn(no_leak, out, (label, sub))
    def _run_cli(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-B", str(WORKSPACE / "scripts/postmortem_registry.py"), *argv],
                              cwd=WORKSPACE, capture_output=True, text=True, check=False)
    def _assert_subproc_all(self, path: Path, ok: bool, label: str, no_leak: str = "") -> None:
        exp = (0, "", "PASS", True) if ok else (1, "", "FAIL", False)
        for sub in ("audit", "search", "emit-regressions"):
            p = self._run_cli([sub, "--catalog", str(path)]); pay = json.loads(p.stdout)
            self.assertEqual((p.returncode, p.stderr, pay["verdict"], pay["valid"]), exp, (label, sub))
            if no_leak: self.assertNotIn(no_leak, p.stdout, (label, sub))
    def test_concord_preserves_epistemic_boundary(self) -> None:
        ok, concord = self._audit(pr.DEFAULT_CATALOG), self._case_by_id(self.catalog_doc, CID_CON)
        self.assertEqual((ok["valid"], ok["verdict"], ok["case_count"], ok["errors"]), (True, "PASS", 4, []))
        self.assertEqual((concord["single_defect_claim_disallowed"], concord["cause_classification"],
                          concord["epistemic_policy"], " ".join(concord["epistemic_boundary"].split())),
                         (True, "commercial_outcome_only", POL_CON, pr.COMMERCIAL_ONLY_BOUNDARIES[POL_CON]))
        for bc, req in (("single_design_defect", "forbidden_classification"),
                        ("verified_system_defect", f"epistemic_boundary_violation:{CID_CON}")):
            p, _ = self._mut_case(f"concord_{bc}.json", CID_CON, lambda c, v=bc: c.update(cause_classification=v))
            res = self._audit(p)
            self.assertTrue(not res["valid"] and any(req in e for e in res["errors"])
                            and any("epistemic_boundary_violation" in e for e in res["errors"]), res["errors"])
            c, o = _invoke(["audit", "--catalog", str(p)]); self.assertEqual((c, json.loads(o)["valid"]), (1, False))
    def test_starter_cases_sources_titles_roles_and_audit_rejections(self) -> None:
        self.assertEqual({case["id"] for case in self.catalog_doc["cases"]}, STARTER_CASE_IDS)
        fac = self._case_by_id(self.catalog_doc, CID_FAC); t = {s["url"]: s["title"] for s in fac["primary_sources"]}
        self.assertEqual((t["https://factorio.com/blog/post/fff-288"], t["https://factorio.com/blog/post/fff-372"]),
                         ("Friday Facts #288 - New remnants, More bugs", "Friday Facts #372 - 2022 recap"))
        self.assertIn("automated graphical testing", fac["summary"].lower())
        agents_dir = WORKSPACE / ".gemini" / "agents"
        for case in self.catalog_doc["cases"]:
            self.assertTrue(case["primary_sources"] and all(
                s["url"].startswith("https://") and s["source_type"] in pr.ALLOWED_PRIMARY_SOURCE_TYPES
                for s in case["primary_sources"]), case)
            for role in (*case["owning_roles"], *(r for t in case["regression_templates"] for r in t["target_roles"])):
                self.assertTrue((agents_dir / f"{role}.md").is_file(), role)
        for name, cid, mutate, tokens in (
            ("empty_eb", CID_FAC, lambda c: c.update(epistemic_boundary="   "), ("missing_epistemic_boundary",)),
            ("bad_role", CID_D3, lambda c: c["owning_roles"].append("bad_role_x"), ("unknown_role", "bad_role_x")),
            ("http_url", CID_FAC, lambda c: S0(c).update(url="http://factorio.com/blog/post/fff-288"),
             ("invalid_source_url",))):
            res = self._audit_case(f"{name}.json", cid, mutate)
            self.assertTrue(not res["valid"] and any(all(t in e for t in tokens) for e in res["errors"]), (name, res))
        self.assertFalse(self._audit(self.tmp / "does_not_exist.json")["valid"])
    def test_search_cases_ranking_role_and_classification_filters(self) -> None:
        for q, top in (
            ("auction house reward displacement", CID_D3), ("gui crash autosave invalidated object", CID_FAC),
            ("reconnect storm save rollback", CID_D2R), ("concord commercial withdrawal uptake", CID_CON)):
            hits = pr.search_cases(pr.DEFAULT_CATALOG, query=q)
            self.assertTrue(hits and hits[0]["id"] == top and hits[0]["score"] > 0, q)
        for kwargs, exp in (({"role": "netcode_backend_engineer"}, [CID_D2R]), ({"role": "economy_designer"}, [CID_D3]),
                            ({"classification": "commercial_outcome_only"}, [CID_CON])):
            self.assertEqual([c["id"] for c in pr.search_cases(pr.DEFAULT_CATALOG, **kwargs)], exp)
        self.assertEqual((len(pr.search_cases(pr.DEFAULT_CATALOG, classification="verified_system_defect")),
                          pr.search_cases(pr.DEFAULT_CATALOG, query="zzzznonexistenttoken9999")), (3, []))
    def test_emit_regressions_filters_errors_and_cli_json_markdown(self) -> None:
        all_regs = pr.emit_regressions(pr.DEFAULT_CATALOG)
        self.assertEqual({r["scenario_id"] for r in all_regs}, STARTER_SCENARIO_IDS)
        self.assertTrue(all(r["epistemic_boundary"] and r["oracle_assertions"] for r in all_regs))
        for kw in ({"case_id": CID_FAC}, {"role": "ui_designer"}):
            self.assertEqual([r["scenario_id"] for r in pr.emit_regressions(pr.DEFAULT_CATALOG, **kw)], [SID_FAC])
        c1, o1 = _invoke(["emit-regressions", "--case-id", "unknown-case-404"])
        c2, o2 = _invoke(["emit-regressions", "--case-id", "unknown-case-404", "--format", "markdown"])
        self.assertTrue((c1, json.loads(o1)["error"], c2) == (1, "case_not_found:unknown-case-404", 1)
                        and "case_not_found:unknown-case-404" in o2)
        for argv, check in (
            (["audit", "--format", "markdown"], lambda o: "# Postmortem Catalog Audit (PASS)" in o),
            (["search", "--query", "auction house"], lambda o: json.loads(o)["cases"][0]["id"] == CID_D3),
            (["search", "--query", "concord", "--format", "markdown"], lambda o: f"`{CID_CON}`" in o),
            (["emit-regressions", "--role", "publishing_strategist"], lambda o: json.loads(o)["count"] == 1),
            (["emit-regressions", "--format", "markdown"], lambda o: "`pm_d2r_reconnect_storm_loss`" in o)):
            code, out = _invoke(argv); self.assertTrue(code == 0 and check(out), argv)
        proc = self._run_cli(["audit", "--format", "json"])
        self.assertEqual((proc.returncode, json.loads(proc.stdout)["valid"]), (0, True), proc.stderr)
    def test_mutated_catalog_blocks_search_and_emit_regressions(self) -> None:
        p, _ = self._mut_case("concord_single_gate.json", CID_CON,
                              lambda c: c.update(cause_classification="single_design_defect"))
        for fn in (pr.load_validated_catalog, pr.load_validated_catalog_with_audit,
                   lambda x, **k: pr.search_cases(x, query="concord", **k),
                   lambda x, **k: pr.search_catalog(x, query="concord", **k), pr.emit_regressions):
            with self.assertRaises(pr.CatalogValidationError): fn(p, repo_root=WORKSPACE)
        cs, os_ = _invoke(["search", "--catalog", str(p), "--query", "concord", "--format", "json"])
        ce, oe = _invoke(["emit-regressions", "--catalog", str(p), "--format", "json"])
        cm, om = _invoke(["search", "--catalog", str(p), "--format", "markdown"])
        ps, pe = json.loads(os_), json.loads(oe)
        self.assertTrue((cs, ps["verdict"], ps["valid"], ps["cases"], cm) == (1, "FAIL", False, [], 1)
                        and "(FAIL)" in om and any("forbidden_classification" in e for e in ps["errors"]))
        self.assertTrue((ce, pe["verdict"], pe["valid"], pe["scenarios"], pe["regressions"])
                        == (1, "FAIL", False, [], []) and any("forbidden_classification" in e for e in pe["errors"]))
    def test_url_parsing_and_source_type_allowlist_guards(self) -> None:
        for idx, u in enumerate((
            "https://:443", "https://[", "https://localhost/post", "https://.factorio.com/post",
            "https://factorio.com./post", "https://factorio.com:99999/post", "https://factorio.com:0/post",
            "https://factorio.com:/post", "https://127.0.0.1/post")):
            res = self._audit_case(f"bad_url_{idx}.json", CID_FAC, lambda c, x=u: S0(c).update(url=x))
            self.assertTrue(not res["valid"] and any("invalid_source_url" in e for e in res["errors"]), u)
        self.assertTrue(self._audit_case(
            "port_ok.json", CID_FAC, lambda c: S0(c).update(url="https://factorio.com:443/blog/post/fff-288"))["valid"])
        for bt in ("unverified_rumor", "anonymous_leak", "speculation", "random_blog"):
            res_r = self._audit_case(f"rumor_{bt}.json", CID_D3, lambda c, t=bt: c.update(
                primary_sources=[{"title": "Forum leak", "url": "https://example.com/post", "source_type": t}]))
            self.assertTrue(not res_r["valid"] and any("invalid_source_type" in e for e in res_r["errors"]), bt)
    def test_commercial_policy_and_canonical_epistemic_boundary_guards(self) -> None:
        canonical = pr.COMMERCIAL_ONLY_BOUNDARIES[POL_CON]
        r = self._audit_case("no_flag.json", CID_CON, lambda c: c.pop("single_defect_claim_disallowed"))
        self.assertTrue(not r["valid"] and any("single_defect_claim_disallowed_required" in e for e in r["errors"]))
        for idx, bf in enumerate((False, "true", 1, None)):
            self.assertFalse(self._audit_case(
                f"bf_{idx}.json", CID_CON, lambda c, f=bf: c.update(single_defect_claim_disallowed=f))["valid"])
        for idx, bp in enumerate((None, "", "custom_policy", [POL_CON])):
            res_bp = self._audit_case(f"bp_{idx}.json", CID_CON, lambda c, p=bp: (
                c.pop("epistemic_policy", None) if p is None else c.update(epistemic_policy=p)))
            self.assertTrue(not res_bp["valid"] and f"unapproved_epistemic_policy:{CID_CON}" in res_bp["errors"])
        pub_s = [{"title": "Notice", "url": "https://example.com/n", "source_type": "publisher_withdrawal_notice"}]
        self.assertIn(f"unapproved_epistemic_boundary:{CID_FAC}", self._audit_case(
            "pub_only_other.json", CID_FAC, lambda c: c.update(primary_sources=pub_s))["errors"])
        for idx, text in enumerate((
            f"{canonical} One design defect alone caused the withdrawal.",
            f"{canonical} The sole cause of the withdrawal was a design defect.",
            "Commercial withdrawal was caused by a single design defect.",
            "Public notices do not discuss budget, confirming a single design defect.",
            "Commercial withdrawal happened shortly after launch.")):
            p, _ = self._mut_case(f"bad_eb_{idx}.json", CID_CON, lambda c, t=text: c.update(epistemic_boundary=t))
            self.assertIn(f"unapproved_epistemic_boundary:{CID_CON}", self._audit(p)["errors"]); self._assert_blocked(p)
    def test_commercial_only_published_fields_reject_unapproved_claims(self) -> None:
        claim = "The withdrawal stemmed exclusively from one design flaw."
        self.assertIn(POL_CON, pr.COMMERCIAL_ONLY_POLICIES)
        muts = [
            *((f"{k}_app", lambda c, f=k: c.update({f: f"{c[f]} {claim}"}), tag)
              for k, tag in (("id", "case_id"), ("game", "game"), ("studio", "studio"), ("summary", "summary"))),
            ("src_title", lambda c: S0(c).update(title=f"{S0(c)['title']} {claim}"), "source_title"),
            ("src_url", lambda c: S0(c).update(
                url="https://blog.playstation.com/2024/09/03/single-design-flaw"), "source_url"),
            ("scenario_id", lambda c: T0(c).update(scenario_id=f"{T0(c)['scenario_id']} {claim}"), "scenario_id"),
            *((k, lambda c, f=f: c.update({f: claim}), t) for k, f, t in (
                ("extra_field", "editorial_note", "extra_field"), ("summary_rep", "summary", "summary"))),
            *((k, lambda c, f=f: c[f].append(claim), t) for k, f, t in (
                ("symptom_app", "symptoms", "symptom"), ("question_app", "design_gate_questions", "question"))),
            ("fault_rep", lambda c: T0(c).update(injected_fault=claim), "fault"),
            ("assert_app", lambda c: T0(c)["oracle_assertions"].append(claim), "assertion"),
            ("assert_edit", lambda c: T0(c)["oracle_assertions"].__setitem__(
                0, f"{T0(c)['oracle_assertions'][0]} {claim}"), "assertion"),
            ("extra_tmpl", lambda c: c["regression_templates"].append({
                "scenario_id": "pm_concord_extra", "injected_fault": claim, "oracle_assertions": [claim],
                "target_roles": ["game_director"]}), "fault")]
        for label, mutate, tag in muts:
            p, case = self._mut_case(f"concord_pub_{label}.json", CID_CON, mutate)
            self._assert_fail_all(p, label, f"unapproved_commercial_{tag}:{case['id']}")
        def _ws(c: dict) -> None:
            c["summary"] = f"  {c['summary'].replace(' ', '  ')}\n"
            T0(c)["oracle_assertions"][0] = f"  {T0(c)['oracle_assertions'][0].replace(' ', '  ')}  "
        self.assertTrue(self._audit_case("concord_ws_ok.json", CID_CON, _ws)["valid"])
    def test_compound_commercial_identity_bypass_probes(self) -> None:
        claim, cid_v2 = "A single design defect solely caused the withdrawal.", "concord-commercial-withdrawal-v2"
        self.assertEqual(pr._url_base(SONY_NORM.replace("https://", "HTTPS://")),
                         "https://sonyinteractive.com/en/news/blog/an-update-from-playstation-studios")
        for bad_u in ("http://blog.playstation.com/x", "https://[", None, ""): self.assertEqual(pr._url_base(bad_u), "")
        self.assertFalse(pr._is_commercial_only_case({"game": "Concordia", "studio": "Other"}, "other-ui-bug", []))
        def _strip(c: dict, nid: str) -> dict:
            c.pop("single_defect_claim_disallowed", None); c.pop("epistemic_policy", None)
            c.update(id=nid, game="Other Shooter", studio="Other Studio", cause_classification="verified_system_defect",
                     summary=claim, epistemic_boundary="Developer postmortem.", primary_sources=[
                         {"title": "Postmortem", "url": "https://example.com/post",
                          "source_type": "developer_engineering_postmortem"}])
            T0(c).update(scenario_id=f"pm_{nid.replace('-', '_')}", oracle_assertions=[claim]); return c
        p_r5, _ = self._mut_case("compound_r5_exact.json", CID_CON, lambda c: (
            c.update(id=cid_v2, cause_classification="verified_system_defect", summary=claim),
            S0(c).update(source_type="publisher_official_statement"), T0(c)["oracle_assertions"].__setitem__(0, claim)))
        self._assert_fail_all(
            p_r5, "exact_r5_compound", f"epistemic_boundary_violation:{cid_v2}:must_be_commercial_outcome_only",
            *(f"unapproved_commercial_{t}:{cid_v2}" for t in ("source_type", "summary", "assertion")))
        self._assert_subproc_all(p_r5, False, "exact_r5_compound")
        sony_q = "https://SONYINTERACTIVE.COM/en/news/blog/an-update-from-playstation-studios?ref=1#top"
        for label, nid, restore in (
            ("url_q", "renamed-url-v2", lambda c: S0(c).update(url=sony_q, source_type="publisher_official_statement")),
            ("url_norm", "renamed-url-norm", lambda c: S0(c).update(url=SONY_NORM)),
            ("game", "renamed-game-v2", lambda c: c.update(game="Concord")),
            ("studio", "renamed-studio-v2", lambda c: c.update(studio="Firewalk Studios")),
            ("title", "renamed-title-v2", lambda c: S0(c).update(title="An Update from PlayStation Studios")),
            ("policy", "renamed-policy-v2", lambda c: c.update(epistemic_policy=POL_CON))):
            p, _ = self._mut_case(f"compound_{label}.json", CID_CON, lambda c, n=nid, r=restore: r(_strip(c, n)))
            self._assert_fail_all(p, label, f"epistemic_boundary_violation:{nid}:must_be_commercial_outcome_only",
                                  f"unapproved_commercial_source_type:{nid}")
        p_st, _ = self._mut_case("concord_bad_stype.json", CID_CON,
                                 lambda c: S0(c).update(source_type="publisher_official_statement"))
        self._assert_fail_all(p_st, "concord_bad_stype", f"unapproved_commercial_source_type:{CID_CON}")
    def test_token_boundaries_benign_concordia_and_global_subject_claims(self) -> None:
        claim, nfc, nfd = "Concord failed solely because of one design flaw.", "Concord\u00e2ncia", "Concorda\u0302ncia"
        for pos in ("Concord", "Concord2", "Concord\u2122", "concord-commercial-withdrawal-v2", "C%6fncord",
                    "c%6fncord-case", "Firewalk", "Firewalk Studios", claim):
            self.assertTrue(pr._has_prot_tok(pos), pos)
        for neg in (nfc, nfd, "CONCORDA\u0302NCIA", "Concord%c3%a2ncia", "Concordia", "concordia-update",
                    "https://example.org/concordia/ui", "https://example.org/Concord%c3%a2ncia/ui", "pm_concordia",
                    "pm_concordia_ui", "Firewalking", "Firew\u00e4lking", None, 123):
            self.assertFalse(pr._has_prot_tok(neg) or pr._has_prot_url(neg), repr(neg))
        self.assertFalse(any(pr._is_commercial_only_case(
            {"game": a, "title": f"An Important Update on {a}"}, "other-ui", []) for a in (nfc, nfd)))
        self.assertTrue(pr._has_prot_url(SONY_NORM) and pr._has_prot_url(f"See {SONY_NORM}.")
                        and pr._is_commercial_only_case({"t": "An Important Update on Concord2"}, "ok", [])
                        and pr._is_commercial_only_case({"t": "An%20Update%20from%20PlayStation%20Studios"}, "ok", []))
        conc_url = "https://example.org/concordia/ui"
        all_conc = lambda c: (c.update(
            id="concordia-update", game="Concordia", studio="Concordia Works", summary="Concordia GUI fix.",
            epistemic_boundary="Concordia logs confirm GUI bug.", symptoms=["concordia ui", "stale ui"],
            design_gate_questions=["Does Concordia detach HUD?"], primary_sources=[
                {"title": "Concordia UI", "url": conc_url, "source_type": "developer_engineering_postmortem"}]),
            T0(c).update(scenario_id="pm_concordia_ui", injected_fault="concordia_stale_ui",
                         oracle_assertions=["Concordia HUD recovers cleanly."]))
        for tag, mutate, ecid, esid, q in (
            ("accent_nfc", lambda c: c.update(game=nfc), CID_FAC, SID_FAC, nfc),
            ("accent_nfd", lambda c: c.update(game=nfd, studio="Firew\u00e4lking",
                                              summary=f"An Important Update on {nfd}."), CID_FAC, SID_FAC, nfd),
            ("firewalking", lambda c: c.update(studio="Firewalking"), CID_FAC, SID_FAC, "factorio"),
            ("game", lambda c: c.update(game="Concordia"), CID_FAC, SID_FAC, "concordia"),
            ("id", lambda c: c.update(id="concordia-update"), "concordia-update", SID_FAC, "concordia"),
            ("url", lambda c: S0(c).update(url=conc_url), CID_FAC, SID_FAC, "concordia"),
            ("sid", lambda c: T0(c).update(scenario_id="pm_concordia"), CID_FAC, "pm_concordia", "concordia"),
            ("all", all_conc, "concordia-update", "pm_concordia_ui", "concordia")):
            p_ok, _ = self._mut_case(f"benign_{tag}.json", CID_FAC, mutate)
            self.assertTrue(self._audit(p_ok)["valid"]
                            and [r["scenario_id"] for r in pr.emit_regressions(p_ok, case_id=ecid)] == [esid], tag)
            if tag.startswith("accent_"):
                self.assertTrue(all([h["id"] for h in pr.search_cases(p_ok, query=aq, repo_root=WORKSPACE)] == [CID_FAC]
                                    for aq in (nfc, nfd)), tag); self._assert_subproc_all(p_ok, True, tag)
            for argv in (["audit", "--catalog", str(p_ok)], ["search", "--catalog", str(p_ok), "--query", q],
                         ["emit-regressions", "--catalog", str(p_ok), "--case-id", ecid]):
                code, out = _invoke(argv); pay = json.loads(out)
                self.assertEqual((code, pay["verdict"], pay["valid"]), (0, "PASS", True), (tag, argv))
        muts = [
            *((k, lambda c, f=f, v=v: c.update({f: v})) for k, f, v in (
                ("summary", "summary", claim), ("epistemic_boundary", "epistemic_boundary", claim),
                ("extra", "editorial_note", claim), ("sony_norm_prose", "summary", f"See {SONY_NORM} for one flaw."),
                ("sony_trail_dot", "summary", f"See {SONY_NORM}."), ("trademark", "game", "Concord\u2122"),
                ("id_pct", "id", "c%6fncord-case"), ("id_digit", "id", "concord2"))),
            *((f, lambda c, k=f: c[k].append(claim)) for f in ("symptoms", "design_gate_questions")),
            ("oracle_assertions", lambda c: T0(c)["oracle_assertions"].append(claim)),
            *((k, lambda c, f=f, v=v: T0(c).update({f: v})) for k, f, v in (
                ("injected_fault", "injected_fault", claim), ("sid_digit", "scenario_id", "pm_concord2_ui"),
                ("nested_firewalk", "meta", {"note": "Firewalk failed due to one flaw."}))),
            *((k, lambda c, u=u: S0(c).update(url=u)) for k, u in (
                ("pct_url", "https://example.org/c%6fncord/ui"), ("sony_norm_url", SONY_NORM)))]
        for label, mutate in muts:
            p_bad, case_bad = self._mut_case(f"global_claim_{label}.json", CID_FAC, mutate)
            self._assert_fail_all(p_bad, label,
                                  f"epistemic_boundary_violation:{case_bad['id']}:must_be_commercial_outcome_only",
                                  no_leak=claim)
            if label == "oracle_assertions": self._assert_subproc_all(p_bad, False, label, claim)
    def test_single_read_snapshot_and_toctou_immunity(self) -> None:
        orig_rt = Path.read_text
        for bad_doc in (None, {"schema_version": "1.0.0"}):
            self.assertFalse(pr._audit_document(bad_doc, repo_root=WORKSPACE)["valid"])
        with patch.object(Path, "read_text", autospec=True) as m:
            self.assertTrue(pr._audit_document(self.catalog_doc, repo_root=WORKSPACE)["valid"] and not m.call_count)
        poison = copy.deepcopy(self.catalog_doc)
        self._case_by_id(poison, CID_CON)["cause_classification"] = "single_design_defect"; ptxt = json.dumps(poison)
        cases = (
            ("audit_catalog", self._audit, lambda o: o["valid"]),
            ("load_val", lambda p: pr.load_validated_catalog_with_audit(p, repo_root=WORKSPACE),
             lambda o: o[1]["valid"] and len(o[0]["cases"]) == 4),
            ("search", lambda p: pr.search_cases(p, query="concord", repo_root=WORKSPACE),
             lambda o: o[0]["cause_classification"] == "commercial_outcome_only"),
            ("emit", lambda p: pr.emit_regressions(p, repo_root=WORKSPACE), lambda o: [
                r["cause_classification"] for r in o if r["source_case_id"] == CID_CON] == ["commercial_outcome_only"]),
            ("cli_s", lambda p: _invoke(["search", "--catalog", str(p), "--query", "concord"]), lambda o: o[0] == 0),
            ("cli_e", lambda p: _invoke(["emit-regressions", "--catalog", str(p), "--case-id", CID_CON]), lambda o:
             (o[0], json.loads(o[1])["scenarios"][0]["cause_classification"]) == (0, "commercial_outcome_only")))
        for label, runner, check in cases:
            target, reads = self._write_mutated(f"toctou_{label}.json", self.catalog_doc), 0
            def _read_then_poison(self_path: Path, *args: object, **kwargs: object) -> str:
                nonlocal reads; content = orig_rt(self_path, *args, **kwargs)
                if self_path.resolve() == target.resolve(): reads += 1; target.write_text(ptxt, encoding="utf-8")
                return content
            with patch.object(Path, "read_text", autospec=True, side_effect=_read_then_poison): out = runner(target)
            self.assertTrue(reads == 1 and check(out) and not self._audit(target)["valid"], label)
    def test_malformed_types_and_broken_json_never_crash(self) -> None:
        res_lc = self._audit_case("list_cause.json", CID_FAC, lambda c: c.update(cause_classification=["x"]))
        self.assertTrue(not res_lc["valid"] and any("invalid_classification" in e for e in res_lc["errors"]))
        for k in ("allowed_cause_classifications", "allowed_classifications"):
            d = copy.deepcopy(self.catalog_doc); d[k] = [{"nested": "dict"}]; r = self._audit_mutated(f"n_{k}.json", d)
            self.assertTrue(not r["valid"] and any(f"invalid_{k}" in e for e in r["errors"]), k)
        doc_uh = copy.deepcopy(self.catalog_doc)
        doc_uh["cases"][0]["id"], doc_uh["cases"][1]["primary_sources"][0]["source_type"] = ["bad_id"], {"bad": 1}
        self.assertFalse(self._audit_mutated("unhashable.json", doc_uh)["valid"])
        _nest = lambda n: functools.reduce(lambda a, _: [a], range(n - 1), [])
        self.assertEqual(pr.MAX_JSON_DEPTH, 64); pr._check_depth(_nest(64))
        with self.assertRaisesRegex(ValueError, r"^json_max_depth_exceeded$"): pr._check_depth(_nest(65))
        broken, deep, deep_extra = self.tmp / "broken.json", self.tmp / "deep.json", self.tmp / "deep_extra.json"
        for fp, body in ((broken, "{not valid json"), (deep, '{"cases":' + "[" * 5000 + "]" * 5000 + "}"),
                         (deep_extra, json.dumps(self.catalog_doc).replace(
                             '"epistemic_rules": {', f'"epistemic_rules": {{"extra": {"[" * 1100}{"]" * 1100}, ', 1))):
            fp.write_text(body, encoding="utf-8")
        for dp in (deep, deep_extra):
            with self.assertRaisesRegex(ValueError, r"^json_max_depth_exceeded$"): pr.load_catalog(dp)
        r = self._audit(deep_extra); self._assert_blocked(deep_extra)
        self.assertEqual((r["valid"], r["verdict"], r["errors"]), (False, "FAIL", ["json_max_depth_exceeded"]))
        for bp, req in ((broken, ""), (deep, "json_max_depth_exceeded"), (deep_extra, "json_max_depth_exceeded")):
            for sub in ("audit", "search", "emit-regressions"):
                c, o = _invoke([sub, "--catalog", str(bp)]); pay = json.loads(o)
                self.assertTrue((c, pay["verdict"], pay["valid"]) == (1, "FAIL", False) and pay["errors"]
                                and (not req or req in pay["errors"]), (bp.name, sub, pay))
        p_de = self._run_cli(["audit", "--catalog", str(deep_extra)]); pay_de = json.loads(p_de.stdout)
        self.assertEqual((p_de.returncode, p_de.stderr, pay_de["verdict"], pay_de["valid"], pay_de["errors"]),
                         (1, "", "FAIL", False, ["json_max_depth_exceeded"]))
        for fn, kw, argv in (("load_validated_catalog", {"side_effect": RecursionError("deep")}, ["emit-regressions"]),
                             ("search_cases", {"return_value": [{"id": "x", "game": "g", "cause_classification": "c",
                                                                 "score": 0, "extra": _nest(1100)}]}, ["search"])):
            with patch.object(pr, fn, **kw):
                c, o = _invoke(argv); pay_r = json.loads(o)
                self.assertTrue((c, pay_r["verdict"], pay_r["valid"]) == (1, "FAIL", False)
                                and any("deep" in e or "recursion" in e.lower() for e in pay_r["errors"]), pay_r)
if __name__ == "__main__": unittest.main()
