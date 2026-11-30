import copy
from itertools import pairwise
from pathlib import Path
import subprocess
import sys
from contextlib import contextmanager
from uuid import uuid4
import unittest

import check
import solve


ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance.json"
VALID = ROOT / "examples" / "valid"
DISPUTED = ROOT / "examples" / "disputed"


@contextmanager
def receipt_directory():
    folder = ROOT / f".relay-test-{uuid4().hex}"
    folder.mkdir()
    try:
        yield folder
    finally:
        for role in ("survey", "load", "dispatch"):
            (folder / (role + ".json")).unlink(missing_ok=True)
        folder.rmdir()


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.case = check.read_json(INSTANCE)

    def cli(self, *arguments):
        return subprocess.run(
            [sys.executable, *map(str, arguments)], cwd=ROOT,
            capture_output=True, text=True, check=False,
        )

    def test_three_processes_reproduce_bundled_bytes(self):
        with receipt_directory() as folder:
            for role in solve.ROLES:
                run = self.cli("solve.py", INSTANCE, folder, "--role", role)
                self.assertEqual(run.returncode, 0, run.stderr)
                filename = role + ".json"
                self.assertEqual((folder / filename).read_bytes(), (VALID / filename).read_bytes())
                audit = self.cli("check.py", INSTANCE, folder, "--through", role)
                self.assertEqual(audit.returncode, 0, audit.stderr)
            self.assertEqual(audit.stdout.strip(),
                             'OK dispatch {"optimal_gates":["A","B"],"selected":"A"}')

    def test_valid_intermediate_decisions(self):
        surveyed = check.verify(self.case, VALID, "survey")
        self.assertEqual(surveyed[0], dict(gate="A", path="canal", eta=5, capacity=4))
        loaded = {row["gate"]: row for row in check.verify(self.case, VALID, "load")}
        self.assertEqual(loaded["B"], dict(gate="B", eta=5, items=["med", "water"],
                                          weight=4, score=11))
        self.assertEqual(loaded["C"]["score"], 17)
        self.assertEqual(loaded["D"]["score"], 10)

    def test_dispute_has_valid_links_and_reaches_different_decision(self):
        claimed = [check.read_json(DISPUTED / (role + ".json")) for role in solve.ROLES]
        self.assertIsNone(claimed[0]["parent_sha256"])
        for entry in claimed:
            self.assertEqual(entry["instance_sha256"], check.fingerprint(self.case))
        for parent, child in pairwise(claimed):
            self.assertEqual(child["parent_sha256"], check.fingerprint(parent))
        self.assertEqual(claimed[1]["output"], check.audit_load(self.case, claimed[0]["output"]))
        self.assertEqual(claimed[1]["output"][1]["score"], 13)
        self.assertEqual(claimed[2]["output"], check.audit_dispatch(self.case, claimed[1]["output"]))
        self.assertEqual(claimed[2]["output"], dict(selected="B", optimal_gates=["B"]))
        audit = self.cli("check.py", INSTANCE, DISPUTED)
        self.assertEqual(audit.returncode, 1)
        self.assertEqual(audit.stderr.strip(), "FAIL survey: gate B, eta: expected 5, got 4")

    def test_rejects_wrong_parent(self):
        entries = solve.solve(self.case)
        entries[1]["parent_sha256"] = "0" * 64
        with receipt_directory() as folder:
            solve.write_receipts(folder, entries)
            with self.assertRaisesRegex(ValueError, "^load: parent digest mismatch$"):
                check.verify(self.case, folder)

    def test_rejects_downstream_false_claims(self):
        for index, role in ((1, "load"), (2, "dispatch")):
            with self.subTest(role=role), receipt_directory() as folder:
                entries = solve.solve(self.case)
                if role == "load":
                    entries[index]["output"][0]["score"] += 1
                else:
                    entries[index]["output"]["selected"] = "B"
                solve.write_receipts(folder, entries)
                with self.assertRaisesRegex(ValueError, f"^{role}:"):
                    check.verify(self.case, folder)

    def test_reordered_inputs_preserve_decision(self):
        case = copy.deepcopy(self.case)
        case["routes"].reverse()
        case["cargo"].reverse()
        with receipt_directory() as folder:
            solve.write_receipts(folder, solve.solve(case))
            self.assertEqual(check.verify(case, folder), dict(selected="A", optimal_gates=["A", "B"]))
            with self.assertRaisesRegex(ValueError, "^survey: instance digest mismatch$"):
                check.verify(self.case, folder)

    def test_no_dispatch_when_all_gates_are_closed_or_no_cargo_is_feasible(self):
        for field, value in (("closed_gates", ["A", "B", "C", "D"]), ("cargo", [])):
            with self.subTest(field=field), receipt_directory() as folder:
                case = dict(self.case, **{field: value})
                solve.write_receipts(folder, solve.solve(case))
                self.assertEqual(check.verify(case, folder), dict(selected=None, optimal_gates=[]))

    def test_load_ties_prefer_lower_weight_then_ids(self):
        case = dict(self.case, closed_gates=[], cargo=[
            dict(id="c", weight=3, priority=10, deadline=10),
            dict(id="b", weight=1, priority=5, deadline=10),
            dict(id="a", weight=1, priority=5, deadline=10),
        ], routes=[dict(gate="A", path="p", legs=[1], capacity=3)])
        with receipt_directory() as folder:
            solve.write_receipts(folder, solve.solve(case))
            self.assertEqual(check.verify(case, folder, "load")[0]["items"], ["a", "b"])
            case["routes"][0]["capacity"] = 1
            solve.write_receipts(folder, solve.solve(case))
            self.assertEqual(check.verify(case, folder, "load")[0]["items"], ["a"])


if __name__ == "__main__":
    unittest.main()
