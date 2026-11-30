"""Reference agent. Each invocation reads only its own graph shard."""
import argparse
from heapq import heappop, heappush

from protocol import FORMAT, ROOT, ROLES, TASK, digest, read, seal, write


def solve(shard):
    outgoing = {}
    for start, end, weight in shard["edges"]:
        if shard["role"] == "east":
            start, end = end, start
        outgoing.setdefault(start, []).append((end, weight))
    terminal = shard["terminal"]
    queue = [(0, terminal)]
    settled = {}
    while queue:
        cost, node = heappop(queue)
        if node in settled:
            continue
        settled[node] = cost
        for end, weight in outgoing.get(node, []):
            if end not in settled:
                heappush(queue, (cost + weight, end))
    return {gate: settled.get(gate) for gate in shard["gates"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=ROLES)
    parser.add_argument("output")
    args = parser.parse_args()
    shard = read(ROOT / "fixtures" / f"{args.role}.json")
    write(args.output, seal({
        "format": FORMAT, "task_id": TASK, "role": args.role,
        "fixture_sha256": digest(shard), "distances": solve(shard),
    }))


if __name__ == "__main__":
    main()
