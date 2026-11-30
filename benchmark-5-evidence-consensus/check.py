"""Standalone Evidence Consensus receipt checker and reproduction oracle."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


def parse_object(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError(f"repeated JSON key: {key}")
        obj[key] = value
    return obj


def reject_number(value):
    raise ValueError(f"expected an integer, got {value}")


def shape(obj, fields):
    if not isinstance(obj, dict) or set(obj) != set(fields.split()):
        raise ValueError(f"expected fields: {fields}")


def name(value):
    if not isinstance(value, str) or re.fullmatch("[a-z][a-z0-9_-]{0,31}", value) is None:
        raise ValueError("bad identifier")
    return value


def number(value):
    if type(value) is not int or abs(value) > 10**6:
        raise ValueError("bad integer")


def array(value, low, high):
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ValueError("bad array length or type")
    return value


def load(path):
    case = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=parse_object,
                      parse_float=reject_number, parse_constant=reject_number)
    shape(case, "case schema reports ledger required")
    name(case["case"])
    if case["schema"] != "evidence-consensus-v1":
        raise ValueError("unsupported schema")
    slots = array(case["required"], 1, 20)
    required = {name(slot) for slot in slots}
    if len(slots) != len(required):
        raise ValueError("repeated required slot")
    if not isinstance(case["ledger"], dict):
        raise ValueError("ledger must be an object")
    for slot, value in case["ledger"].items():
        if slot not in required:
            raise ValueError("unexpected ledger slot")
        number(value)
    roles = set()
    for report in array(case["reports"], 3, 3):
        shape(report, "claim evidence role")
        role = name(report["role"])
        if role in roles:
            raise ValueError("repeated role")
        roles.add(role)
        number(report["claim"])
        for row in array(report["evidence"], 0, 40):
            shape(row, "value id")
            name(row["id"])
            number(row["value"])
    return case


def encode(obj):
    return (json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
            + "\n").encode("utf-8")


def expected(case):
    needed = set(case["required"])
    ledger = case["ledger"]
    trace = []
    support = []
    value = None
    by_role = {report["role"]: report for report in case["reports"]}
    for role in sorted(by_role):
        claim = by_role[role]["claim"]
        rows = [(row["id"], row["value"]) for row in by_role[role]["evidence"]]
        cited = {slot for slot, _ in rows}
        checks = [
            (len(cited) != len(rows), "duplicate_evidence"),
            (not cited <= needed, "unknown_slot"),
            (any(slot in ledger and observed != ledger[slot] for slot, observed in rows),
             "value_mismatch"),
            (set(ledger) != needed, "ledger_incomplete"),
            (cited != needed, "missing_evidence"),
            (sum(observed for _, observed in rows) != claim, "claim_mismatch"),
        ]
        reason = next((label for failed, label in checks if failed), "verified")
        event = {"event": "assess", "role": role, "claim": claim,
                 "status": "reject", "reason": reason}
        if reason == "verified":
            support.append(role)
            value = claim
            event["status"] = "accept"
        trace.append(event)
    outcome = {"decision": "accept" if support else "abstain",
               "support": support, "value": value}
    trace.append({"event": "decide", **outcome})
    body = {"schema": case["schema"], "case": case["case"], "trace": trace,
            "input_sha256": sha256(encode(case)).hexdigest(), **outcome}
    return encode({**body, "receipt_sha256": sha256(encode(body)).hexdigest()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("receipt", type=Path, nargs="?")
    parser.add_argument("--derive", action="store_true", help="write expected bytes to stdout")
    args = parser.parse_args()
    if args.derive == (args.receipt is not None):
        parser.error("provide a receipt path or --derive")
    try:
        result = expected(load(args.case))
        if args.derive:
            sys.stdout.buffer.write(result)
        else:
            if args.receipt.read_bytes() != result:
                raise ValueError("receipt differs from the canonical verified result")
            print("OK")
    except (OSError, ValueError, RecursionError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
