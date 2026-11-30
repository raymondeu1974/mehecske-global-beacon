"""End-to-end tests of the offline repair contract."""
# SPDX-License-Identifier: 0BSD

import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from uuid import uuid4

from check import ORDER, PARENTS, digest, read

ROOT = Path(__file__).resolve().parent
DISPUTED = ROOT / "examples" / "disputed"
REPAIRED = ROOT / "examples" / "repaired"


class RelayRepairTests(unittest.TestCase):
    def setUp(self):
        self.work = ROOT / f".test-{uuid4().hex}"
        self.work.mkdir()
        self.addCleanup(shutil.rmtree, self.work)
        self.run_dir = self.work / "run"

    def command(self, script, *args):
        return subprocess.run([sys.executable, "-B", script, *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, check=False)

    def checker(self, mode, source, *args):
        return self.command("check.py", mode, "instance.json", source, *args)

    def runner(self, source, destination=None):
        return self.command("repair.py", "instance.json", source, destination or self.run_dir)

    def change(self, directory, name, edit):
        path = directory / f"{name}.json"
        value = read(path)
        edit(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_disputed_hashes_all_match_but_measure_fails(self):
        receipts = {role: read(DISPUTED / f"{role}.json") for role in ORDER}
        for role in ORDER:
            self.assertEqual(receipts[role]["parents"],
                             {parent: digest(receipts[parent]) for parent in PARENTS[role]})
        self.assertEqual(receipts["release"]["output"]["decision"], "release")
        result = self.checker("batch", DISPUTED)
        self.assertEqual(result.returncode, 1)
        self.assertIn('measure: expected output {"stock":5}, got {"stock":8}', result.stderr)
        self.assertEqual(result.stdout, "")

    def test_halt_then_repair_is_byte_reproducible(self):
        source = shutil.copytree(DISPUTED, self.work / "source")
        for destination in (self.run_dir, self.work / "second"):
            result = self.runner(source, destination)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["HALT measure", "OK repaired hold"])
            self.assertEqual(sorted(path.name for path in destination.iterdir()),
                             sorted(path.name for path in REPAIRED.iterdir()))
            for sample in REPAIRED.iterdir():
                self.assertEqual(sample.read_bytes(), (destination / sample.name).read_bytes())
        for sample in DISPUTED.iterdir():
            self.assertEqual(sample.read_bytes(), (source / sample.name).read_bytes())
        trace = read(self.run_dir / "trace.json")["events"]
        self.assertEqual(trace[0]["blocked"], ["allocate", "release"])
        self.assertEqual([event["event"] for event in trace],
                         ["halt", "repair", "replay", "replay", "commit"])

    def test_check_valid_examples(self):
        self.assertEqual(self.checker("batch", REPAIRED).stdout.strip(), "OK batch hold")
        result = self.checker("repair", DISPUTED, REPAIRED)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "OK repair hold")

    def test_later_fault_preserves_prefix_and_replays_release(self):
        source = shutil.copytree(REPAIRED, self.work / "source")
        self.change(source, "allocate", lambda receipt: receipt["output"].update(units=True))
        result = self.runner(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "HALT allocate")
        trace = read(self.run_dir / "trace.json")["events"]
        self.assertEqual([event["event"] for event in trace],
                         ["verified", "halt", "repair", "replay", "commit"])
        self.assertEqual(trace[1]["blocked"], ["release"])
        self.assertEqual(trace[3]["old_sha256"], trace[3]["new_sha256"])
        self.assertEqual((self.run_dir / "measure.json").read_bytes(),
                         (source / "measure.json").read_bytes())
        self.assertEqual(self.checker("repair", source, self.run_dir).returncode, 0)

    def test_final_fault_blocks_no_descendants(self):
        source = shutil.copytree(REPAIRED, self.work / "source")
        self.change(source, "release", lambda receipt: receipt["output"].update(decision="release"))
        result = self.runner(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = read(self.run_dir / "trace.json")["events"]
        self.assertEqual([event["event"] for event in trace],
                         ["verified", "verified", "halt", "repair", "commit"])
        self.assertEqual(trace[2]["blocked"], [])
        self.assertEqual(self.checker("repair", source, self.run_dir).returncode, 0)

    def test_trace_missing_or_reordered_replay_is_rejected(self):
        for order in ([0, 1, 3, 4], [0, 1, 3, 2, 4]):
            with self.subTest(order=order):
                target = shutil.copytree(REPAIRED, self.work / str(len(order)))
                self.change(target, "trace",
                            lambda trace: trace.update(events=[trace["events"][i] for i in order]))
                result = self.checker("repair", DISPUTED, target)
                self.assertEqual(result.returncode, 1)
                self.assertIn("trace differs", result.stderr)

    def test_stale_parent_is_rejected_even_with_updated_trace(self):
        target = shutil.copytree(REPAIRED, self.run_dir)
        stale = digest(read(DISPUTED / "measure.json"))
        self.change(target, "release", lambda receipt: receipt["parents"].update(measure=stale))
        forged = digest(read(target / "release.json"))
        def update_trace(trace):
            trace["events"][-2]["new_sha256"] = forged
            trace["events"][-1]["release_sha256"] = forged
        self.change(target, "trace", update_trace)
        result = self.checker("repair", DISPUTED, target)
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid receipt", result.stderr)

    def test_valid_source_is_a_noop_and_existing_destination_is_preserved(self):
        result = self.runner(REPAIRED)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "OK already valid")
        self.assertFalse(self.run_dir.exists())
        self.run_dir.mkdir()
        marker = self.run_dir / "keep"
        marker.write_bytes(b"untouched")
        self.assertEqual(self.runner(DISPUTED).returncode, 1)
        self.assertEqual(list(self.run_dir.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"untouched")

    def test_bad_json_has_no_committed_bundle(self):
        source = shutil.copytree(DISPUTED, self.work / "source")
        (source / "allocate.json").write_text('{"role": 1, "role": 2}', encoding="utf-8")
        result = self.runner(source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate key", result.stderr)
        self.assertFalse(self.run_dir.exists())


if __name__ == "__main__":
    unittest.main()
