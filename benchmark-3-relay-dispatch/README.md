# Méhecske Global benchmark 3 — Relay Dispatch

Three agents choose a single cargo dispatch. Survey chooses a path for every
gate. Load uses those routes to choose the best cargo per gate. Dispatch uses
the resulting plans and its gate closures to choose where to send the cargo.
Each role can run in a separate process. An independent verifier can locate
the first unsupported claim even when someone recomputes every affected hash.

## Quickstart

Use Python 3.11+ from this directory. On Windows use `py` if `python` is
unavailable. No downloads or third-party modules are needed.

```text
python solve.py instance.json run --role survey
python solve.py instance.json run --role load
python solve.py instance.json run --role dispatch
python check.py instance.json run
python -m unittest -v
```

`python solve.py instance.json run` also produces the three receipts in one
process. The successful verifier prints:

```text
OK dispatch {"optimal_gates":["A","B"],"selected":"A"}
```

## Public contract

The instance is a trusted, fixed public input. For independent implementations
and small variants, use unique JSON keys, exactly the fields shown in
`instance.json`, ASCII alphanumeric identifiers, and nonnegative integers for
capacity and deadlines. Legs, weights and priorities are positive integers.
Each route has at least one leg. A path ID is unique within its gate, all paths to
a gate have the same capacity, cargo IDs are unique, and closures name existing
gates at most once. Use at most 12 cargo items to keep exhaustive search small.
Identifier ordering is lexicographic and case-sensitive.

1. **Survey** reads `routes` from the instance. Sum the leg times for each
   path to obtain its ETA. For each gate choose the lowest ETA, breaking
   ties by path ID. Emit one row per gate, sorted by gate ID, with
   `gate`, `path`, `eta`, and `capacity`.
2. **Load** reads `cargo` and the Survey receipt's output. For each
   surveyed gate consider all nonempty subsets. Each item's deadline must
   be at least the ETA and the total weight must be within capacity.
   Maximize total priority, then minimize total weight, then choose the
   lexicographically smallest sorted list of cargo IDs. Emit one row per
   feasible gate, sorted by gate ID, with `gate`, `eta`, `items` (the
   sorted cargo IDs), `weight`, and `score` (total priority). Omit a gate
   if it has no feasible nonempty subset.
3. **Dispatch** reads `closed_gates` and the Load receipt's output.
   Exclude plans for closed gates. Maximize score, then minimize ETA.
   Emit an object with `optimal_gates` (every tied gate, sorted by ID)
   and `selected` (the first ID in that list). Emit an empty list and
   JSON null respectively if no open gate has a plan.

All three roles read the instance to bind their receipts to the same input.
The earlier path with the same capacity can carry every load the later path
can, so Survey can emit one path per gate without discarding a better
dispatch. In this fixture Survey resolves a path tie at A; Load rejects the
tools at A and B because their ETA is 5 and the deadline is 4; Dispatch
excludes C even though its score is 17. A and B each score 11 at ETA 5.

## Receipt format

Each role writes `<role>.json`, where the role is `survey`, `load`, or
`dispatch`. A receipt has exactly these fields:

| Field | Value |
| --- | --- |
| `role` | The role's lowercase name |
| `instance_sha256` | Lowercase SHA-256 hex digest of the canonical instance |
| `parent_sha256` | Lowercase SHA-256 hex digest of the entire canonical previous receipt, or JSON null for Survey |
| `output` | The role output defined above |

Canonical JSON is ASCII JSON with object keys sorted recursively and
no insignificant whitespace. Preserve array order. The Python spelling
is `json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.
Hash those ASCII bytes with no trailing newline. Receipt files themselves
use two-space indentation, sorted keys and a final LF for byte reproduction.
Hashes identify the inputs and chain the claims. Correctness comes from the
verifier independently recomputing each role from public data and the verified
parent. `check.py` does not import the reference solvers.

## Dispute and resolution

```text
python check.py instance.json examples/valid
python check.py instance.json examples/disputed
FAIL survey: gate B, eta: expected 5, got 4
```

The disputed chain claims that B's bridge takes 4. Its Load receipt then
includes the tools at B, increasing B's score from 11 to 13, and its Dispatch
receipt selects B alone. Both descendant receipts were regenerated from the
bad claim, so every parent link still matches. The bridge legs in the public
instance are 2 and 3, giving 5. This identifies Survey as the first stage to
correct. Regenerate Survey, Load, and Dispatch in that order in a fresh
directory using the quickstart. The repaired decision selects A and records
both A and B as optimal. To audit only a prefix, add `--through survey` or
`--through load` to the checker command. Verification exits 0 on acceptance
and 1 on disagreement.

SPDX-License-Identifier: 0BSD
