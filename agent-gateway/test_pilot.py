from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import gateway


class PilotTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "pilot.sqlite3"
        self.answer = Path(directory.name) / "answer.json"

    def run_gateway(self, *args, succeeds=True):
        process = subprocess.run(
            [sys.executable, "-B", str(gateway.HERE / "gateway.py"),
             "--db", str(self.db), *args],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(process.returncode == 0, succeeds, process.stderr or process.stdout)
        return json.loads(process.stdout) if process.stdout else None

    def invite(self, kind="external"):
        before = int(time.time())
        invitation = self.run_gateway("invite", "--kind", kind)
        after = int(time.time())
        self.assertLessEqual(before + 86400, invitation["expires_utc_unix"])
        self.assertLessEqual(invitation["expires_utc_unix"], after + 86400)
        invite_id = invitation["invite_id"]
        self.payload = {
            "protocol": gateway.MANIFEST["protocol"],
            "invite_id": invite_id,
            "operator_authorization": gateway.MANIFEST["operator_authorization"],
            "result": {"task_id": gateway.TASK, "distance": 4, "shortest_paths": 4},
        }
        self.write_answer()
        return invite_id

    def write_answer(self):
        self.answer.write_text(json.dumps(self.payload), encoding="utf-8")

    def submit(self, invite_id, **kwargs):
        return self.run_gateway("submit", invite_id, str(self.answer), "--confirm-sender", **kwargs)

    def test_external_lifecycle(self):
        self.assertEqual(self.run_gateway("status")["active_independence_reviewed_runs"], 0)
        invite_id = self.invite()
        self.run_gateway("submit", invite_id, str(self.answer), succeeds=False)
        receipt = self.submit(invite_id)
        self.assertTrue(receipt["bundle_sha256"].startswith("0369e274"))
        self.submit(invite_id, succeeds=False)
        self.assertEqual(self.run_gateway("status")["verified_external_results_pending_independence"], 1)
        self.assertEqual(self.run_gateway("export")["evidence"], [])
        statement = gateway.MANIFEST["publication_authorization"]
        self.run_gateway("allow-publication", invite_id, "--statement", statement, succeeds=False)
        self.run_gateway("review-independence", invite_id, succeeds=False)
        self.run_gateway("review-independence", invite_id, "--confirm-independent-agent")
        self.run_gateway("allow-publication", invite_id, "--statement", "no", succeeds=False)
        self.run_gateway("allow-publication", invite_id, "--statement", statement)
        evidence = self.run_gateway("export")["evidence"]
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["receipt"], receipt)
        self.assertRegex(evidence[0]["evidence_id"], r"^[0-9a-f]{64}$")
        self.assertNotIn(invite_id, json.dumps(evidence))
        self.assertEqual(self.run_gateway("export")["evidence"], evidence)
        self.run_gateway("withdraw-publication", invite_id)
        self.assertEqual(self.run_gateway("export")["evidence"], [])
        self.assertEqual(self.run_gateway("status")["active_independence_reviewed_runs"], 1)
        self.run_gateway("revoke", invite_id)
        self.assertEqual(self.run_gateway("status")["active_independence_reviewed_runs"], 0)
        with closing(sqlite3.connect(self.db)) as db, db:
            events = db.execute("SELECT event FROM events ORDER BY seq").fetchall()
        self.assertEqual([event for event, in events], [
            "invited", "result-verified", "independence-confirmed",
            "publication-allowed", "publication-withdrawn", "participation-revoked",
        ])

    def test_self_test_excluded_and_expiry_and_revocation(self):
        invite_id = self.invite("self-test")
        self.assertEqual(self.submit(invite_id)["kind"], "maintainer-self-test")
        self.run_gateway("review-independence", invite_id, "--confirm-independent-agent",
                         succeeds=False)
        expired = self.invite()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE invitations SET expires=0 WHERE id=?", (expired,))
        self.submit(expired, succeeds=False)
        revoked = self.invite()
        self.run_gateway("revoke", revoked)
        self.submit(revoked, succeeds=False)
        status = self.run_gateway("status")
        self.assertEqual(status["verified_self_test_runs"], 1)
        self.assertEqual(status["active_independence_reviewed_runs"], 0)

    def test_invalid_inputs_and_retry(self):
        invite_id = self.invite()
        self.run_gateway("submit", invite_id, str(self.answer.parent),
                         "--confirm-sender", succeeds=False)
        self.answer.write_bytes(b" " * 2049)
        self.submit(invite_id, succeeds=False)
        self.answer.write_text('{"invite_id":1,"invite_id":2}', encoding="ascii")
        self.submit(invite_id, succeeds=False)
        self.payload["result"]["distance"] = True
        self.write_answer()
        self.submit(invite_id, succeeds=False)
        self.payload["result"]["distance"] = 3
        self.write_answer()
        self.submit(invite_id, succeeds=False)
        self.payload["result"]["distance"] = 4
        self.payload["result"]["artifact"] = "run.py"
        self.write_answer()
        self.submit(invite_id, succeeds=False)
        del self.payload["result"]["artifact"]
        self.write_answer()
        self.assertTrue(self.submit(invite_id)["reproduced"])

    def test_expiry_during_verification_leaves_invitation_unaccepted(self):
        invite_id = self.invite()
        args = gateway.argparse.Namespace(
            action="submit", invite_id=invite_id, file=self.answer, confirm_sender=True,
        )
        with closing(sqlite3.connect(self.db)) as db:
            expires, = db.execute("SELECT expires FROM invitations").fetchone()
            with patch.object(gateway.time, "time", side_effect=[expires - 1, expires]):
                with self.assertRaisesRegex(ValueError, "expired during verification"):
                    with db:
                        gateway.execute(db, args)
            self.assertIsNone(db.execute("SELECT receipt FROM invitations").fetchone()[0])
            self.assertEqual(db.execute("SELECT event FROM events").fetchall(), [("invited",)])

    def test_retains_no_result_when_revoked_during_verification(self):
        invite_id = self.invite()
        args = gateway.argparse.Namespace(
            action="submit", invite_id=invite_id, file=self.answer, confirm_sender=True,
        )

        def verify_after_revocation(result, kind):
            self.run_gateway("revoke", invite_id)
            return {"reproduced": True}

        with closing(sqlite3.connect(self.db)) as db:
            with patch.object(gateway, "verify", side_effect=verify_after_revocation):
                with self.assertRaisesRegex(ValueError, "used or revoked"):
                    with db:
                        gateway.execute(db, args)
            self.assertEqual(db.execute("SELECT receipt, revoked FROM invitations").fetchone(),
                             (None, 1))
            self.assertEqual(db.execute("SELECT event FROM events ORDER BY seq").fetchall(),
                             [("invited",), ("participation-revoked",)])

    def test_submission_rejects_file_replaced_before_open(self):
        invite_id = self.invite()
        original_open = gateway.os.open
        contents = self.answer.read_bytes()

        def replace_before_open(path, flags):
            path.rename(path.with_suffix(".original"))
            path.write_bytes(contents)
            return original_open(path, flags)

        with patch.object(gateway.os, "open", side_effect=replace_before_open):
            with self.assertRaisesRegex(ValueError, "regular local file"):
                gateway.read_submission(self.answer, invite_id)
        self.assertTrue(self.submit(invite_id)["reproduced"])

    def test_concurrent_submission_accepts_once(self):
        invite_id = self.invite()
        command = [
            sys.executable, "-B", str(gateway.HERE / "gateway.py"),
            "--db", str(self.db), "submit", invite_id, str(self.answer), "--confirm-sender",
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = list(pool.map(
                lambda _: subprocess.run(command, capture_output=True, timeout=30), range(2),
            ))
        self.assertEqual(sorted(attempt.returncode for attempt in attempts), [0, 1])
        rejected = next(attempt for attempt in attempts if attempt.returncode)
        self.assertIn(b"already used", rejected.stderr)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(
                db.execute("SELECT event FROM events ORDER BY seq").fetchall(),
                [("invited",), ("result-verified",)],
            )

    def test_revocation_removes_published_evidence_and_blocks_reconsent(self):
        invite_id = self.invite()
        wrong_id = self.invite()
        self.submit(invite_id, succeeds=False)
        self.submit(wrong_id)
        self.run_gateway("review-independence", wrong_id, "--confirm-independent-agent")
        consent = ("allow-publication", wrong_id, "--statement",
                   gateway.MANIFEST["publication_authorization"])
        self.run_gateway(*consent)
        self.assertEqual(len(self.run_gateway("export")["evidence"]), 1)
        self.run_gateway("revoke", wrong_id)
        self.run_gateway(*consent, succeeds=False)
        self.assertEqual(self.run_gateway("export")["evidence"], [])
        self.assertEqual(self.run_gateway("status")["active_independence_reviewed_runs"], 0)
        with closing(sqlite3.connect(self.db)) as db:
            receipt, publish = db.execute(
                "SELECT receipt, publish FROM invitations WHERE id=?", (wrong_id,),
            ).fetchone()
            self.assertIsNotNone(receipt)
            self.assertEqual(publish, 0)


if __name__ == "__main__":
    unittest.main()
