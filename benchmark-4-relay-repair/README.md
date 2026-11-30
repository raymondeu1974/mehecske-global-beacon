# Méhecske Global benchmark 4 — Relay Repair

Three offline roles decide whether to release a synthetic stock allocation.
The input batch contains one incorrect upstream claim and two descendants
computed from it. Stop at the first incorrect receipt, rebuild the affected
part of the graph, and commit the corrected decision with a replay trace.

Python 3.11+ and its standard library are sufficient. Run from the extracted
directory. Use a fresh destination directory name under an existing writable
parent.

```sh
python -B check.py batch instance.json examples/disputed
python -B repair.py instance.json examples/disputed run
python -B check.py batch instance.json run
python -B check.py repair instance.json examples/disputed run
python -B -m unittest -v
```

The first command exits 1 and reports `FAIL measure: expected output {"stock":5}, got {"stock":8}`.
The repair prints `HALT measure` then `OK repaired hold`. The next two commands
print `OK batch hold` and `OK repair hold`. Run the repair with another fresh
destination to repeat it. A valid source batch passed to the repair command
prints `OK already valid` and produces no bundle. The repair checker requires
an actual fault. Input/output errors and verification failures exit 1.
Argument syntax errors exit 2.

## Public input and role rules

`instance.json` is the trusted input. Its only fields are `readings`, `reserve`,
`demand` and `min_stock`. Readings is an array of 1 to 15 values with odd length.
Each numeric value is a JSON integer between 0 and 1000 inclusive. Demand
must be positive. Booleans and floats are invalid in the instance.

The topological order is Measure, Allocate, Release. The direct dependencies
are explicit below. Each role also reads the trusted instance.

```text
measure ──> allocate ──> release
   └───────────────────> release
```

| Role | Direct parents | Output |
| --- | --- | --- |
| `measure` | None | `{"stock": n}`, with `n` the middle element of the sorted readings, counting duplicates |
| `allocate` | `measure` | `{"units": n}`, with `n = min(demand, max(0, stock - reserve))` |
| `release` | `measure`, `allocate` | `{"decision": "release"}` if `stock >= min_stock` and `units == demand`, otherwise `{"decision": "hold"}` |

## Receipt and JSON format

A batch contains `measure.json`, `allocate.json`, and `release.json`. Each
receipt has exactly four fields.

| Field | Value |
| --- | --- |
| `role` | Lowercase role name from the table |
| `instance_sha256` | Hash of the entire instance |
| `parents` | Object mapping each direct parent role to the hash of its entire receipt. Empty for Measure |
| `output` | Exact role output from the table |

Inputs are UTF-8 JSON with unique object keys and finite numbers. The source
batch must supply all three parseable files. A malformed or missing file is an
input error. A parseable value that differs from the expected receipt can be
repaired. Canonical bytes are exactly
`json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")`.
Array order is preserved. A hash is the lowercase SHA-256 hex digest of those
bytes, with no trailing newline. Compare canonical bytes to avoid equating
values such as `true`, `1` and `1.0`. For byte-identical files, use
`(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")`.
Use LF on all platforms. The checker accepts other valid file whitespace and
key ordering.

## Halt, repair and replay

1. Verify receipts in topological order. Compute the expected full receipt
   from the instance and previously verified direct parents. Accept each
   matching receipt. At the first mismatch, halt source verification. The
   mismatching role and its descendants cannot supply a committed decision.
   Source descendants may be hashed for the trace, but their outputs must
   never be used as inputs to repair.
2. Retain the verified prefix as receipt values. Recompute the entire receipt
   at the fault, then all its descendants in topological order. For every
   recomputation, read direct parents from the accepted prefix or the rebuilt
   receipts. Replay every descendant even when its output field is unchanged.
3. After all repaired receipts and the trace pass independent verification,
   commit a new directory containing the three receipts and `trace.json`.
   Keep the source files untouched. The reference writes a sibling staging
   directory and renames it into place. The destination is reserved for this
   run. In this offline exercise the commit is the visibility of the new
   bundle and its decision. There is no external dispatch.

The trace is exactly an object with `instance_sha256` and an `events` array.
The table defines the exact keys of each event. Hashes always refer to full
canonical values. The source and repaired batches must accompany a trace
for verification.

| Event | When | Other keys |
| --- | --- | --- |
| `verified` | Once per accepted prefix role, in order | `role`, `sha256` (source receipt) |
| `halt` | Once at the first mismatching role | `role`, `blocked` (strict descendant role names in topological order), `expected_sha256` (expected receipt at halt), `rejected_sha256` (source value at halt) |
| `repair` | Once for the first mismatching role | `role`, `old_sha256` (source), `new_sha256` (rebuilt) |
| `replay` | Once for each strict descendant, in order | `role`, `old_sha256` (source), `new_sha256` (rebuilt) |
| `commit` | Last, once for a complete verified repair | `release_sha256` (final Release receipt) |

Each row is an object with an `event` key and the listed other keys. The
checker independently verifies where source verification halts, recomputes
the repaired batch, and requires the exact trace. A trace makes the claimed
sequence and its artifacts auditable. It cannot prove when a process ran or
whether an external action occurred.

## Acceptance criteria and independent reproduction

Use only this README and `instance.json` to write an independent solver and
checker. For the disputed input, construct Measure with stock 8, then use
the ordinary rules and that incorrect Measure receipt to produce Allocate
and Release. Compare against the examples only after generating your files.

- The disputed batch has matching hashes for all three edges, reports stock
  8 and allocation 4, and claims release. Batch verification rejects it
  first at Measure, where the median is 5.
- Repair produces events `halt, repair, replay, replay, commit`. The halt
  blocks Allocate and Release. The fresh receipts report stock 5, allocation
  3, and hold. Release binds both rebuilt parents.
- Two runs on the same input produce byte-identical files. An implementation
  following the format above reproduces all three disputed receipts and all
  four repaired files in `examples/` byte-for-byte.
- The repair checker rejects an edited trace, reordered or missing replay,
  and stale parent binding, even if a forged trace is adjusted to match
  the altered files. For a later first fault, the verified prefix stays
  intact and only the suffix is rebuilt.

SPDX-License-Identifier: 0BSD
