"""Halt on the first invalid receipt, then repair and replay into a fresh bundle."""
# SPDX-License-Identifier: 0BSD

import argparse
from pathlib import Path
import shutil
from statistics import median
import sys
from uuid import uuid4

from check import ORDER, PARENTS, batch, canonical, digest, file_bytes, first_fault, instance, verify_repair


def solve(case, role, accepted):
    if role == "measure":
        output = {"stock": median(case["readings"])}
    elif role == "allocate":
        available = accepted["measure"]["output"]["stock"] - case["reserve"]
        output = {"units": min(case["demand"], max(0, available))}
    else:
        enough_stock = accepted["measure"]["output"]["stock"] >= case["min_stock"]
        full_order = accepted["allocate"]["output"]["units"] == case["demand"]
        output = {"decision": "release" if enough_stock and full_order else "hold"}
    return {
        "role": role,
        "instance_sha256": digest(case),
        "parents": {parent: digest(accepted[parent]) for parent in PARENTS[role]},
        "output": output,
    }


def repair(case, source, destination):
    accepted = {}
    events = []
    for index, role in enumerate(ORDER):
        want = solve(case, role, accepted)
        got = source[role]
        if canonical(want) != canonical(got):
            events.append({
                "event": "halt", "role": role, "blocked": list(ORDER[index + 1:]),
                "expected_sha256": digest(want), "rejected_sha256": digest(got),
            })
            print(f"HALT {role}", flush=True)
            break
        accepted[role] = got
        events.append({"event": "verified", "role": role, "sha256": digest(got)})
    else:
        if first_fault(case, source) is not None:
            raise ValueError("checker rejected source batch")
        print("OK already valid")
        return

    for name in ORDER[index:]:
        receipt = solve(case, name, accepted)
        accepted[name] = receipt
        events.append({
            "event": "repair" if name == role else "replay", "role": name,
            "old_sha256": digest(source[name]), "new_sha256": digest(receipt),
        })
    events.append({"event": "commit", "release_sha256": digest(accepted["release"])})
    trace = {"instance_sha256": digest(case), "events": events}
    verify_repair(case, source, accepted, trace)

    staging = destination.parent / f".relay-repair-{uuid4().hex}"
    staging.mkdir()
    try:
        for role, receipt in accepted.items():
            (staging / f"{role}.json").write_bytes(file_bytes(receipt))
        (staging / "trace.json").write_bytes(file_bytes(trace))
        if destination.exists() or destination.is_symlink():
            raise ValueError("destination already exists")
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    print("OK repaired", accepted["release"]["output"]["decision"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.destination.exists() or args.destination.is_symlink():
            raise ValueError("destination already exists")
        repair(instance(args.instance), batch(args.source), args.destination)
    except (OSError, ValueError, RecursionError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
