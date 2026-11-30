"""Verify a receipt independently, or adjudicate the paired result."""
import argparse
from pathlib import Path

from protocol import FORMAT, ROOT, ROLES, TASK, canonical, digest, read


class ReceiptError(ValueError):
    pass


def expected_distances(shard):
    # Bellman-Ford in the original direction, independently of the agent.
    edges = shard["edges"]
    nodes = {node for start, end, _ in edges for node in (start, end)}
    result = {}
    for gate in shard["gates"]:
        source, target = shard["terminal"], gate
        if shard["role"] == "east":
            source, target = target, source
        distances = {source: 0}
        for _ in range(len(nodes) - 1):
            for start, end, weight in edges:
                if start in distances:
                    candidate = distances[start] + weight
                    if end not in distances or candidate < distances[end]:
                        distances[end] = candidate
        result[gate] = distances.get(target)
    return result


def check(role, path):
    shard = read(ROOT / "fixtures" / f"{role}.json")
    receipt = read(path)
    header = {
        "format": FORMAT, "task_id": TASK, "role": role,
        "fixture_sha256": digest(shard),
    }
    if type(receipt) is not dict or receipt.keys() != header.keys() | {
        "receipt_sha256", "distances",
    }:
        raise ReceiptError("SCHEMA: unexpected receipt fields")
    for key, expected in header.items():
        if receipt[key] != expected:
            raise ReceiptError(f"BINDING: {key} does not match")
    claimed = receipt["distances"]
    if type(claimed) is not dict or claimed.keys() != set(shard["gates"]):
        raise ReceiptError("SCHEMA: distances must cover exactly the fixture gates")
    if any(v is not None and (type(v) is not int or v < 0) for v in claimed.values()):
        raise ReceiptError("SCHEMA: distances must be nonnegative integers or null")
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    if receipt["receipt_sha256"] != digest(body):
        raise ReceiptError("HASH: receipt digest does not match")
    expected = expected_distances(shard)
    differences = [
        f"{gate}: claimed {claimed[gate]}, expected {expected[gate]}"
        for gate in shard["gates"] if claimed[gate] != expected[gate]
    ]
    if differences:
        raise ReceiptError("DISTANCES: " + "; ".join(differences))
    return receipt


def team_result(west, east):
    totals = {}
    for gate, first in west["distances"].items():
        second = east["distances"][gate]
        if first is not None and second is not None:
            totals[gate] = first + second
    best = min(totals.values(), default=None)
    return {
        "task_id": TASK,
        "distance": best,
        "optimal_gates": sorted(gate for gate, cost in totals.items() if cost == best),
        "receipts": {r["role"]: r["receipt_sha256"] for r in (west, east)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    single = sub.add_parser("receipt")
    single.add_argument("role", choices=ROLES)
    single.add_argument("file", type=Path)
    pair = sub.add_parser("team")
    pair.add_argument("west", type=Path)
    pair.add_argument("east", type=Path)
    args = parser.parse_args()
    inputs = [(args.role, args.file)] if args.mode == "receipt" else [
        ("west", args.west), ("east", args.east),
    ]
    accepted = []
    for role, path in inputs:
        try:
            accepted.append(check(role, path))
        except (ValueError, OSError, RecursionError) as error:
            print(f"{role}: FAIL {error}")
        else:
            print(f"{role}: PASS")
    if len(accepted) != len(inputs):
        return 1
    if args.mode == "team":
        print(canonical(team_result(*accepted)).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
