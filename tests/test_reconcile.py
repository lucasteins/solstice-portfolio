import csv
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconcile import reconcile


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "amount", "tax"])
        w.writeheader()
        w.writerows(rows)


class ReconcileTests(unittest.TestCase):
    def test_conflicting_and_incomplete_rows_are_never_silently_matched(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_csv(d / "l.csv", [
                {"id": "A1", "amount": "10.00", "tax": "1.00"},
                {"id": "D1", "amount": "5.00", "tax": "0.50"},
                {"id": "D1", "amount": "5.00", "tax": "0.50"},
                {"id": "ONLY_L", "amount": "7.50", "tax": "0.75"},
                {"id": "SIGN1", "amount": "-12.00", "tax": "-1.20"},
                {"id": "", "amount": "3.00", "tax": "0.30"},
            ])
            write_csv(d / "r.csv", [
                {"id": "A1", "amount": "10.00", "tax": "1.00"},
                {"id": "D1", "amount": "5.00", "tax": "0.50"},
                {"id": "SIGN1", "amount": "12.00", "tax": "1.20"},
                {"id": "ONLY_R", "amount": "4.00", "tax": "0.40"},
            ])
            s = reconcile(d / "l.csv", d / "r.csv", "id", ["amount", "tax"], d / "out")
            with open(d / "out" / "reconciled.csv") as f:
                clean = list(csv.DictReader(f))
            with open(d / "out" / "exceptions.csv") as f:
                exc = list(csv.DictReader(f))
            self.assertEqual([r["id"] for r in clean], ["A1"])
            issues = {e["issue"] for e in exc}
            self.assertIn("duplicate_key", issues)
            self.assertIn("blank_key", issues)
            self.assertIn("missing_in_right", issues)
            self.assertIn("missing_in_left", issues)
            self.assertTrue(any(e["key"] == "SIGN1" and e["issue"].startswith("amount_diff") for e in exc))
            self.assertEqual(s["clean_matched_keys"], 1)


if __name__ == "__main__":
    unittest.main()
