import shutil
import tempfile
import unittest
from pathlib import Path

from claimthinking.graph import load_vault
from claimthinking.linter import export_shacl_shapes_ttl, lint_vault
from claimthinking.units import analyze_quantity_consistency, to_canonical_interval
from demo_vault import demo_ignore


DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


class TestLinterUnitsConstraints(unittest.TestCase):
    def test_units_conversion_and_interval_contradiction(self):
        i1, err1 = to_canonical_interval("A", "p1", "orbital_period", 4.182, 0.003, "d")
        i2, err2 = to_canonical_interval("B", "p2", "orbital_period", 100.368, 0.05, "hr")
        self.assertIsNone(err1)
        self.assertIsNone(err2)
        res_ok = analyze_quantity_consistency([i1, i2])
        self.assertTrue(res_ok["compatible"])

        # Incompatible dimensions (days vs ppm)
        i3, _ = to_canonical_interval("C", "p3", "orbital_period", 500.0, 10.0, "ppm")
        res_dim = analyze_quantity_consistency([i1, i3])
        self.assertFalse(res_dim["compatible"])
        self.assertEqual(res_dim["conflicts"][0]["type"], "dimension_mismatch")

    def test_demo_vault_linter_catches_tamper_untested_and_interval_clash(self):
        vault = load_vault(DEMO_VAULT)
        report = lint_vault(vault)
        codes = {i["code"] for i in report["issues"]}

        self.assertIn("PROV-QUOTE-MISMATCH", codes)       # C-007 tampered quote
        self.assertIn("ECHO-UNTESTED-HYPOTHESIS", codes)  # H-004 untested
        self.assertIn("Z3-INTERVAL-CONTRADICTION", codes) # C-003 (1120±45) vs C-005 (910±25)
        self.assertIn("TLP:RED", vault.hypotheses["H-004"].tlp.value)
        self.assertIn("sh:NodeShape", export_shacl_shapes_ttl())

    def test_tlp_privacy_leak_detected_and_clean_vault_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)  # skip local caches, sessions and uploads
            # Remove demo faulty claims & mark H-004 counter-checked to verify a clean vault
            (vdir / "claims" / "C-007.md").unlink()
            (vdir / "claims" / "C-005.md").unlink()
            h4 = vdir / "hypotheses" / "H-004.md"
            h4.write_text(
                h4.read_text(encoding="utf-8")
                .replace("counter_evidence_checked: false", "counter_evidence_checked: true")
                .replace('backing: ""', 'backing: "Astrometric prior"')
                .replace('rebuttal: ""', 'rebuttal: "Background alignment possible"'),
                encoding="utf-8",
            )
            clean_vault = load_vault(vdir)
            clean_report = lint_vault(clean_vault)
            self.assertTrue(clean_report["healthy"])

            # Now introduce a TLP downgrade leak: TLP:CLEAR hypothesis linked from TLP:RED claim
            c8 = vdir / "claims" / "C-008.md"
            c8.write_text(
                c8.read_text(encoding="utf-8").replace("H-004", "H-001"),
                encoding="utf-8",
            )
            leaky_vault = load_vault(vdir)
            leaky_report = lint_vault(leaky_vault)
            self.assertFalse(leaky_report["healthy"])
            self.assertIn("TLP-HYPOTHESIS-LEAK", {i["code"] for i in leaky_report["issues"]})


if __name__ == "__main__":
    unittest.main()
