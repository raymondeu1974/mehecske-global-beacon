"""Rebuild the examples using only the standalone checker and case files."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parent


def invoke(directory, *arguments):
    return subprocess.run([sys.executable, "-I", "-B", "check.py", *arguments],
                          cwd=directory, capture_output=True, check=False)


def need(condition, message):
    if not condition:
        raise SystemExit(message)


@contextmanager
def scratch(parent):
    directory = Path(parent) / f".evidence-consensus-{uuid4().hex}"
    directory.mkdir()
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def main():
    with scratch(Path.cwd()) as directory:
        shutil.copyfile(ROOT / "check.py", directory / "check.py")
        for name in ("majority", "hold"):
            case = f"{name}.case.json"
            shutil.copyfile(ROOT / "cases" / f"{name}.json", directory / case)
            result = invoke(directory, case, "--derive")
            fixture = (ROOT / "examples" / f"{name}.ok.json").read_bytes()
            need(result.returncode == 0 and result.stdout == fixture,
                 f"{name}: independent output differs: {result.stderr!r}")
            (directory / f"{name}.json").write_bytes(fixture)
            result = invoke(directory, case, f"{name}.json")
            need(result.returncode == 0 and result.stdout in (b"OK\n", b"OK\r\n"),
                 f"{name}: checker failed: {result.stderr!r}")
            print(f"OK {name}: byte-identical")
        forged = ROOT / "examples" / "majority.bad.json"
        receipt = json.loads(forged.read_bytes())
        claimed_hash = receipt.pop("receipt_sha256")
        serialized = json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n"
        need(hashlib.sha256(serialized.encode("utf-8")).hexdigest() == claimed_hash,
             "negative example must have a valid checksum")
        shutil.copyfile(forged, directory / "bad.json")
        result = invoke(directory, "majority.case.json", "bad.json")
        need(result.returncode == 1 and result.stderr.startswith(b"ERROR:"),
             "checker did not reject the false majority")
        print("OK majority.bad: rejected despite a valid receipt hash")


if __name__ == "__main__":
    main()
