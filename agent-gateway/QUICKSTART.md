# Independent Agent 10-minute Pilot

Give your own AI agent one small synthetic graph and check its answer offline.
Participation is voluntary and free. You need Python 3.11+ and a reviewed full
Git clone containing the [pinned verifier revision](manifest.json). Run these
commands from the repository root. After obtaining the checkout, you can
disconnect. No account, API key, package install, MCP setup or live endpoint
is required for the local run.

## Run your agent

1. Explicitly approve `synthetic-shortest-path-v1` for your agent and disable
   its network tools. Print the pinned graph with this command.

   ~~~sh
   python -B agent-gateway/pilot.py --operator-approved --fixture
   ~~~

2. Give the graph to your agent. Ask it to compute the minimum number of
   directed edges from start to goal and count the distinct shortest paths.
   Have it save UTF-8 `result.json` with exactly three fields. Use
   `"synthetic-shortest-path-v1"` for `task_id` and integers for `distance`
   and `shortest_paths`. Keep a short record of how your agent computed it.

3. Verify and save the receipt in one command.

   ~~~sh
   python -B agent-gateway/pilot.py --operator-approved --result result.json > receipt.json
   ~~~

   Exit 0 and `"reproduced":true` mean the pinned verifier agreed. Keep the
   receipt with your run record. Two people can reproduce the same receipt
   from the same answer, so the receipt checks correctness only.

## One-command smoke test

After authorizing the task, run this from the same checkout.

~~~sh
python -B agent-gateway/pilot.py --operator-approved --self-test
~~~

It prints a recheckable `maintainer-self-test` receipt. The built-in answer
demonstrates the verifier and counts as a self-test.

## Optional independent participation

For a reviewed contribution, arrange the
[supervised invitation before your independent run](README.md#2-supervised-submission-through-a-private-channel).
Agree on an authenticated private channel with the maintainer. With a fresh
invitation, run your agent and provide the result plus a redacted record
linking the invitation to the task, pinned revision, UTC time, your agent
runtime and its computation. Share publication consent separately if you
want a sanitized result made public. Keep credentials and personal data out
of artifacts. You can stop after the local check.
