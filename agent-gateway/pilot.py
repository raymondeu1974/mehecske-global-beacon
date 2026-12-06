"""Run one local check of the Independent Agent pilot."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from gateway import HERE, MANIFEST, PIN, TASK, canonical, unique_object, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--operator-approved", action="store_true", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", action="store_true", help="Print only the pinned graph")
    mode.add_argument("--self-test", action="store_true", help="Check a built-in answer")
    mode.add_argument("--result", type=Path, help="Verify your agent's JSON answer")
    args = parser.parse_args()
    try:
        if args.fixture:
            raw = subprocess.run(
                ["git", "--no-replace-objects", "show", f"{PIN}:mission-pilot/call.json"],
                cwd=HERE.parent, capture_output=True, check=True, timeout=15,
            ).stdout
            fixture = canonical(json.loads(raw)["fixture"])
            if hashlib.sha256(fixture.encode("ascii")).hexdigest() != MANIFEST["fixture"]["sha256"]:
                raise ValueError("Pinned fixture digest mismatch")
            print(fixture)
            return

        if args.self_test:
            result = {"task_id": TASK, "distance": 4, "shortest_paths": 4}
        else:
            with args.result.open("rb") as source:
                raw = source.read(1025)
            if len(raw) > 1024:
                raise ValueError("Answer exceeds 1024 bytes")
            result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
            if type(result) is not dict or result.get("task_id") != TASK:
                raise ValueError(f"Expected an answer for {TASK}")
        print(canonical(verify(result, "self-test" if args.self_test else "local")))
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Pilot failed: {error}\n")


if __name__ == "__main__":
    main()
