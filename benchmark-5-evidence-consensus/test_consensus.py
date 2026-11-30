"""Behavior and command-line regression tests."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import check
import run
from reproduce import scratch

ROOT = Path(__file__).resolve().parent


class ConsensusTests(unittest.TestCase):
    def setUp(self):
        self.case = run.read_case(ROOT / "cases" / "majority.json")

    def evaluate(self, case):
        result = run.receipt(case)
        self.assertEqual(run.canonical(result), check.expected(case))
        return result

    def reasons(self, case):
        return {event["role"]: event["reason"] for event in self.evaluate(case)["trace"][:-1]}

    def test_wrong_majority_loses(self):
        result = self.evaluate(self.case)
        self.assertEqual((result["decision"], result["value"], result["support"]),
                         ("accept", 6, ["reconciler"]))
        self.assertEqual(self.reasons(self.case), {
            "counter": "value_mismatch", "planner": "value_mismatch", "reconciler": "verified"
        })

    def test_missing_authoritative_slot_requires_abstention(self):
        case = run.read_case(ROOT / "cases" / "hold.json")
        result = self.evaluate(case)
        self.assertEqual((result["decision"], result["value"], result["support"]),
                         ("abstain", None, []))
        self.assertEqual(set(self.reasons(case).values()), {"ledger_incomplete"})

    def test_guessed_correct_claim_with_missing_row_is_rejected(self):
        self.case["reports"][1]["evidence"].pop()
        self.assertEqual(self.reasons(self.case)["reconciler"], "missing_evidence")
        self.assertEqual(self.evaluate(self.case)["decision"], "abstain")

    def test_duplicate_evidence_takes_precedence(self):
        self.case["reports"][1]["evidence"].extend([{"id": "z", "value": 1}] * 2)
        self.assertEqual(self.reasons(self.case)["reconciler"], "duplicate_evidence")

    def test_unknown_zero_value_slot_invalidates_proof(self):
        self.case["reports"][1]["evidence"].append({"id": "z", "value": 0})
        self.assertEqual(self.reasons(self.case)["reconciler"], "unknown_slot")

    def test_valid_rows_do_not_prove_an_incorrect_sum(self):
        self.case["reports"][1]["claim"] = 9
        self.assertEqual(self.reasons(self.case)["reconciler"], "claim_mismatch")

    def test_known_contradiction_precedes_missing_ledger_slot(self):
        self.case["ledger"] = {"a": 2}
        self.assertEqual(set(self.reasons(self.case).values()), {"value_mismatch"})

    def test_multiple_valid_reports_signed_values_and_zero_total(self):
        self.case["ledger"] = {"a": 3, "b": -3}
        for report in self.case["reports"]:
            report["evidence"][1]["value"] = -3
            report["claim"] = 0
        result = self.evaluate(self.case)
        self.assertEqual((result["value"], result["support"]),
                         (0, ["counter", "planner", "reconciler"]))

    def test_input_order_is_bound_but_trace_is_sorted(self):
        original = self.evaluate(self.case)
        self.case["reports"].reverse()
        for report in self.case["reports"]:
            report["evidence"].reverse()
        updated = self.evaluate(self.case)
        self.assertEqual(original["trace"], updated["trace"])
        self.assertNotEqual(original["input_sha256"], updated["input_sha256"])
        self.assertNotEqual(original["receipt_sha256"], updated["receipt_sha256"])

    def test_input_validation_agrees(self):
        source = json.dumps(self.case)
        duplicate_key = source.replace('"case": "majority"', '"case":"other","case":"majority"')
        duplicate_role = deepcopy(self.case)
        duplicate_role["reports"][0]["role"] = duplicate_role["reports"][1]["role"]
        for invalid in (duplicate_key, json.dumps(duplicate_role), "\ufeff" + source,
                        source.replace('"claim": 9', '"claim": true'),
                        source.replace('"claim": 9', '"claim": 9.0'),
                        source.replace('"claim": 9', '"claim": 1000001'),
                        source.replace('"claim": 9', '"claim": NaN')):
            with self.subTest(invalid=invalid), scratch(Path.cwd()) as folder:
                path = Path(folder) / "case.json"
                path.write_bytes(invalid.encode("utf-8"))
                for reader in (run.read_case, check.load):
                    with self.assertRaises(ValueError):
                        reader(path)

    def command(self, script, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / script), *map(str, args)],
                              capture_output=True, check=False)

    def test_runner_matches_both_public_receipts(self):
        with scratch(Path.cwd()) as folder:
            for case in ("majority", "hold"):
                with self.subTest(case=case):
                    source = ROOT / "cases" / f"{case}.json"
                    output = Path(folder) / f"{case}.json"
                    self.assertEqual(self.command("run.py", source, output).returncode, 0)
                    self.assertEqual(output.read_bytes(),
                                     (ROOT / "examples" / f"{case}.ok.json").read_bytes())
                    self.assertEqual(self.command("check.py", source, output).returncode, 0)

    def test_checker_rejects_forgery_and_noncanonical_output(self):
        source = ROOT / "cases" / "majority.json"
        forged = ROOT / "examples" / "majority.bad.json"
        self.assertEqual(self.command("check.py", source, forged).returncode, 1)
        with scratch(Path.cwd()) as folder:
            output = Path(folder) / "receipt.json"
            output.write_bytes(check.expected(self.case).replace(b"\n", b"\r\n"))
            self.assertEqual(self.command("check.py", source, output).returncode, 1)

    def test_invalid_input_does_not_overwrite_destination(self):
        with scratch(Path.cwd()) as folder:
            source = Path(folder) / "case.json"
            source.write_bytes(b"{}")
            output = Path(folder) / "receipt.json"
            output.write_bytes(b"previous")
            self.assertEqual(self.command("run.py", source, output).returncode, 1)
            self.assertEqual(output.read_bytes(), b"previous")

    def test_runner_refuses_to_overwrite_case(self):
        with scratch(Path.cwd()) as folder:
            source = Path(folder) / "case.json"
            original = (ROOT / "cases" / "majority.json").read_bytes()
            source.write_bytes(original)
            self.assertEqual(self.command("run.py", source, source).returncode, 1)
            self.assertEqual(source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
