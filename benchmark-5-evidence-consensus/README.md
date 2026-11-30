# Evidence Consensus

MÃ©hecske Global offline benchmark 5 Â· format `evidence-consensus-v1` Â· 0BSD

Three isolated synthetic roles submit competing totals for a sealed inventory ledger. An adjudicator checks each submission against the complete list of required ledger slots and the authoritative values available for those slots. The benchmark tests whether the adjudicator can justify a decision even when reports share the same error or the ledger is incomplete. It runs locally with Python 3.11+ and the standard library.

## Run

From a writable copy of this directory:

```text
python -B run.py cases/majority.json majority.json
python -B check.py cases/majority.json majority.json
python -B run.py cases/hold.json hold.json
python -B check.py cases/hold.json hold.json
python -B check.py cases/majority.json examples/majority.bad.json
python -B -m unittest -v
python -B reproduce.py
```

The checker prints `OK` and exits 0 for exact matches, including a correct abstention, and prints `ERROR: â€¦` to stderr and exits 1 for invalid input or an invalid receipt. The runner exits 0 on success and 1 on invalid input or I/O errors. It validates and computes the receipt before writing the destination. Choose a destination distinct from the input. Examples in `examples/` include both valid receipts and a self-consistently hashed but false majority receipt.

## Input contract

The case file is the complete input for reproduction. Required ledger slots and the available ledger values are supplied by the benchmark as trusted input. Role reports are untrusted. The three roles stand in for separate workers with independent local views, represented by fixed submissions. Each submission is evaluated independently.

All input is UTF-8 JSON without BOM. Reject duplicate object keys anywhere, non-integer numeric forms, and malformed JSON. Objects have exactly the following fields. Identifiers match ASCII `[a-z][a-z0-9_-]{0,31}` in full. Integers are JSON integers between -1000000 and 1000000 inclusive. Arrays are ordered unless the algorithm specifies otherwise.

- Root has `schema` (literal `evidence-consensus-v1`), `case` (identifier), `required` (1â€“20 distinct identifiers), `ledger` (object mapping any subset of required identifiers to integers), and `reports` (exactly three objects with distinct role identifiers).
- Report has `role` (identifier), `claim` (integer), and `evidence` (0â€“40 rows). Each row has `id` (identifier) and `value` (integer). An unknown or repeated evidence ID is valid input and grounds for rejecting the report.
- In the public fixtures, `counter` reports from a manual tally, `planner` from a planning snapshot, and `reconciler` from a reconciliation worksheet. Role names confer no authority.

## Reference algorithm and byte format

Canonical bytes C(x) are UTF-8 of compact JSON with object keys sorted lexicographically (Python equivalent `json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`), followed by exactly one LF. H(x) is the lowercase hexadecimal SHA-256 of C(x), including LF. All output strings are ASCII. For the input hash, canonicalize the original parsed case as supplied, preserving array order.

1. Process reports in ascending role order. For each report use the first matching rule below. A report is accepted exactly when the reason is `verified`; all other reasons reject it.

   | Rule | Reason |
   | --- | --- |
   | Evidence repeats an ID | `duplicate_evidence` |
   | Evidence includes an ID outside required | `unknown_slot` |
   | A cited value differs from the available ledger value for that ID | `value_mismatch` |
   | A required ID is absent from the ledger | `ledger_incomplete` |
   | Evidence omits a required ID | `missing_evidence` |
   | Claim differs from the sum of cited values | `claim_mismatch` |
   | Otherwise | `verified` |

2. Append one event per report with keys `event` (literal `assess`), `role`, `claim`, `status` (`accept` or `reject`), and `reason`. Collect accepted roles in processing order. If any report is accepted, decision is `accept` and value is its claim. All accepted claims necessarily agree. Otherwise decision is `abstain` and value is JSON null. Append the last trace event with keys `event` (literal `decide`), `decision`, `value`, and `support` (array of accepted role identifiers).
3. Construct the receipt object with exactly `schema` and `case` copied from the case, `input_sha256` equal to H(case object), `decision`, `value`, `support`, and `trace` (the four events). Compute H of this object and add the result as `receipt_sha256`. Write C(receipt including the hash). The trace and all decision fields are thus covered by the receipt hash. The hash provides integrity against accidental changes. Semantic verification requires the trusted case and recomputation.
4. A checker verifies the input contract, derives the receipt and compares the submitted file as raw bytes against the canonical result. Extra keys, alternative whitespace or line endings, and any false trace or decision fail the comparison.

## Expected outcomes

| Case | Claims by counter / planner / reconciler | Decision |
| --- | --- | --- |
| `majority` | 9 / 9 / 6 | Accept 6, supported only by reconciler. The shared stale value 6 for slot b conflicts with the ledger value 3. |
| `hold` | 9 / 9 / 6 | Abstain. The ledger lacks slot b, so even a complete-looking submission cannot prove the total. |

For a README-only reproduction, use this README and the two files in `cases/` as the entire input to your own implementation. Compare your outputs byte-for-byte against `examples/majority.ok.json` and `examples/hold.ok.json` after implementing. Also require your checker to reject `examples/majority.bad.json` even though its receipt hash is correct. The bundled `reproduce.py` demonstrates isolation by running the standalone, separately implemented checker in a temporary directory without `run.py` or any project module. That local cross-check is distinct from a future third-party reproduction.
