"""Shared JSON encoding and file I/O. No solver or validation logic."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORMAT = "mehecske-relay-receipt-v1"
TASK = "split-route-v1"
ROLES = ("west", "east")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read(path):
    with Path(path).open("rb") as stream:
        data = stream.read(8193)
    if len(data) > 8192:
        raise ValueError("JSON file exceeds 8192 bytes")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(value) + b"\n")


def seal(body):
    return {**body, "receipt_sha256": digest(body)}
