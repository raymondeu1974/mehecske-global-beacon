"""Reference solvers for the three Relay Dispatch roles."""

import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path


ROLES = ("survey", "load", "dispatch")


def digest(value):
    wire = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(wire.encode("ascii")).hexdigest()


def survey(routes):
    by_gate = {}
    for route in routes:
        row = {
            "gate": route["gate"], "path": route["path"],
            "eta": sum(route["legs"]), "capacity": route["capacity"],
        }
        key = (row["eta"], row["path"])
        gate = row["gate"]
        if gate not in by_gate or key < by_gate[gate][0]:
            by_gate[gate] = (key, row)
    return [by_gate[gate][1] for gate in sorted(by_gate)]


def load(cargo, surveyed):
    plans = []
    for route in surveyed:
        eligible = sorted(
            (item for item in cargo if route["eta"] <= item["deadline"]),
            key=lambda item: item["id"],
        )
        candidates = []
        for count in range(1, len(eligible) + 1):
            for subset in combinations(eligible, count):
                weight = sum(item["weight"] for item in subset)
                if weight <= route["capacity"]:
                    score = sum(item["priority"] for item in subset)
                    ids = [item["id"] for item in subset]
                    candidates.append((-score, weight, ids))
        if candidates:
            negative_score, weight, ids = min(candidates)
            plans.append({
                "gate": route["gate"], "eta": route["eta"],
                "items": ids, "weight": weight, "score": -negative_score,
            })
    return plans


def dispatch(closed_gates, plans):
    eligible = [plan for plan in plans if plan["gate"] not in closed_gates]
    if not eligible:
        return {"selected": None, "optimal_gates": []}
    eligible.sort(key=lambda plan: (-plan["score"], plan["eta"], plan["gate"]))
    winner = eligible[0]
    tied = [
        plan["gate"] for plan in eligible
        if (plan["score"], plan["eta"]) == (winner["score"], winner["eta"])
    ]
    return {"selected": winner["gate"], "optimal_gates": tied}


def receipt(role, case_digest, parent, output):
    return {
        "role": role, "instance_sha256": case_digest,
        "parent_sha256": None if parent is None else digest(parent),
        "output": output,
    }


def solve(case):
    case_digest = digest(case)
    first = receipt("survey", case_digest, None, survey(case["routes"]))
    return downstream(case, first)


def downstream(case, first):
    case_digest = digest(case)
    second = receipt("load", case_digest, first, load(case["cargo"], first["output"]))
    third = receipt(
        "dispatch", case_digest, second, dispatch(case["closed_gates"], second["output"])
    )
    return first, second, third


def write_receipts(destination, receipts):
    destination.mkdir(parents=True, exist_ok=True)
    for entry in receipts:
        output = json.dumps(entry, indent=2, sort_keys=True, ensure_ascii=True)
        (destination / (entry["role"] + ".json")).write_bytes((output + "\n").encode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--role", choices=ROLES)
    args = parser.parse_args()
    case = json.loads(args.instance.read_text(encoding="utf-8"))
    if args.role is None:
        write_receipts(args.destination, solve(case))
        return

    role = args.role
    parent = None
    if role == "survey":
        output = survey(case["routes"])
    else:
        previous_role = ROLES[ROLES.index(role) - 1]
        parent = json.loads(
            (args.destination / (previous_role + ".json")).read_text(encoding="utf-8")
        )
        if parent["role"] != previous_role or parent["instance_sha256"] != digest(case):
            parser.error("parent role or instance digest does not match")
        if role == "load":
            output = load(case["cargo"], parent["output"])
        else:
            output = dispatch(case["closed_gates"], parent["output"])
    write_receipts(args.destination, [receipt(role, digest(case), parent, output)])


if __name__ == "__main__":
    main()
