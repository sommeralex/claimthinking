"""Method map (CT-B85): every trigger must fire on its case and must not fire without it.

Each test builds a small vault in memory with exactly the facts a trigger reads, so a failing
test names the rule that broke. The last tests check the catalogue itself and the demo counts.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from claimthinking.graph import ResearchVault
from claimthinking.methods import (
    TRIGGERS,
    build_method_map,
    evaluate_methods,
    firing_counts,
    load_catalog,
    load_tasks,
    task_groups,
)
from claimthinking.models import (
    ApprovalStatus,
    Claim,
    Hypothesis,
    HypothesisStatus,
    PaperDocument,
    QuoteVerificationResult,
    ToulminStructure,
    VerificationStatus,
)

DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


def hyp(hid, group="Q1", **kw):
    """A hypothesis that, by default, triggers none of the single-hypothesis checks."""
    base = dict(
        id=hid,
        title=hid,
        statement=f"{hid} explains the data.",
        status=HypothesisStatus.OPEN,
        falsification_criterion="A centroid shift above 3 sigma would refute it.",
        counter_evidence_checked=True,
        toulmin=ToulminStructure(warrant="Because the depth is achromatic.", rebuttal="A blend could mimic it."),
        competing_group=group,
    )
    base.update(kw)
    return Hypothesis(**base)


def claim(cid, supports=(), contradicts=(), verified=True, **kw):
    base = dict(
        id=cid,
        title=cid,
        source="paper1",
        page=1,
        quote="The depth is the same in both filters.",
        statement="Same depth.",
        status=ApprovalStatus.APPROVED,
        supports=list(supports),
        contradicts=list(contradicts),
        verification=QuoteVerificationResult(
            status=VerificationStatus.VERIFIED if verified else VerificationStatus.MISMATCH,
            citation_key="paper1",
            page=1,
            quote="The depth is the same in both filters.",
            similarity=1.0 if verified else 0.4,
        ),
    )
    base.update(kw)
    return Claim(**base)


def vault(hyps=(), claims=()):
    v = ResearchVault(root=Path("."))
    v.papers = {"paper1": PaperDocument(id="paper1", title="Paper", authors=["A"], year=2024)}
    v.hypotheses = {h.id: h for h in hyps}
    v.claims = {c.id: c for c in claims}
    return v


def fired(v, method_id):
    result = evaluate_methods(v)
    return next(m for m in result["methods"] if m["id"] == method_id)


class TestTriggersBothDirections(unittest.TestCase):
    def assertFires(self, v, method_id, *targets):
        m = fired(v, method_id)
        self.assertTrue(m["fired"], f"{method_id} must fire")
        for t in targets:
            self.assertTrue(any(t in f["targets"] for f in m["firings"]), f"{method_id} must name {t}")
        for f in m["firings"]:
            self.assertTrue(f["why"].strip() and f["found"].strip(), "every firing says why and what it found")
        return m

    def assertSilent(self, v, method_id):
        m = fired(v, method_id)
        self.assertFalse(m["fired"], f"{method_id} must not fire: {m['firings']}")

    # Falsification condition (check and guided template share the rule)
    def test_falsification(self):
        for mid in ("falsification-check", "falsification-condition"):
            self.assertFires(vault([hyp("H1", falsification_criterion="")]), mid, "H1")
            self.assertSilent(vault([hyp("H1")]), mid)

    def test_untested(self):
        for mid in ("untested-check", "counter-evidence-search"):
            m = self.assertFires(vault([hyp("H1", counter_evidence_checked=False)]), mid, "H1")
            self.assertIn("H1", m["firings"][0]["why"])
            self.assertSilent(vault([hyp("H1")]), mid)

    def test_toulmin(self):
        for mid in ("toulmin-check", "toulmin-fields"):
            m = self.assertFires(vault([hyp("H1", toulmin=ToulminStructure(warrant="w"))]), mid, "H1")
            self.assertIn("rebuttal", m["firings"][0]["why"])
            self.assertSilent(vault([hyp("H1")]), mid)

    def test_quote_check(self):
        self.assertFires(vault([hyp("H1")], [claim("C1", supports=["H1"], verified=False)]), "quote-check", "C1")
        self.assertFires(vault([hyp("H1")], [claim("C1", source="unknown")]), "quote-check", "C1")
        self.assertSilent(vault([hyp("H1")], [claim("C1", supports=["H1"])]), "quote-check")

    def test_evidence_status(self):
        supported_without_quote = hyp("H1", status=HypothesisStatus.SUPPORTED)
        self.assertFires(vault([supported_without_quote]), "evidence-status-check", "H1")
        rejected = claim("C1", status=ApprovalStatus.REJECTED)
        m = self.assertFires(vault([hyp("H1", supporting_claims=["C1"])], [rejected]), "evidence-status-check", "H1", "C1")
        self.assertEqual(len(m["firings"]), 1)
        self.assertSilent(
            vault([hyp("H1", status=HypothesisStatus.SUPPORTED, supporting_claims=["C1"])], [claim("C1", supports=["H1"])]),
            "evidence-status-check",
        )

    # Second slice (owner, 2026-12-07): more ways to test a hypothesis.
    def test_multiple_working_hypotheses(self):
        self.assertFires(vault([hyp("H1")]), "multiple-working-hypotheses", "H1")
        self.assertFires(vault([hyp("H1", group="")]), "multiple-working-hypotheses", "H1")
        self.assertSilent(vault([hyp("H1"), hyp("H2")]), "multiple-working-hypotheses")
        self.assertSilent(vault([hyp("H1", status=HypothesisStatus.REFUTED)]), "multiple-working-hypotheses")

    def test_triangulation(self):
        one_doc = [claim("C1", supports=["H1"]), claim("C2", supports=["H1"])]
        m = self.assertFires(vault([hyp("H1")], one_doc), "triangulation", "H1", "C1", "C2")
        self.assertIn("paper1", m["firings"][0]["why"])
        two_docs = [claim("C1", supports=["H1"]), claim("C2", supports=["H1"], source="paper2")]
        self.assertSilent(vault([hyp("H1")], two_docs), "triangulation")
        self.assertSilent(vault([hyp("H1")]), "triangulation")
        waiting = claim("C1", supports=["H1"], status=ApprovalStatus.CANDIDATE)
        self.assertSilent(vault([hyp("H1")], [waiting]), "triangulation")

    def test_steelman(self):
        self.assertFires(vault([hyp("H1")], [claim("C1", supports=["H1"])]), "steelman", "H1", "C1")
        against = [claim("C1", supports=["H1"]), claim("C2", contradicts=["H1"])]
        self.assertSilent(vault([hyp("H1")], against), "steelman")
        judged_neutral = hyp("H1", neutral_claims=["C2"])
        self.assertSilent(vault([judged_neutral], [claim("C1", supports=["H1"]), claim("C2")]), "steelman")
        self.assertSilent(vault([hyp("H1")]), "steelman")

    def test_causal_diagram(self):
        m = self.assertFires(vault([hyp("H1", statement="The dips are caused by a planet.")]), "causal-diagram", "H1")
        self.assertIn("caused by", m["firings"][0]["why"])
        self.assertFires(vault([hyp("H1", statement="Spots arise from magnetic activity.")]), "causal-diagram", "H1")
        self.assertSilent(vault([hyp("H1", statement="A planet orbits the star.")]), "causal-diagram")
        self.assertSilent(vault([hyp("H1", statement="The cause of the dips is unclear.")]), "causal-diagram")

    def test_reported_test_statistic(self):
        for quote in ("We found t(28) = 2.10, p = .045.", "F(2, 57) = 4.3; p < .05", "r = .45, p < .001", "χ2(1, N = 90) = 5.2, p = .02"):
            self.assertFires(vault([], [claim("C1", quote=quote)]), "p-value-recheck", "C1")
        for quote in ("The depth was 3.2 ppm, p = 0.3 in the table.", "Fit = 2.1, p = .3", "No statistics here."):
            self.assertSilent(vault([], [claim("C1", quote=quote)]), "p-value-recheck")
        rejected = claim("C1", quote="t(28) = 2.10, p = .045", status=ApprovalStatus.REJECTED)
        self.assertSilent(vault([], [rejected]), "p-value-recheck")

    def test_grim(self):
        for quote in ("Ratings averaged M = 3.45 (N = 28).", "a mean of 2.5 across n = 40 participants"):
            self.assertFires(vault([], [claim("C1", quote=quote)]), "grim-test", "C1")
        for quote in ("M = 3.45 on average.", "N = 28 participants took part.", "Mass = 3.45, N = 2", "M = 3, N = 4"):
            self.assertSilent(vault([], [claim("C1", quote=quote)]), "grim-test")

    def test_number_methods_show_results_at_the_quote(self):
        quote = "t(28) = 2.10, p = .045; F(2, 2) = 3.0, p < .001"
        p_check = self.assertFires(vault([], [claim("C1", quote=quote)]), "p-value-recheck", "C1")
        self.assertIn("can match", p_check["firings"][0]["found"])
        self.assertIn("outside the range", p_check["firings"][1]["found"])
        for quote, expected in (
            ("We found M = 3.45, N = 28.", "cannot come from"),
            ("We found M = 3.46, N = 28.", "could come from"),
            ("We found M = 3.41, N = 1,050.", "could come from"),
            ("We found M = 3.46, group sizes N = 28 and N = 36.", "which sample size"),
        ):
            with self.subTest(quote=quote):
                grim = self.assertFires(vault([], [claim("C1", quote=quote)]), "grim-test", "C1")
                self.assertIn(expected, grim["firings"][0]["found"])

    def test_unit_check_needs_two_numbers_for_one_quantity(self):
        a = claim("C1", quantity="transit_depth", value=1120.0, uncertainty=30.0, unit="ppm")
        b = claim("C2", quantity="transit_depth", value=910.0, uncertainty=25.0, unit="ppm")
        m = self.assertFires(vault([], [a, b]), "unit-check", "C1", "C2")
        self.assertIn("contradict", m["firings"][0]["found"])
        same = claim("C2", quantity="transit_depth", value=0.112, uncertainty=0.003, unit="%")
        m = self.assertFires(vault([], [a, same]), "unit-check")
        self.assertIn("agree", m["firings"][0]["found"])
        odd = claim("C2", quantity="transit_depth", value=1.1, unit="furlongs")
        m = self.assertFires(vault([], [a, odd]), "unit-check", "C2")
        self.assertIn("does not know the unit of C2", m["firings"][0]["found"])
        candidate = claim("C2", quantity="transit_depth", value=910.0, unit="ppm", status=ApprovalStatus.CANDIDATE)
        self.assertSilent(vault([], [a, candidate]), "unit-check")
        other = claim("C2", quantity="period", value=4.18, unit="d")
        self.assertSilent(vault([], [a, other]), "unit-check")
        self.assertSilent(vault([], [a]), "unit-check")

    def test_ach_ranking_needs_two_answers_to_one_question(self):
        m = self.assertFires(vault([hyp("H3"), hyp("H5")]), "ach-ranking", "H3", "H5")
        self.assertIn("H3 and H5 both answer the same question", m["firings"][0]["why"])
        self.assertSilent(vault([hyp("H3", group="Q1"), hyp("H5", group="Q2")]), "ach-ranking")
        self.assertSilent(vault([hyp("H3", group=""), hyp("H5", group="")]), "ach-ranking")
        self.assertSilent(vault([hyp("H3")]), "ach-ranking")

    def test_ach_ranking_names_the_least_contradicted(self):
        v = vault([hyp("H1"), hyp("H2")], [claim("C1", supports=["H2"], contradicts=["H1"])])
        found = fired(v, "ach-ranking")["firings"][0]["found"]
        self.assertIn("Fewest contradictions: H2", found)

    def test_consequence_graph(self):
        self.assertFires(vault([hyp("H1", depends_on=["H2"]), hyp("H2")]), "consequence-graph", "H1", "H2")
        self.assertFires(vault([hyp("H1", conflicts_with=["H2"]), hyp("H2")]), "consequence-graph", "H1")
        self.assertSilent(vault([hyp("H1"), hyp("H2")]), "consequence-graph")

    def test_ach_matrix_unrated_evidence(self):
        v = vault([hyp("H1"), hyp("H2")], [claim("C1", supports=["H1"])])
        m = self.assertFires(v, "ach-matrix", "C1", "H2")
        self.assertIn("not been judged against H2", m["firings"][0]["why"])
        # Judged against both (for one, "says nothing" about the other): silent.
        v = vault([hyp("H1"), hyp("H2", neutral_claims=["C1"])], [claim("C1", supports=["H1"])])
        self.assertSilent(v, "ach-matrix")
        # No competitor, or a rejected quote: silent.
        self.assertSilent(vault([hyp("H1")], [claim("C1", supports=["H1"])]), "ach-matrix")
        rejected = claim("C1", supports=["H1"], status=ApprovalStatus.REJECTED)
        self.assertSilent(vault([hyp("H1"), hyp("H2")], [rejected]), "ach-matrix")

    def test_combine_needs_shared_support_of_two_standing_hypotheses(self):
        shared = claim("C1", supports=["H1", "H2"])
        self.assertFires(vault([hyp("H1"), hyp("H2")], [shared]), "combine-hypotheses", "H1", "H2", "C1")
        refuted = hyp("H2", status=HypothesisStatus.REFUTED)
        self.assertSilent(vault([hyp("H1"), refuted], [shared]), "combine-hypotheses")
        apart = [claim("C1", supports=["H1"]), claim("C2", supports=["H2"])]
        self.assertSilent(vault([hyp("H1"), hyp("H2")], apart), "combine-hypotheses")

    def test_pre_mortem(self):
        self.assertFires(vault([hyp("H1", status=HypothesisStatus.SUPPORTED)]), "pre-mortem", "H1")
        self.assertSilent(vault([hyp("H1", status=HypothesisStatus.CONTESTED)]), "pre-mortem")

    def test_process_tracing_only_without_numbers(self):
        self.assertFires(vault([hyp("H1")], [claim("C1", supports=["H1"])]), "process-tracing", "H1", "C1")
        numeric = claim("C2", supports=["H1"], quantity="depth", value=1.0, unit="ppm")
        self.assertSilent(vault([hyp("H1")], [claim("C1", supports=["H1"]), numeric]), "process-tracing")
        self.assertSilent(vault([hyp("H1")]), "process-tracing")  # no evidence at all: nothing to trace yet

    def test_bayes_needs_diagnostic_checked_evidence(self):
        v = vault([hyp("H1"), hyp("H2")], [claim("C1", supports=["H1"], contradicts=["H2"])])
        self.assertFires(v, "bayes-worksheet", "C1", "H1", "H2")
        unchecked = claim("C1", supports=["H1"], contradicts=["H2"], verified=False)
        self.assertSilent(vault([hyp("H1"), hyp("H2")], [unchecked]), "bayes-worksheet")
        same_side = claim("C1", supports=["H1", "H2"])
        self.assertSilent(vault([hyp("H1"), hyp("H2")], [same_side]), "bayes-worksheet")


class TestNoScoreNoListOrder(unittest.TestCase):
    """The lesson of Peacethinking's finding A9: different cases must bring up different methods."""

    def test_different_projects_bring_up_different_methods(self):
        a = vault([hyp("H1", falsification_criterion="")])
        b = vault([hyp("H1"), hyp("H2")], [claim("C1", supports=["H1"], contradicts=["H2"])])
        fired_a = set(evaluate_methods(a)["summary"]["fired_ids"])
        fired_b = set(evaluate_methods(b)["summary"]["fired_ids"])
        self.assertIn("falsification-check", fired_a)
        self.assertNotIn("falsification-check", fired_b)
        self.assertIn("ach-ranking", fired_b)
        self.assertNotIn("ach-ranking", fired_a)
        self.assertNotEqual(fired_a, fired_b)

    def test_catalogue_order_does_not_change_what_fires(self):
        v = vault([hyp("H1", status=HypothesisStatus.SUPPORTED), hyp("H2")], [claim("C1", supports=["H1", "H2"])])
        catalog = load_catalog()
        forward = {m["id"] for m in evaluate_methods(v, catalog)["methods"] if m["fired"]}
        backward = {m["id"] for m in evaluate_methods(v, list(reversed(catalog)))["methods"] if m["fired"]}
        self.assertEqual(forward, backward)

    def test_empty_project_fires_nothing(self):
        self.assertEqual(evaluate_methods(vault())["summary"]["fired"], 0)


class TestCatalogue(unittest.TestCase):
    def test_catalogue_is_valid_and_complete(self):
        catalog = load_catalog()
        kinds = {m["kind"] for m in catalog}
        self.assertEqual(kinds, {"runs_by_itself", "guided"})  # no overview entries: each needs a trigger first
        self.assertEqual(sum(m["kind"] == "runs_by_itself" for m in catalog), 10)
        self.assertEqual(sum(m["kind"] == "guided" for m in catalog), 12)
        planned = {"process-tracing", "bayes-worksheet", "pre-mortem", "toulmin-fields", "causal-diagram"}
        self.assertEqual({m["id"] for m in catalog if m["status"] == "planned"}, planned)
        for m in catalog:
            if m["status"] == "planned":
                self.assertTrue(m.get("planned_note", "").strip(), f"{m['id']}: a planned method says what to do until it exists")
        for m in catalog:
            self.assertIn(m["trigger"], TRIGGERS)
            for text in (m["name"], m["purpose"], m["when_to_use"], m["fires_when"], m["source"]):
                self.assertTrue(text.strip())

    def test_every_trigger_is_used(self):
        used = {m["trigger"] for m in load_catalog()}
        self.assertEqual(used, set(TRIGGERS))

    def test_broken_definitions_are_refused(self):
        good = json.loads((Path(load_catalog.__globals__["CATALOG_DIR"]) / "ach-ranking.json").read_text())
        good["feeds_into"] = []
        # Only the task of this one method: otherwise every case would fail on the empty tasks.
        own_task = [t for t in load_tasks() if t["id"] == good["task"]]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ach-ranking.json").write_text(json.dumps(good))
            self.assertEqual([m["id"] for m in load_catalog(Path(tmp), tasks=own_task)], ["ach-ranking"])
        broken = [
            {**good, "trigger": "no_such_rule"},
            {**good, "kind": "magic"},
            {**good, "task": "no_such_task"},
            {**good, "feeds_into": ["no-such-method"]},
            {**good, "feeds_into": ["ach-ranking"]},  # a cycle onto itself
            {k: v for k, v in good.items() if k != "fires_when"},
            {k: v for k, v in good.items() if k != "task"},
        ]
        for data in broken:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "ach-ranking.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    load_catalog(Path(tmp), tasks=own_task)


class TestTasks(unittest.TestCase):
    """The research tasks group the methods into the hubs of the catalogue map (owner decision A)."""

    def test_six_tasks_in_reading_order(self):
        self.assertEqual([t["id"] for t in load_tasks()], ["state", "derive", "compare", "test", "numbers", "challenge"])

    def test_assignment_and_every_task_has_a_built_method(self):
        catalog = load_catalog()
        groups = {g["id"]: g["methods"] for g in task_groups(catalog)}
        self.assertEqual(groups["challenge"], ["pre-mortem", "steelman"])
        self.assertEqual(groups["compare"], ["ach-matrix", "ach-ranking", "bayes-worksheet"])
        self.assertIn("consequence-graph", groups["derive"])
        self.assertEqual(sorted(mid for ids in groups.values() for mid in ids), sorted(m["id"] for m in catalog))
        built = {m["id"] for m in catalog if m["status"] == "built"}
        for tid, ids in groups.items():
            self.assertEqual(ids, sorted(ids), f"{tid}: methods sorted by id, so the hub layout is stable")
            self.assertTrue(built & set(ids), f"{tid}: a hub with only planned methods would be an empty circle")

    def test_a_task_without_methods_is_refused(self):
        extra = load_tasks() + [{"id": "empty", "name": "Empty task", "short": "Empty", "purpose": "Nothing."}]
        with self.assertRaises(ValueError):
            load_catalog(tasks=extra)

    def test_broken_task_lists_are_refused(self):
        tasks = load_tasks()
        for broken in (tasks + [tasks[0]], [{**tasks[0], "purpose": ""}] + tasks[1:]):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "tasks.json"
                path.write_text(json.dumps(broken))
                with self.assertRaises(ValueError):
                    load_tasks(path)


class TestDemoCounts(unittest.TestCase):
    def test_demo_vault_counts_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            from demo_vault import demo_ignore

            vdir = Path(tmp) / "exoplanet_vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)
            counts = firing_counts([vdir])
        self.assertEqual(counts["vaults"], ["exoplanet_vault"])
        self.assertGreater(counts["counts"]["ach-ranking"]["firings"], 0)
        self.assertGreater(counts["counts"]["quote-check"]["firings"], 0)  # C-007 is tampered on purpose
        self.assertGreater(counts["counts"]["consequence-graph"]["firings"], 0)  # H-004 conflicts with H-001
        # Methods that never fire in the demo are reported, not hidden.
        for mid in counts["never_fired"]:
            self.assertEqual(counts["counts"][mid]["firings"], 0)

    def test_payload_shape(self):
        from claimthinking.graph import load_vault

        result = build_method_map(load_vault(DEMO_VAULT))
        self.assertEqual(len(result["methods"]), 22)
        ids = {m["id"] for m in result["methods"]}
        self.assertEqual(len(result["tasks"]), 6)
        self.assertEqual({mid for t in result["tasks"] for mid in t["methods"]}, ids)
        for e in result["edges"]:
            self.assertIn(e["source"], ids)
            self.assertIn(e["target"], ids)
        self.assertIsNotNone(result["demo"])


class TestMethodsEndpoint(unittest.TestCase):
    def test_api_methods_and_workspace_payload(self):
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.error import HTTPError
        from urllib.request import urlopen

        from claimthinking.server import make_handler
        from demo_vault import demo_ignore

        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "exoplanet_vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vdir))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/methods", timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["summary"]["total"], 22)
                self.assertIn("ach-ranking", data["summary"]["fired_ids"])
                with urlopen(f"http://127.0.0.1:{port}/api/workspace", timeout=10) as resp:
                    ws = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(ws["methods"]["summary"], data["summary"])
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(f"http://127.0.0.1:{port}/api/methods?space=no-such-project", timeout=10)
                self.assertEqual(ctx.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
