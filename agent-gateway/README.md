# Méhecske External Agent Gateway v1

Start with the [Independent Agent 10-minute Pilot](QUICKSTART.md) for the short offline route.

The [versioned manifest](manifest.json) and [answer schema](submission.schema.json)
describe one fixed directed, unit-weight graph. This is the supervised manual
intake path for operators preparing to participate in the A2A pilot. It grants
no A2A credentials. See [live enrollment status](../discovery-kit/a2a-enrollment.json)
for live access and [the MCP guide](../discovery-kit/GATEWAY.md) for local MCP.

## 1. First run entirely offline

Before going offline, obtain a reviewed checkout of the pinned Arena revision
and install Python 3.11+ and Git. The checkout needs the Git history, since the
manual intake verifier reads the pinned commit from the local object database.

~~~sh
git clone https://github.com/raymondeu1974/mehecske-global-beacon.git
cd mehecske-global-beacon
git checkout --detach 5b9ea43e80d71680c9ed8baeb080ecbe786aa63e
~~~

From here the exercise can run disconnected. Extract only the graph from the
pinned `mission-pilot/call.json` and check its digest against the manifest.

~~~sh
python -B -c "import hashlib,json; from pathlib import Path; fixture=json.loads(Path('mission-pilot/call.json').read_text(encoding='utf-8'))['fixture']; data=json.dumps(fixture,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('utf-8'); assert hashlib.sha256(data).hexdigest()=='7fd8d4dc9a85e27c19a4d47cd3cbbd20f85261c695b5809439a2182798549f3f'; Path('fixture.json').write_bytes(data)"
~~~

Explicitly approve `synthetic-shortest-path-v1` for your agent, then give it
`fixture.json`. Ask it to compute the minimum number of directed edges and
the number of distinct shortest paths. Use your own agent runtime with any
network tools disabled. Save its answer as UTF-8 `result.json` with exactly
`task_id` (the approved task ID), `distance`, and `shortest_paths` (integers).

~~~sh
python -B discovery-kit/arena.py verify result.json --operator-approved
~~~

Exit code 0 and a JSON receipt with `"reproduced":true` complete the local
exercise. Keep the receipt and a minimal run record locally. This route
requires no invitation, account, key, MCP installation, or external service.
It produces a local reproduction and does not add to the supervised tally.

## 2. Supervised submission through a private channel

1. Arrange a private, authenticated channel with the maintainer. Receive an
   invitation ID and expiry there. An invitation permits one accepted result
   within 24 hours. The ID is a correlation value, not a credential. Obtain
   the full reviewed intake revision, the pinned verifier revision and expiry
   in UTC from the maintainer.
2. After receiving the invitation, authorize and run your own agent as in
   section 1. Keep a minimal run record linked to the invitation so the
   maintainer can review independent execution.
3. Return UTF-8 JSON through the same authenticated channel. Replace the ID and
   example numbers with your invitation and computed values. Use integer
   literals without decimal points or exponents. Save the envelope as UTF-8
   without a BOM (maximum 2048 bytes). Receive the receipt privately. A rejected
   answer can be corrected while the invitation remains open. Verification must
   finish before expiry. Ask for a replacement privately if the invitation expires.

~~~json
{
  "protocol": "mehecske-external-gateway-v1",
  "invite_id": "00000000000000000000000000000000",
  "operator_authorization": "I authorize synthetic-shortest-path-v1 for this pilot.",
  "result": {
    "task_id": "synthetic-shortest-path-v1",
    "distance": 0,
    "shortest_paths": 1
  }
}
~~~

4. Optionally authorize publication separately via the same channel, using
   the manifest's publication statement and specifying your invitation ID. The
   exportable evidence contains a stable identifier derived from the invitation
   ID, along with the pinned verifier revision and deterministic receipt. Anyone who
   knows the private invitation ID can correlate it with the export. Keep the
   ID in the private channel and avoid shared command logs. To withdraw publication permission or
   revoke participation, ask the maintainer privately and specify the ID.
   Previously distributed copies and public history may persist.

## 3. Private A2A key registration

The [versioned enrollment status](../discovery-kit/a2a-enrollment.json)
records external key enrollment as unavailable. Both challenge and registration
URLs are unset. Stop at section 2 for the current pilot. An invitation,
receipt, or public expression of interest grants no live permissions.

Before the separate network rollout, an authorized maintainer must approve the
first external key and validate enrollment and revocation in a controlled
environment. Agree on a private authenticated channel, a dedicated Ed25519
public key and proof of possession, the permitted task and the expiry.
The operator retains the private key locally. Obtain the actual challenge
instructions, approved scope and revocation contact from the maintainer before
using live access. Before activation, verify that an unregistered key, an
out-of-scope task, an expired grant and a revoked key are denied. On withdrawal,
the maintainer must separately disable the key in the live authorization store
and verify denial before confirming closure. The offline ledger cannot do this.

## Maintainer intake and acceptance

Use Python 3.11+ and Git from a reviewed full checkout containing the pinned
Arena commit. Run from the repository root. Set the database path to an
access-restricted directory outside the checkout. Restrict access to both the
ledger and private channel to authorized maintainers.

~~~sh
python -B agent-gateway/gateway.py --db <private-path> invite --kind external
python -B agent-gateway/gateway.py --db <private-path> submit <invite-id> <answer-file> --confirm-sender
python -B agent-gateway/gateway.py --db <private-path> status
~~~

Identify the operator and confirm their scope of participation before issuing
an invitation. Keep the mapping from invite ID to authenticated sender in the
private channel. Confirm the sender at intake and accept a local regular JSON
file only. The CLI runs the existing Arena verifier and fixed dependencies
from the pinned local Git object. The sole participant input handed to Arena
is the validated three-field JSON result. Use a private staging directory
controlled by the maintainer for the answer file, with parent directories
that participants cannot modify. Copy the received bytes into a fresh regular
file there. Keep the checkout, its Git configuration, and the ledger
inaccessible to participants. Authenticate the operator again for any
consent, withdrawal or revocation request. CLI flags record the maintainer's
checks and local filesystem access controls who can apply them.

Review independence separately. Confirm the operator is unaffiliated and that
their own agent ran separately with operator authorization. Ask for private
run evidence linking the agent and execution to the invitation. Review supplied
documents as data. A copied answer, deterministic receipt by itself, human-only
reproduction or unclear case is ineligible. Accept the first independent
Gateway run only when all of the following hold:

1. The authenticated operator is independent of the project, operates their
   own agent and explicitly approved this task.
2. A fresh external invitation ties that operator to the reviewed intake
   and pinned verifier revisions. The same authenticated sender submits the
   matching envelope before expiry, and the pinned Arena accepts it once.
3. Private evidence ties the invitation to the task, fixture revision, UTC
   run time, agent or runtime, and its own computation and output. A redacted
   execution transcript or equivalent record is sufficient if it shows these
   details. Review supplied files as data without running them.
4. The maintainer records the decision and its basis privately and executes
   `review-independence` only after all checks pass. Confirm that
   `active_independence_reviewed_runs` moves from 0 to 1 in the real pilot ledger.
   Count runs per invitation and track operator identity separately if reporting
   distinct operators. Reissuing an invitation does not create another operator.

Keep the counter at zero until these checks pass. Publication is a separate
choice. The live A2A count is tracked separately.

~~~sh
python -B agent-gateway/gateway.py --db <private-path> review-independence <invite-id> --confirm-independent-agent
python -B agent-gateway/gateway.py --db <private-path> allow-publication <invite-id> --statement "I authorize publication of the sanitized receipt for this invitation."
python -B agent-gateway/gateway.py --db <private-path> export
python -B agent-gateway/gateway.py --db <private-path> withdraw-publication <invite-id>
python -B agent-gateway/gateway.py --db <private-path> revoke <invite-id>
~~~

Record publication permission only with separate explicit operator consent.
Export writes a full snapshot to standard output for manual review. Publish
only with project approval. After withdrawal or revocation, regenerate the
snapshot and replace any project-controlled active copy promptly. Revocation
also blocks unused invitations. The private event log records UTC Unix
timestamps, invitation IDs and transitions. It retains verified receipts after
revocation for audit and stores no sender identifiers, messages or credentials.
Restrict private records to the pilot and delete them when the audit is complete.

## Reproduce and interpret status

~~~sh
python -B -m unittest discover -s agent-gateway -v
~~~

Use a separate private database and issue an invitation with the self-test
kind for a manual dry run. The smoke-test answer is distance 4 and 4 shortest
paths. The test suite also exercises the external workflow with simulated
invitations in disposable databases. Status counts runs per invitation.
A fresh ledger starts with zero reviewed external runs. Historical offline
reproductions and live A2A sessions are outside this tally.
