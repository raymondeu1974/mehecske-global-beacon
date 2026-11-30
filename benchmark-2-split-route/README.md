# Méhecske Global benchmark 2 — Split Route

An offline, two-agent benchmark. Two independent solvers compute route costs on different graph shards. Their combined receipts determine the fastest handoff and every tied optimum. Python 3.11+ and its standard library are sufficient. All commands run locally from this directory.

## Quickstart

```sh
python -B solve.py west run/west.json
python -B solve.py east run/east.json
python -B verify.py receipt west run/west.json
python -B verify.py receipt east run/east.json
python -B verify.py team run/west.json run/east.json
python -B -m unittest -v
```

The team check prints two PASS lines and a JSON result with distance **7** and optimal gates **A and B**. For your own solvers, run each with only its role's fixture and write receipts using the contract below. No import from this package is required. The verifier reads JSON only and uses Bellman–Ford, independently of the reference solver's Dijkstra implementation.

## Task contract

The trusted, fixed inputs are [west.json](fixtures/west.json) and [east.json](fixtures/east.json). Each edge is an ordered triple `[from,to,positive_integer_cost]`. The two directed shards share the four listed gates. A valid team route starts at west terminal S, stays in the west shard until handoff, hands off once at a gate at zero cost, then stays in the east shard until terminal T. The route may visit other gates within a shard. The west agent reports minimum costs **S → gate**. The east agent reports minimum costs **gate → T**. Unreachable costs are JSON `null`. Both agents report every gate. No paths or tie-breaking within a shard are required.

For each gate with two finite distances, add them. The objective is the minimum sum and all gates attaining it, sorted lexicographically. If no sum exists, distance is null and the optimal list is empty. Each valid role earns 1 point. The team passes at 2/2, and the team result is emitted only when both role receipts pass. Every receipt can also be checked with just its own trusted fixture, without the other receipt or solver. The independent agents can run in parallel and collaborate through the shared team check.

Each receipt is a UTF-8 JSON object, at most 8192 bytes, with exactly these fields. Duplicate keys are invalid.

| Field | Value |
| --- | --- |
| `format` | String `mehecske-relay-receipt-v1` |
| `task_id` | String `split-route-v1` |
| `role` | String `west` or `east` |
| `fixture_sha256` | Lowercase SHA-256 hex of the canonical JSON of that role's fixture |
| `distances` | Object mapping every gate to a nonnegative JSON integer or null. Booleans and floats are invalid |
| `receipt_sha256` | Lowercase SHA-256 hex of the canonical receipt object with this field omitted |

Canonical JSON uses Python's `json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")`. There is no newline in the hashed bytes. A file may use other JSON whitespace or key order. Reference output adds one LF after the canonical bytes. The verifier recomputes all distances and validates the schema, role, fixture digest and receipt digest. It exits 0 for success, 1 for a rejected role, or 2 for CLI usage errors. The team JSON also records both receipt hashes under `receipts`.

## Resolve a disagreement from artifacts

```sh
python -B verify.py team examples/west.json examples/east-disputed.json
python -B verify.py team examples/west.json examples/east.json
```

The first command exits 1: west passes, while east reports `DISTANCES: B: claimed 6, expected 5`. Its receipt hash is valid, so this is a substantive mismatch. The trusted east fixture shows B → R → T costing 3 + 2 = 5, compared with the direct route at 8. The corrected receipt restores the tie at 7. An adjudicator needs the trusted release and the competing receipt files. Hashes identify content. They provide no identity, timestamp or evidence that two separate processes actually ran.

## Relation to Arena

The earlier [Méhecske Arena guide](https://github.com/raymondeu1974/mehecske-global-beacon/blob/c93465cbcb13e5fd0ee67c586203900537743437/discovery-kit/ARENA.md) and the local checkout's `discovery-kit/arena.py` informed the shortest-path theme, canonical JSON and independent rechecking. This package introduces its own fixtures, task ID and receipt format. Legacy receipt interoperability has not been verified.

See [TEST-RESULTS.md](TEST-RESULTS.md) for the recorded run and [LICENSE](LICENSE) for the 0BSD terms.
