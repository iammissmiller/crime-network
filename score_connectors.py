"""Compare global betweenness with coverage of two dense call groups."""

import argparse
import csv
from collections import Counter, deque
from pathlib import Path


def load_graph(directory):
    with (directory / "people.csv").open(newline="", encoding="utf-8") as f:
        people = {row["phone"]: row["person_id"] for row in csv.DictReader(f)}
    weights = Counter()
    with (directory / "calls.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pair = tuple(sorted((people[row["caller_phone"]], people[row["callee_phone"]])))
            weights[pair] += 1
    graph = {person: set() for person in people.values()}
    for left, right in weights:
        graph[left].add(right)
        graph[right].add(left)
    return graph, weights


def find_dense_groups(graph, weights):
    """Find dense components in the subgraph of repeatedly contacting pairs."""
    minimum_calls = max(3, sum(weights.values()) // 1250)
    strong = {person: set() for person in graph}
    for (left, right), count in weights.items():
        if count >= minimum_calls:
            strong[left].add(right)
            strong[right].add(left)

    unseen = set(strong)
    groups = []
    while unseen:
        start = min(unseen)
        group = {start}
        pending = [start]
        while pending:
            for person in strong[pending.pop()] - group:
                group.add(person)
                pending.append(person)
        unseen.difference_update(group)
        possible = len(group) * (len(group) - 1) // 2
        observed = sum(len(strong[person]) for person in group) // 2
        if len(group) >= 5 and observed / possible >= 0.75:
            groups.append(group)
    return groups


def group_coverage(person, graph, groups):
    """Score the smaller fraction of members reached across the two best groups."""
    coverage = []
    for group in groups:
        if person in group:
            continue
        contacts = sorted(graph[person] & group)
        if len(contacts) >= 2:
            coverage.append((len(contacts) / len(group), contacts))
    coverage.sort(reverse=True)
    best = coverage[:2]
    return (best[1][0] if len(best) == 2 else 0.0), best


def betweenness(graph):
    """Unweighted Brandes betweenness on the undirected person-to-person graph."""
    adjacency = {person: sorted(neighbors) for person, neighbors in graph.items()}
    scores = dict.fromkeys(graph, 0.0)
    for source in graph:
        predecessors = {source: []}
        distance = {source: 0}
        paths = {source: 1}
        pending = deque([source])
        order = []
        while pending:
            node = pending.popleft()
            order.append(node)
            for neighbor in adjacency[node]:
                if neighbor not in distance:
                    distance[neighbor] = distance[node] + 1
                    predecessors[neighbor] = []
                    paths[neighbor] = 0
                    pending.append(neighbor)
                if distance[neighbor] == distance[node] + 1:
                    paths[neighbor] += paths[node]
                    predecessors[neighbor].append(node)
        dependencies = dict.fromkeys(order, 0.0)
        for node in reversed(order):
            for parent in predecessors[node]:
                dependencies[parent] += paths[parent] / paths[node] * (1 + dependencies[node])
            if node != source:
                scores[node] += dependencies[node] / 2
    return scores


def score(directory):
    graph, weights = load_graph(directory)
    groups = find_dense_groups(graph, weights)
    coverage = {person: group_coverage(person, graph, groups) for person in graph}
    return coverage, betweenness(graph), groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=Path(__file__).parent / "data")
    args = parser.parse_args()
    coverage, global_scores, groups = score(args.data)
    print(f"Dense groups found: {len(groups)}")
    print("Top people by two-group coverage (contact IDs in each group)")
    for person in sorted(coverage, key=lambda p: (-coverage[p][0], p))[:10]:
        value, evidence = coverage[person]
        if value > 0:
            print(person, f"{value:.3f}", *(f"{ratio:.0%}: {', '.join(ids)}" for ratio, ids in evidence))
    print("Top people by unweighted betweenness")
    for person in sorted(global_scores, key=lambda p: (-global_scores[p], p))[:10]:
        print(person, f"{global_scores[person]:.1f}")


if __name__ == "__main__":
    main()
