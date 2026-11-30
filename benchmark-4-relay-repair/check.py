"""Independent verification of receipts and repair traces."""
# SPDX-License-Identifier: 0BSD

import argparse
import hashlib
import json
from pathlib import Path
import sys

ORDER = ("measure", "allocate", "release")
PARENTS = {"measure": (), "allocate": ("measure",), "release": ("measure", "allocate")}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key: {key}")
        obj[key] = value
    return obj


def read(path):
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    canonical(value)  # Reject nonfinite numbers at any depth.
    return value


def instance(path):
    value = read(path)
    if not isinstance(value, dict) or set(value) != {"readings", "reserve", "demand", "min_stock"}:
        raise ValueError("incorrect instance fields")
    readings = value["readings"]
    if not isinstance(readings, list) or len(readings) not in range(1, 16, 2):
        raise ValueError("expected 1 to 15 readings with odd length")
    numbers = readings + [value[key] for key in ("reserve", "demand", "min_stock")]
    if any(type(number) is not int or not 0 <= number <= 1000 for number in numbers):
        raise ValueError("expected integers between 0 and 1000")
    if value["demand"] == 0:
        raise ValueError("demand must be positive")
    return value


def batch(directory):
    return {role: read(directory / f"{role}.json") for role in ORDER}


def expected(case, role, verified):
    if role == "measure":
        readings = case["readings"]
        half = len(readings) // 2
        stock = next(n for n in readings
                     if sum(x < n for x in readings) <= half
                     and sum(x > n for x in readings) <= half)
        output = {"stock": stock}
    elif role == "allocate":
        stock = verified["measure"]["output"]["stock"]
        units = sum(case["reserve"] + n <= stock for n in range(1, case["demand"] + 1))
        output = {"units": units}
    else:
        stock = verified["measure"]["output"]["stock"]
        units = verified["allocate"]["output"]["units"]
        decision = "hold"
        if stock >= case["min_stock"] and units == case["demand"]:
            decision = "release"
        output = {"decision": decision}
    return {
        "role": role,
        "instance_sha256": digest(case),
        "parents": {parent: digest(verified[parent]) for parent in PARENTS[role]},
        "output": output,
    }


def first_fault(case, receipts):
    verified = {}
    for role in ORDER:
        want = expected(case, role, verified)
        got = receipts[role]
        if canonical(want) != canonical(got):
            return role, want
        verified[role] = got
    return None


def verify_repair(case, source, repaired, trace):
    fault = first_fault(case, source)
    if fault is None:
        raise ValueError("source batch has no fault to repair")
    role, wanted = fault
    start = ORDER.index(role)
    if first_fault(case, repaired) is not None:
        raise ValueError("repaired batch contains an invalid receipt")
    old = {name: digest(source[name]) for name in ORDER}
    new = {name: digest(repaired[name]) for name in ORDER}
    for name in ORDER[:start]:
        if old[name] != new[name]:
            raise ValueError(f"verified prefix changed: {name}")
    events = [{"event": "verified", "role": name, "sha256": old[name]} for name in ORDER[:start]]
    events.append({
        "event": "halt", "role": role, "blocked": list(ORDER[start + 1:]),
        "expected_sha256": digest(wanted), "rejected_sha256": old[role],
    })
    for name in ORDER[start:]:
        events.append({
            "event": "repair" if name == role else "replay",
            "role": name, "old_sha256": old[name], "new_sha256": new[name],
        })
    events.append({"event": "commit", "release_sha256": new["release"]})
    want = {"instance_sha256": digest(case), "events": events}
    if canonical(trace) != canonical(want):
        raise ValueError("repair trace differs from independent reconstruction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("batch", "repair"):
        command = sub.add_parser(mode)
        command.add_argument("instance", type=Path)
        command.add_argument("source", type=Path)
        if mode == "repair":
            command.add_argument("repaired", type=Path)
    args = parser.parse_args()
    try:
        case = instance(args.instance)
        source = batch(args.source)
        if args.mode == "batch":
            fault = first_fault(case, source)
            if fault is not None:
                role, want = fault
                claimed = source[role]
                if isinstance(claimed, dict) and "output" in claimed:
                    if canonical(claimed["output"]) != canonical(want["output"]):
                        raise ValueError(f"{role}: expected output {canonical(want['output']).decode()}, "
                                         f"got {canonical(claimed['output']).decode()}")
                raise ValueError(f"{role}: receipt differs from expected")
            print("OK batch", source["release"]["output"]["decision"])
        else:
            repaired = batch(args.repaired)
            verify_repair(case, source, repaired, read(args.repaired / "trace.json"))
            print("OK repair", repaired["release"]["output"]["decision"])
    except (OSError, ValueError, RecursionError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
