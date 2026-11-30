"""Reference runner for Evidence Consensus."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "evidence-consensus-v1"
ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def invalid_number(token):
    raise ValueError(f"invalid numeric form: {token}")


def exact_keys(obj, *names):
    require(type(obj) is dict and obj.keys() == set(names), "invalid object fields")


def identifier(value):
    require(type(value) is str and ID.fullmatch(value), "invalid identifier")


def integer(value):
    require(type(value) is int and -1000000 <= value <= 1000000, "invalid integer")


def read_case(path):
    case = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_float=invalid_number, parse_constant=invalid_number)
    exact_keys(case, "schema", "case", "required", "ledger", "reports")
    require(case["schema"] == SCHEMA, "invalid schema")
    identifier(case["case"])
    required = case["required"]
    require(type(required) is list and 1 <= len(required) <= 20, "invalid required slots")
    for slot in required:
        identifier(slot)
    require(len(set(required)) == len(required), "duplicate required slot")
    ledger = case["ledger"]
    require(type(ledger) is dict and ledger.keys() <= set(required), "invalid ledger")
    for value in ledger.values():
        integer(value)
    reports = case["reports"]
    require(type(reports) is list and len(reports) == 3, "expected three reports")
    for report in reports:
        exact_keys(report, "role", "claim", "evidence")
        identifier(report["role"])
        integer(report["claim"])
        evidence = report["evidence"]
        require(type(evidence) is list and len(evidence) <= 40, "invalid evidence array")
        for row in evidence:
            exact_keys(row, "id", "value")
            identifier(row["id"])
            integer(row["value"])
    require(len({report["role"] for report in reports}) == 3, "duplicate role")
    return case


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            + "\n").encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def assessment(required, ledger, report):
    evidence = {row["id"]: row["value"] for row in report["evidence"]}
    if len(evidence) < len(report["evidence"]):
        return "duplicate_evidence"
    if evidence.keys() - required:
        return "unknown_slot"
    if any(evidence[slot] != ledger[slot] for slot in evidence.keys() & ledger.keys()):
        return "value_mismatch"
    if required - ledger.keys():
        return "ledger_incomplete"
    if required - evidence.keys():
        return "missing_evidence"
    if sum(evidence.values()) != report["claim"]:
        return "claim_mismatch"
    return "verified"


def receipt(case):
    trace = []
    support = []
    value = None
    required = set(case["required"])
    for report in sorted(case["reports"], key=lambda item: item["role"]):
        reason = assessment(required, case["ledger"], report)
        accepted = reason == "verified"
        if accepted:
            support.append(report["role"])
            value = report["claim"]
        trace.append(dict(event="assess", role=report["role"], claim=report["claim"],
                          status="accept" if accepted else "reject", reason=reason))
    decision = "accept" if support else "abstain"
    trace.append(dict(event="decide", decision=decision, value=value, support=support))
    result = dict(schema=SCHEMA, case=case["case"], input_sha256=digest(case),
                  decision=decision, value=value, support=support, trace=trace)
    result["receipt_sha256"] = digest(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.case.resolve() == args.output.resolve() or (
            args.output.exists() and args.case.samefile(args.output)
        ):
            raise ValueError("case and output must be distinct")
        data = canonical(receipt(read_case(args.case)))
        args.output.write_bytes(data)
    except (ValueError, OSError, RecursionError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
