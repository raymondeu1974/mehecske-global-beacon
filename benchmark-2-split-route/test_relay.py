import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import NamedTemporaryFile

from protocol import ROOT, ROLES, read, seal, write


def run(script, *args):
    return subprocess.run([sys.executable, "-B", script, *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)


class RelayTests(unittest.TestCase):
    def scratch_file(self):
        with NamedTemporaryFile(dir=ROOT, suffix=".json", delete=False) as stream:
            path = Path(stream.name)
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def example(self, name):
        return ROOT / "examples" / f"{name}.json"

    def test_reference_is_byte_reproducible(self):
        for role in ROLES:
            with self.subTest(role=role):
                output = self.scratch_file()
                result = run("solve.py", role, output)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(output.read_bytes(), self.example(role).read_bytes())
                result = run("verify.py", "receipt", role, output)
                self.assertEqual((result.returncode, result.stdout), (0, f"{role}: PASS\n"))

    def test_team_preserves_tie_and_unreachable_gates(self):
        result = run("verify.py", "team", self.example("west"), self.example("east"))
        self.assertEqual(result.returncode, 0, result.stdout)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[:2], ["west: PASS", "east: PASS"])
        team = json.loads(lines[2])
        self.assertEqual((team["distance"], team["optimal_gates"]), (7, ["A", "B"]))
        self.assertEqual(team["receipts"], {
            role: read(self.example(role))["receipt_sha256"] for role in ROLES
        })
        self.assertIsNone(read(self.example("west"))["distances"]["D"])
        self.assertIsNone(read(self.example("east"))["distances"]["C"])

    def test_dispute_localizes_resealed_error(self):
        example = self.example("east-disputed")
        body = read(example)
        supplied = body.pop("receipt_sha256")
        self.assertEqual(seal(body)["receipt_sha256"], supplied)
        result = run("verify.py", "team", self.example("west"), example)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            "west: PASS", "east: FAIL DISTANCES: B: claimed 6, expected 5",
        ])

    def test_rejects_tampering_wrong_role_and_invalid_json(self):
        path = self.scratch_file()
        payload = read(self.example("west"))
        payload["distances"]["A"] = 9
        write(path, payload)
        for role, expected in (("west", "HASH:"), ("east", "BINDING: role")):
            with self.subTest(role=role):
                result = run("verify.py", "receipt", role, path)
                self.assertEqual(result.returncode, 1)
                self.assertIn(expected, result.stdout)
        payload["distances"]["A"] = True
        payload.pop("receipt_sha256")
        write(path, seal(payload))
        result = run("verify.py", "receipt", "west", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("SCHEMA:", result.stdout)
        path.write_bytes(b'{"role":"west","role":"east"}')
        result = run("verify.py", "receipt", "west", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate JSON key", result.stdout)


if __name__ == "__main__":
    unittest.main()
