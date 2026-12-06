import json
import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

from claimthinking.project_status import get_project_status_payload, parse_feature_statuses, parse_usp_matrix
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
        self.assertGreaterEqual(len(ps["usp_comparison"]["rows"]), 6)
        self.assertTrue(all(r.get("feature_detail") for r in ps["usp_comparison"]["rows"]))
        self.assertFalse(any("None" in r.get("values", []) for r in ps["usp_comparison"]["rows"]))
        self.assertTrue(any("-" in r.get("values", []) for r in ps["usp_comparison"]["rows"]))
        self.assertTrue((REPO_ROOT / "CONTRIBUTING.md").exists())
        self.assertTrue((REPO_ROOT / ".github" / "pull_request_template.md").exists())
        self.assertTrue((REPO_ROOT / ".github" / "workflows" / "ci.yml").exists())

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
        # Third Home pillar (local-first AI, cloud only by choice), carried by a number tile and chapter 03.
        self.assertIn("never leave this computer", js)
        self.assertIn("Cloud AI joins only when you choose", js)
        self.assertIn('id="spaceContextBar"', html)
        self.assertIn('id="consequenceSvg"', html)
        self.assertIn('id="copilotWarmupBtn"', html)
        self.assertIn('id="copilotSessionSelect"', html)
        self.assertIn('id="copilotNewSessionBtn"', html)
        self.assertIn('id="copilotContextMeter"', html)
        self.assertIn('id="copilotDrawer"', html)
        self.assertIn('id="copilotToggleBtn"', html)
        self.assertIn('id="topbarMenu"', html)
        self.assertIn("Explore Graph", html)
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
