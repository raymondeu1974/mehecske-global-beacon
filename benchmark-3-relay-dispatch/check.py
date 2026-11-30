"""Independently audit Relay Dispatch receipts using only the public contract."""

import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys


def canonical(data):
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def fingerprint(data):
    return sha256(canonical(data).encode("ascii")).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def audit_survey(case, _):
    candidates = sorted(
        (r["gate"], sum(r["legs"]), r["path"], r["capacity"]) for r in case["routes"]
    )
    results = []
    for gate, rows in groupby(candidates, key=lambda row: row[0]):
        _, eta, path, capacity = next(rows)
        results.append(dict(gate=gate, path=path, eta=eta, capacity=capacity))
    return results


def audit_load(case, surveyed):
    cargo = case["cargo"]
    results = []
    for route in surveyed:
        best = None
        for mask in range(1, 1 << len(cargo)):
            items = [item for i, item in enumerate(cargo) if mask & (1 << i)]
            if route["eta"] > min(item["deadline"] for item in items):
                continue
            weight = sum(item["weight"] for item in items)
            if weight > route["capacity"]:
                continue
            score = sum(item["priority"] for item in items)
            ids = sorted(item["id"] for item in items)
            candidate = (-score, weight, ids)
            if best is None or candidate < best:
                best = candidate
        if best is not None:
            score, weight, ids = best
            results.append(dict(gate=route["gate"], eta=route["eta"],
                                items=ids, weight=weight, score=-score))
    return results


def audit_dispatch(case, plans):
    by_rank = {}
    for plan in plans:
        if plan["gate"] not in case["closed_gates"]:
            rank = (plan["score"], -plan["eta"])
            by_rank.setdefault(rank, []).append(plan["gate"])
    ties = sorted(by_rank[max(by_rank)]) if by_rank else []
    return dict(selected=ties[0] if ties else None, optimal_gates=ties)


AUDITS = {"survey": audit_survey, "load": audit_load, "dispatch": audit_dispatch}


def difference(expected, actual):
    if isinstance(expected, list) and isinstance(actual, list):
        for correct, claimed in zip(expected, actual):
            if canonical(correct) != canonical(claimed):
                if isinstance(claimed, dict) and correct["gate"] == claimed.get("gate"):
                    for field in sorted(correct):
                        if field in claimed and canonical(correct[field]) != canonical(claimed[field]):
                            return (f"gate {correct['gate']}, {field}: "
                                    f"expected {canonical(correct[field])}, got {canonical(claimed[field])}")
                return f"expected row {canonical(correct)}, got {canonical(claimed)}"
        return f"expected {len(expected)} rows, got {len(actual)}"
    return f"expected {canonical(expected)}, got {canonical(actual)}"


def verify(case, directory, through="dispatch"):
    parent = None
    case_hash = fingerprint(case)
    for role, audit in AUDITS.items():
        try:
            claimed = read_json(directory / (role + ".json"))
        except (OSError, ValueError) as error:
            raise ValueError(f"{role}: {error}") from error
        fields = {"role", "instance_sha256", "parent_sha256", "output"}
        if not isinstance(claimed, dict) or claimed.keys() != fields:
            raise ValueError(f"{role}: invalid receipt fields")
        if claimed["role"] != role:
            raise ValueError(f"{role}: wrong role")
        if claimed["instance_sha256"] != case_hash:
            raise ValueError(f"{role}: instance digest mismatch")
        previous_hash = None if parent is None else fingerprint(parent)
        if claimed["parent_sha256"] != previous_hash:
            raise ValueError(f"{role}: parent digest mismatch")
        correct = audit(case, None if parent is None else parent["output"])
        if canonical(claimed["output"]) != canonical(correct):
            raise ValueError(f"{role}: {difference(correct, claimed['output'])}")
        if role == through:
            return claimed["output"]
        parent = claimed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--through", choices=AUDITS, default="dispatch")
    args = parser.parse_args()
    try:
        output = verify(read_json(args.instance), args.receipts, args.through)
    except (ValueError, OSError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print(f"OK {args.through} {canonical(output)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
