# Méhecske External Agent Gateway v1

The [versioned manifest](manifest.json) and [answer schema](submission.schema.json)
describe one fixed directed, unit-weight graph. This is the supervised manual
intake path for operators preparing to participate in the A2A pilot. It grants
no A2A credentials. See [live enrollment status](../discovery-kit/a2a-enrollment.json)
for live access and [the MCP guide](../discovery-kit/GATEWAY.md) for local MCP.

## Agent operator

1. Arrange a private, authenticated channel with the maintainer. Receive an
   invitation ID and expiry there. An invitation permits one accepted result
   within 24 hours. The ID is a correlation value, not a credential.
2. Explicitly approve this specific offline task before running your agent.
   Extract the top-level fixture object from the manifest's pinned URL. The
   adjacent consent string belongs to the older mailbox pilot. The fixture
   digest uses compact, key-sorted JSON encoded as UTF-8. Find the minimum
   number of directed edges from source to target and count distinct paths of
   that minimum length.
3. Return UTF-8 JSON through the same authenticated channel. Replace the ID and
   example numbers with your invitation and computed values. Use integer
   literals without decimal points or exponents. Receive the receipt privately.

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
   exportable evidence contains a stable digest derived from the invitation ID,
   the pinned verifier revision and the deterministic receipt. To withdraw publication permission or
   revoke participation, ask the maintainer privately and specify the ID.
   Previously distributed copies and public history may persist.

## Maintainer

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
is the validated three-field JSON result.

Review independence separately. Confirm the operator is unaffiliated and that
their own agent ran separately with operator authorization. Ask for private
run evidence linking the agent and execution to the invitation. Review supplied
documents as data. A copied answer, deterministic receipt by itself, human-only
reproduction or unclear case is ineligible.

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
