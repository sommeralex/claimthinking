import json
import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

import tempfile

from claimthinking.project_status import (
    ROADMAP_THEMES,
    build_guide_comparison,
    get_project_status_payload,
    parse_feature_rows,
    parse_feature_statuses,
    parse_guide_ideas,
    parse_pdf_coverage_markdown,
    parse_usp_matrix,
)
from claimthinking.server import make_handler


REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"
UI_DIR = REPO_ROOT / "src" / "claimthinking" / "viz" / "ui"


class TestProjectStatusAndUIConsistency(unittest.TestCase):
    def test_project_status_reads_features_ideas_and_git_history(self):
        ps = get_project_status_payload(DEMO_VAULT)
        self.assertEqual(ps["repository_url"], "https://github.com/sommeralex/claimthinking")
        linkedins = {a["linkedin"] for a in ps["authors"]}
        self.assertIn("https://www.linkedin.com/in/sommeralex/", linkedins)
        self.assertIn("https://www.linkedin.com/in/matthiasfrenzl/", linkedins)
        self.assertGreaterEqual(len(ps["features"]), 18)
        self.assertGreaterEqual(len(ps["categories"]), 4)
        self.assertTrue(all(f.get("category") for f in ps["features"]))
        cov = ps["pdf_coverage"]
        self.assertGreaterEqual(cov["counts"]["total"], 15)
        self.assertGreaterEqual(cov["counts"]["implemented"], 8)
        self.assertGreaterEqual(cov["counts"]["partial"], 2)
        self.assertGreaterEqual(cov["counts"]["missing"], 3)
        self.assertTrue(ps["updated_guide_pdf"]["available"])
        self.assertGreater(ps["updated_guide_pdf"]["size_kb"], 10)
        self.assertGreaterEqual(len(ps["ideas"]), 3)
        self.assertTrue(ps["git"]["available"])
        self.assertGreaterEqual(len(ps["git"]["commits"]), 2)
        self.assertEqual(ps["features"][0]["id"], "CT-001")
        self.assertEqual(ps["home_sync_status"]["threshold"], 20)
        self.assertIn("Claimthinking", ps["usp_comparison"]["columns"])
        for col in ("OpenAI Voyager", "Mistral Discovery / Vibe", "Cloverpop / 1000minds", "Sherpany / Brainloop"):
            self.assertIn(col, ps["usp_comparison"]["columns"])
        self.assertGreaterEqual(len(ps["peacethinking_comparison"]["rows"]), 8)
        self.assertIn("Claimthinking", ps["peacethinking_comparison"]["columns"])
        self.assertIn("Peacethinking", ps["peacethinking_comparison"]["columns"])
        self.assertGreaterEqual(len(ps["usp_comparison"]["rows"]), 6)
        self.assertTrue(all(r.get("feature_detail") for r in ps["usp_comparison"]["rows"]))
        self.assertFalse(any("None" in r.get("values", []) for r in ps["usp_comparison"]["rows"]))
        self.assertTrue(any("-" in r.get("values", []) for r in ps["usp_comparison"]["rows"]))
        self.assertTrue((REPO_ROOT / "CONTRIBUTING.md").exists())
        self.assertTrue((REPO_ROOT / ".github" / "pull_request_template.md").exists())
        self.assertTrue((REPO_ROOT / ".github" / "workflows" / "ci.yml").exists())

    def test_roadmap_every_feature_has_a_topic_and_every_open_one_a_priority(self):
        """CT-061: the Project page groups by topic and sorts by priority, both read from FEATURES.md."""
        rows = parse_feature_rows(REPO_ROOT / "docs" / "FEATURES.md")
        self.assertGreater(sum(1 for r in rows if r["backlog"]), 40)
        no_theme = [r["id"] for r in rows if r["theme"] not in ROADMAP_THEMES]
        self.assertEqual(no_theme, [], "Give these rows a Theme from ROADMAP_THEMES in docs/FEATURES.md")
        unrated = [r["id"] for r in rows if r["backlog"] and r["state"] != "done" and not r["built_as"] and not r["priority"]]
        self.assertEqual(unrated, [], "Give these open backlog rows a Priority (P1, P2 or P3)")
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "Feature IDs must be unique")
        ps = get_project_status_payload(DEMO_VAULT)
        rm = ps["roadmap"]
        self.assertEqual(rm["themes"][:3], ["Collect & Read", "Hypotheses", "Evidence Map"])
        # Backlog rows that only say "built as CT-0xx" are not counted twice.
        self.assertNotIn("CT-B27", {i["id"] for i in rm["items"]})
        self.assertTrue(any(i["priority"] == "P1" for i in rm["items"]))

    def test_roadmap_reads_rows_written_before_the_theme_column(self):
        """Rows added by older tools without Theme / Priority still parse (and then fail the check above)."""
        md = (
            "### 6. Open Tasks & Backlog\n\n"
            "| ID | Task | Theme | Priority | Status | Why / Notes |\n| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            "| **CT-B90** | New style | Evidence Map | P1 | `planned` | Notes. |\n"
            "| **CT-B91** | Old style | `in_progress` | Notes without theme. |\n"
            "| **CT-B92** | Was built | Hypotheses | - | `verified` | Built and verified as **CT-056**. |\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "FEATURES.md"
            path.write_text(md, encoding="utf-8")
            rows = {r["id"]: r for r in parse_feature_rows(path)}
        self.assertEqual((rows["CT-B90"]["theme"], rows["CT-B90"]["priority"], rows["CT-B90"]["state"]), ("Evidence Map", "P1", "backlog"))
        self.assertEqual((rows["CT-B91"]["theme"], rows["CT-B91"]["status"], rows["CT-B91"]["state"]), ("", "in_progress", "in_progress"))
        self.assertEqual(rows["CT-B92"]["built_as"], "CT-056")

    def test_guide_comparison_names_real_features(self):
        """CT-062: guide items name the features that carry them; the rest counts as added."""
        cov = parse_pdf_coverage_markdown(REPO_ROOT / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md")
        rows = parse_feature_rows(REPO_ROOT / "docs" / "FEATURES.md")
        known = {r["id"] for r in rows}
        named = {fid for it in cov["items"] for fid in it["features"]}
        self.assertEqual(sorted(named - known), [], "Guide table names features missing from FEATURES.md")
        by_ref = {it["ref"]: it for it in cov["items"]}
        # Honest status (2026-12-06): search by meaning is not switched on, Bayesian comparison is left out on purpose.
        self.assertEqual(by_ref["F1.1"]["status"], "partial")
        self.assertEqual(by_ref["F2.3"]["status"], "not_planned")
        self.assertEqual(sum(cov["counts"][s] for s in ("implemented", "partial", "missing", "not_planned")), cov["counts"]["total"])
        cmp = build_guide_comparison(rows, cov)
        self.assertEqual(cmp["new_counts"]["total"], sum(cmp["new_counts"][s] for s in ("done", "in_progress", "backlog")))
        self.assertGreater(cmp["not_counted_project_items"], 0)

    def test_ideas_from_matthias_are_requirements_with_real_features(self):
        """Part II-b: every later idea names existing features and says what we do not build."""
        rows = parse_feature_rows(REPO_ROOT / "docs" / "FEATURES.md")
        ideas = parse_guide_ideas(REPO_ROOT / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md", rows)
        self.assertEqual([i["ref"] for i in ideas], ["M1", "M2", "M3"])
        known = {r["id"] for r in rows}
        for idea in ideas:
            self.assertTrue(idea["features"], idea["ref"])
            self.assertTrue(all(f["id"] in known for f in idea["features"]), idea["ref"])
            self.assertTrue(idea["wish"] and idea["build"] and idea["not_build"], idea["ref"])
        # The shared AI never shares a personal subscription; the code keeps blocking that mode.
        from claimthinking.collab import check_access_mode_policy
        self.assertFalse(check_access_mode_policy("shared_personal_vm_seat")["allowed"])
        # Later ideas are not counted as items of the original guide.
        cov = parse_pdf_coverage_markdown(REPO_ROOT / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md")
        self.assertFalse(any(it["ref"].startswith("M") for it in cov["items"]))

    def test_comparison_table_follows_feature_tracker(self):
        """Home comparison rows are bound to feature IDs; a new feature cannot be forgotten."""
        features_md = REPO_ROOT / "docs" / "FEATURES.md"
        usp = parse_usp_matrix(features_md)
        statuses = parse_feature_statuses(features_md.read_text(encoding="utf-8"))
        self.assertEqual(usp["columns"][-1], "Claimthinking")
        # Rows are grouped; the groups keep the order of docs/FEATURES.md and every row has one.
        self.assertGreaterEqual(len(usp["groups"]), 4)
        self.assertEqual(usp["groups"][-1], "Basics")
        self.assertTrue(all(r["group"] in usp["groups"] for r in usp["rows"]))
        basics = [r for r in usp["rows"] if r["group"] == "Basics"]
        self.assertTrue(basics and all(r["basic"] and r["release"] == "available" and not r["feature_ids"] for r in basics))
        for row in usp["rows"]:
            if row["basic"]:
                continue  # plain facts (licence, platforms, offline use) rest on no feature
            self.assertTrue(row["feature_ids"], f"Row without feature IDs: {row['dimension']}")
            self.assertEqual(row["unknown_ids"], [], f"Row names unknown features: {row['dimension']}")
            self.assertEqual(len(row["values"]), len(usp["columns"]))
            pending = [i for i in row["feature_ids"] if statuses[i] not in {"verified", "released", "built_local"}]
            self.assertEqual(row["release"], "next_release" if pending else "available", row["dimension"])
        self.assertGreaterEqual(usp["next_release_count"], 1)
        linked = {i for r in usp["rows"] for i in r["feature_ids"]} | set(usp["exempt"])
        main_features = {f for f in statuses if re.match(r"^CT-\d+$", f)}
        missing = sorted(main_features - linked)
        self.assertEqual(
            missing,
            [],
            "Add these features to a row of '### 7. Comparison With Research Tools' in docs/FEATURES.md, "
            "or list them in <!-- usp-exempt: ... --> if they are not worth comparing.",
        )
        # in_progress must survive parsing (underscores used to be stripped)
        self.assertEqual(parse_feature_statuses("| **CT-B99** | x | `in_progress` | y |"), {"CT-B99": "in_progress"})

    def test_ui_dom_ids_match_app_js_selectors(self):
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        js = (UI_DIR / "app.js").read_text(encoding="utf-8")
        self.assertIn("https://github.com/sommeralex/claimthinking", html)
        self.assertIn("https://www.linkedin.com/in/sommeralex/", html)
        self.assertIn("https://www.linkedin.com/in/matthiasfrenzl/", html)
        self.assertIn('id="view-home"', html)
        self.assertIn('id="scrollyStepsContainer"', html)
        self.assertIn('href="#home"', html)
        self.assertIn('id="scrollTopBtn"', html)
        self.assertIn('id="toastRegion"', html)
        self.assertIn('id="copyViewLinkBtn"', html)
        self.assertIn('id="quickJumpBtn"', html)
        self.assertIn('id="homeComparisonTable"', html)
        self.assertIn('id="homeTechDetails"', html)
        self.assertIn("Every hypothesis,", html)
        # Third Home pillar (local-first AI, cloud only by choice), carried by chapter 03. No number tiles above
        # the story (owner, 2026-12-08): every figure stands in the chapter that explains it.
        self.assertIn("stay on this computer", js)
        self.assertIn("Another place gets it only if you allow it", js)
        self.assertNotIn("homeLiveMetrics", html + js)
        # The public website says where to download the app and how to start it (CT-B91).
        self.assertIn('id="homeRunLocal"', html)
        self.assertIn('pip install -e ".[pdf]"', html)
        self.assertIn('id="spaceContextBar"', html)
        self.assertIn('id="consequenceSvg"', html)
        self.assertIn('id="copilotWarmupBtn"', html)
        self.assertIn('id="copilotSessionSelect"', html)
        self.assertIn('id="copilotNewSessionBtn"', html)
        self.assertIn('id="copilotContextMeter"', html)
        self.assertIn('id="copilotDrawer"', html)
        self.assertIn('id="copilotToggleBtn"', html)
        self.assertIn('id="topbarMenu"', html)
        self.assertIn("Evidence Map", html)
        self.assertIn("Collect &amp; Read", html)
        self.assertIn('id="view-settings"', html)
        self.assertIn("1. Which Model When?", html)
        self.assertIn("renderHomeView", js)
        self.assertIn("openDocumentReaderModal", js)
        self.assertIn("hashchange", js)
        self.assertNotIn("alert(", js)
        html_ids = set(re.findall(r'id="([^"]+)"', html))
        js_ids = set(re.findall(r'\$\("([^"]+)"\)', js))
        self.assertEqual(sorted(js_ids - html_ids), [])

    def test_workspace_skills_exist_with_valid_frontmatter(self):
        skills_dir = REPO_ROOT / ".agents" / "skills"
        expected = {
            "claimthinking-ui-standards",
            "claimthinking-epistemic-review",
            "claimthinking-benchmark-frontier",
        }
        for name in expected:
            skill_md = skills_dir / name / "SKILL.md"
            self.assertTrue(skill_md.exists(), f"Missing skill file: {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"))
            self.assertIn(f"name: {name}", text)
            self.assertIn("description:", text)

    def test_http_project_endpoint(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(DEMO_VAULT))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/project", timeout=5) as r:
                self.assertEqual(r.status, 200)
                data = json.loads(r.read().decode("utf-8"))
                self.assertIn("features", data)
                self.assertIn("categories", data)
                self.assertIn("pdf_coverage", data)
                self.assertIn("git", data)
                self.assertGreaterEqual(len(data["git"]["commits"]), 2)
            with urlopen(f"http://127.0.0.1:{port}/logo.svg", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("image/svg+xml", r.headers.get("Content-Type", ""))
                self.assertIn("Claimthinking Black Hole", r.read().decode("utf-8"))
            with urlopen(f"http://127.0.0.1:{port}/api/docs/updated-guide.pdf", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.headers.get_content_type(), "application/pdf")
                pdf_bytes = r.read()
                self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        finally:
            server.shutdown()
            server.server_close()


    def test_vercel_config_disables_auto_deploy_on_push(self):
        vcfg = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
        self.assertFalse(vcfg["git"]["deploymentEnabled"])


if __name__ == "__main__":
    unittest.main()
