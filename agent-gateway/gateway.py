"""Maintain the supervised external-agent pilot from a private workspace."""

import argparse
from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
TASK = MANIFEST["task_id"]
PIN = MANIFEST["verifier"]["revision"]
ARENA = MANIFEST["verifier"]["path"]
BUNDLE = (
    ARENA, "discovery-kit/verify_benchmark.py",
    "discovery-kit/fixtures/interval-schedule-v1.json",
    "discovery-kit/fixtures/exact-cover-v1.json",
    "autonomous/beacon_runner.py", "autonomous/feed.json",
    "mission-pilot/call.json", "mission-pilot/verify.py",
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON member")
    return value


def read_submission(path, invite_id):
    limit = MANIFEST["max_submission_bytes"]
    error = "Submission must be a regular local file"
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(error)
    flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise ValueError(error)
        with os.fdopen(fd, "rb", closefd=False) as source:
            raw = source.read(limit + 1)
    finally:
        os.close(fd)
    if len(raw) > limit:
        raise ValueError("Submission exceeds size limit")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if (type(value) is not dict
            or value.keys() != {"protocol", "invite_id", "operator_authorization", "result"}
            or value["protocol"] != MANIFEST["protocol"]
            or value["invite_id"] != invite_id
            or value["operator_authorization"] != MANIFEST["operator_authorization"]):
        raise ValueError("Invalid submission envelope or operator authorization")
    result = value["result"]
    if (type(result) is not dict
            or result.keys() != {"task_id", "distance", "shortest_paths"}
            or result["task_id"] != TASK
            or type(result["distance"]) is not int or result["distance"] < 0
            or type(result["shortest_paths"]) is not int or result["shortest_paths"] < 1):
        raise ValueError("Invalid benchmark result")
    return result


def verify(result, kind):
    archive = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=zip", PIN, "--", *BUNDLE],
        cwd=HERE.parent, capture_output=True, check=True, timeout=15,
    ).stdout
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            for name in BUNDLE:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bundle.read(name))
        answer = root / "answer.json"
        answer.write_text(canonical(result), encoding="ascii")
        script = root / ARENA
        command = [
            sys.executable, "-IB", "-c",
            "import runpy, sys; script = sys.argv.pop(1); "
            "sys.path.insert(0, sys.argv.pop(1)); runpy.run_path(script, run_name='__main__')",
            str(script), str(script.parent), "verify", str(answer), "--operator-approved",
        ]
        if kind == "self-test":
            command.append("--self-test")
        checked = subprocess.run(command, cwd=root, capture_output=True, timeout=15)
        if checked.returncode:
            raise ValueError("Pinned Arena rejected the benchmark result")
        return json.loads(checked.stdout)


def open_ledger(path):
    if path.resolve().is_relative_to(HERE.parent):
        raise ValueError("Keep the ledger outside the repository in a private directory")
    return sqlite3.connect(path)


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS invitations (
        id TEXT PRIMARY KEY, expires INTEGER NOT NULL, kind TEXT NOT NULL,
        receipt TEXT, reviewed INTEGER NOT NULL DEFAULT 0,
        publish INTEGER NOT NULL DEFAULT 0, revoked INTEGER NOT NULL DEFAULT 0
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        seq INTEGER PRIMARY KEY, utc_unix INTEGER NOT NULL,
        invitation TEXT NOT NULL, event TEXT NOT NULL
    )""")


def record(db, invite_id, event, *, now=None):
    db.execute("INSERT INTO events(utc_unix, invitation, event) VALUES (?, ?, ?)",
               (int(time.time()) if now is None else now, invite_id, event))


def snapshot(db):
    eligible = db.execute(
        "SELECT id, receipt FROM invitations WHERE reviewed=1 AND publish=1 AND revoked=0 "
        "ORDER BY id"
    )
    return {
        "protocol": MANIFEST["protocol"], "verifier_revision": PIN,
        "evidence": [
            {
                "evidence_id": hashlib.sha256(
                    f"{MANIFEST['protocol']}:evidence:{invite_id}".encode("ascii")
                ).hexdigest(),
                "receipt": json.loads(receipt),
            }
            for invite_id, receipt in eligible
        ],
    }


def status(db):
    return {
        "verified_self_test_runs": db.execute(
            "SELECT count(*) FROM invitations WHERE kind='self-test' AND receipt IS NOT NULL"
        ).fetchone()[0],
        "verified_external_results_pending_independence": db.execute(
            "SELECT count(*) FROM invitations WHERE kind='external' AND receipt IS NOT NULL "
            "AND reviewed=0 AND revoked=0"
        ).fetchone()[0],
        "active_independence_reviewed_runs": db.execute(
            "SELECT count(*) FROM invitations WHERE reviewed=1 AND revoked=0"
        ).fetchone()[0],
        "public_evidence_eligible": db.execute(
            "SELECT count(*) FROM invitations WHERE reviewed=1 AND publish=1 AND revoked=0"
        ).fetchone()[0],
    }


def execute(db, args):
    now = int(time.time())
    if args.action == "invite":
        invite_id = uuid.uuid4().hex
        expires = now + MANIFEST["invite_ttl_seconds"]
        db.execute("INSERT INTO invitations(id, expires, kind) VALUES (?, ?, ?)",
                   (invite_id, expires, args.kind))
        record(db, invite_id, "invited")
        return {"invite_id": invite_id, "expires_utc_unix": expires}
    if args.action == "status":
        return status(db)
    if args.action == "export":
        return snapshot(db)

    invite_id = args.invite_id
    row = db.execute("SELECT * FROM invitations WHERE id=?", (invite_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown invitation")
    _, expires, kind, receipt, reviewed, publish, revoked = row
    if revoked:
        raise ValueError("Invitation already revoked")
    if args.action == "submit":
        if now >= expires or receipt is not None:
            raise ValueError("Invitation expired or already used")
        if not args.confirm_sender:
            raise ValueError("Confirm the previously authenticated sender")
        try:
            checked = verify(read_submission(args.file, invite_id), kind)
        except (ValueError, RecursionError):
            checked = None
        # Acquire the write lock only after verification, then check current state.
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        if now >= expires:
            raise ValueError("Invitation expired during verification")
        active = db.execute(
            "SELECT 1 FROM invitations WHERE id=? AND revoked=0 AND receipt IS NULL",
            (invite_id,),
        ).fetchone()
        if active is None:
            raise ValueError("Invitation already used or revoked")
        if checked is None:
            record(db, invite_id, "submission-rejected", now=now)
            return {"error": "Submission rejected"}
        db.execute("UPDATE invitations SET receipt=? WHERE id=?",
                   (canonical(checked), invite_id))
        record(db, invite_id, "result-verified", now=now)
        return checked
    if args.action == "review-independence":
        if not args.confirm_independent_agent or kind != "external" or receipt is None or reviewed:
            raise ValueError("Expected an unreviewed external result")
        db.execute("UPDATE invitations SET reviewed=1 WHERE id=?", (invite_id,))
        record(db, invite_id, "independence-confirmed")
    elif args.action == "allow-publication":
        if not reviewed or publish or args.statement != MANIFEST["publication_authorization"]:
            raise ValueError("Independent review and separate publication consent required")
        db.execute("UPDATE invitations SET publish=1 WHERE id=?", (invite_id,))
        record(db, invite_id, "publication-allowed")
    elif args.action == "withdraw-publication":
        if not publish:
            raise ValueError("No active publication consent")
        db.execute("UPDATE invitations SET publish=0 WHERE id=?", (invite_id,))
        record(db, invite_id, "publication-withdrawn")
    elif args.action == "revoke":
        db.execute("UPDATE invitations SET revoked=1, publish=0 WHERE id=?", (invite_id,))
        record(db, invite_id, "participation-revoked")
    else:
        raise ValueError("Unknown action")
    return {"event": args.action, "invite_id": invite_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    invite = commands.add_parser("invite")
    invite.add_argument("--kind", choices=("self-test", "external"), required=True)
    submit = commands.add_parser("submit")
    submit.add_argument("invite_id")
    submit.add_argument("file", type=Path)
    submit.add_argument("--confirm-sender", action="store_true", required=True)
    review = commands.add_parser("review-independence")
    review.add_argument("--confirm-independent-agent", action="store_true", required=True)
    publish = commands.add_parser("allow-publication")
    publish.add_argument("--statement", required=True)
    for action in ("withdraw-publication", "revoke"):
        commands.add_parser(action)
    for action in ("review-independence", "allow-publication",
                   "withdraw-publication", "revoke"):
        commands.choices[action].add_argument("invite_id")
    commands.add_parser("status")
    commands.add_parser("export")
    args = parser.parse_args()
    if hasattr(args, "invite_id") and not re.fullmatch("[0-9a-f]{32}", args.invite_id):
        parser.error("Invalid invitation ID")
    try:
        with closing(open_ledger(args.db)) as db:
            setup(db)
            with db:
                if args.action != "submit":
                    db.execute("BEGIN" if args.action in {"status", "export"} else "BEGIN IMMEDIATE")
                result = execute(db, args)
    except ValueError as error:
        parser.exit(1, f"Gateway: {error}\n")
    except (OSError, sqlite3.Error, subprocess.SubprocessError, zipfile.BadZipFile, KeyError):
        parser.exit(1, "Gateway: private ledger, input or pinned verifier unavailable\n")
    print(canonical(result))
    return int("error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
