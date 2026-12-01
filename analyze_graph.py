"""Analyze the fictional graph and optionally score predictions against its answer key."""

import argparse
import csv
import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from getpass import getpass
from os import getenv
from pathlib import Path

from score_connectors import betweenness, find_dense_groups, group_coverage


CALLS = """
MATCH (a:Person)-[:OWNS]->(:Phone)-[c:CALLED]->(:Phone)<-[:OWNS]-(b:Person)
WHERE a <> b
WITH CASE WHEN a.person_id < b.person_id THEN a.person_id ELSE b.person_id END AS left_id,
     CASE WHEN a.person_id < b.person_id THEN b.person_id ELSE a.person_id END AS right_id, c
RETURN left_id, right_id, count(c) AS call_count,
       collect({id: c.source_record_id, time: toString(c.timestamp)}) AS evidence
"""
TRANSFERS = """
MATCH (a:Account)-[t:TRANSFERRED]->(b:Account)
RETURN a.number AS sender, b.number AS receiver, t.source_record_id AS id,
       toString(t.timestamp) AS time, t.amount_inr AS amount
"""
BURST_WINDOW = timedelta(minutes=30)
CYCLE_WINDOW = timedelta(hours=1)
BURST_MIN_CALLS = 40
CYCLE_MIN_AMOUNT = 40_000
TOP_K = 10


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def read_graph(uri, user, database):
    from neo4j import GraphDatabase

    def read(tx):
        people = [r["id"] for r in tx.run("MATCH (p:Person) RETURN p.person_id AS id")]
        return people, tx.run(CALLS).data(), tx.run(TRANSFERS).data()

    password = getenv("NEO4J_PASSWORD") or getpass("Neo4j password: ")
    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        with driver.session(database=database) as session:
            people, calls, transfers = session.execute_read(read)
    if not people or not calls or not transfers:
        raise ValueError("Load the Stage 4 registry and events before running Stage 5.")
    return people, calls, transfers


def read_fixture(directory):
    phones = {r["phone"]: r["person_id"] for r in read_csv(directory / "people.csv")}
    pairs = defaultdict(list)
    for row in read_csv(directory / "calls.csv"):
        pair = tuple(sorted((phones[row["caller_phone"]], phones[row["callee_phone"]])))
        pairs[pair].append({"id": row["call_id"], "time": row["timestamp"]})
    calls = [
        {"left_id": a, "right_id": b, "evidence": evidence, "call_count": len(evidence)}
        for (a, b), evidence in pairs.items()
    ]
    transfers = [
        {"sender": r["from_account"], "receiver": r["to_account"], "id": r["transaction_id"],
         "time": r["timestamp"], "amount": int(r["amount_inr"])}
        for r in read_csv(directory / "transactions.csv")
    ]
    return list(phones.values()), calls, transfers


def pagerank(graph, damping=0.85):
    """Unweighted PageRank on the undirected contact graph."""
    size = len(graph)
    rank = dict.fromkeys(graph, 1 / size)
    for _ in range(200):
        base = (1 - damping + damping * sum(rank[p] for p in graph if not graph[p])) / size
        updated = {
            p: base + damping * sum(rank[n] / len(graph[n]) for n in sorted(neighbors))
            for p, neighbors in graph.items()
        }
        if sum(abs(updated[p] - rank[p]) for p in graph) < 1e-10:
            return updated
        rank = updated
    raise RuntimeError("PageRank did not converge")


def ranking(scores):
    return [
        {"person_id": person, "score": scores[person]}
        for person in sorted(scores, key=lambda p: (-scores[p], p))
    ]


def detect_bursts(groups, pairs, incidents):
    """Find rolling peaks and separately count the window before each incident."""
    peaks, anchored = [], []
    for group in groups:
        events = sorted(
            (datetime.fromisoformat(call["time"]), call["id"])
            for (a, b), evidence in pairs.items() if a in group and b in group
            for call in evidence
        )
        if not events:
            continue
        times = [time for time, _ in events]

        def flag(lo, hi, start, end, **extra):
            return {
                "group": sorted(group), "start": start.isoformat(), "end": end.isoformat(),
                "call_count": hi - lo, "source_file": "calls.csv",
                "call_ids": [call_id for _, call_id in events[lo:hi]], **extra,
            }

        candidates = []
        for lo, start in enumerate(times):
            hi = bisect_left(times, start + BURST_WINDOW, lo)
            if hi - lo >= BURST_MIN_CALLS:
                candidates.append((lo, hi))
        # Report a single peak for overlapping half-hour windows.
        selected = []
        for lo, hi in sorted(candidates, key=lambda span: (span[0] - span[1], span[0])):
            start, end = times[lo], times[lo] + BURST_WINDOW
            if any(start < old_end and old_start < end for old_start, old_end in selected):
                continue
            selected.append((start, end))
            peaks.append(flag(lo, hi, start, end))

        for incident in incidents:
            end = datetime.fromisoformat(incident["timestamp"])
            start = end - BURST_WINDOW
            lo, hi = bisect_left(times, start), bisect_left(times, end)
            if hi - lo >= BURST_MIN_CALLS:
                anchored.append(flag(lo, hi, start, end, incident_id=incident["incident_id"]))
    return peaks, anchored


def detect_cycles(transfers):
    """Find time-ordered three-account cycles with a span of at most one hour."""
    by_sender = defaultdict(list)
    for row in transfers:
        by_sender[row["sender"]].append((datetime.fromisoformat(row["time"]), row["id"], row))
    for rows in by_sender.values():
        rows.sort()
    times = {sender: [row[0] for row in rows] for sender, rows in by_sender.items()}

    def outgoing(sender, after, deadline):
        ticks = times.get(sender, [])
        return by_sender.get(sender, [])[bisect_right(ticks, after):bisect_right(ticks, deadline)]

    cycles = []
    for sender, rows in by_sender.items():
        for start, _, first in rows:
            second_account = first["receiver"]
            deadline = start + CYCLE_WINDOW
            for middle, _, second in outgoing(second_account, start, deadline):
                third_account = second["receiver"]
                if third_account in (sender, second_account):
                    continue
                for end, _, third in outgoing(third_account, middle, deadline):
                    if third["receiver"] != sender:
                        continue
                    ordered = (first, second, third)
                    cycles.append({
                        "accounts": [sender, second_account, third_account, sender],
                        "transaction_ids": [r["id"] for r in ordered],
                        "amounts_inr": [r["amount"] for r in ordered],
                        "span_seconds": int((end - start).total_seconds()),
                        "source_file": "transactions.csv",
                    })
    return sorted(cycles, key=lambda row: row["transaction_ids"])


def analyze(people, calls, transfers, incidents):
    graph = {p: set() for p in sorted(people)}
    weights, evidence = {}, {}
    for row in calls:
        a, b = row["left_id"], row["right_id"]
        graph[a].add(b)
        graph[b].add(a)
        weights[a, b] = row["call_count"]
        evidence[a, b] = row["evidence"]

    groups = find_dense_groups(graph, weights)
    coverage = {p: group_coverage(p, graph, groups) for p in graph}
    group_ranking = ranking({p: value for p, (value, _) in coverage.items() if value > 0})
    for entry in group_ranking:
        person = entry["person_id"]
        entry["groups"] = [
            {"coverage": fraction, "contacts": contacts, "source_file": "calls.csv",
             "call_ids": sorted(
                 call["id"] for contact in contacts
                 for call in evidence[tuple(sorted((person, contact)))]
             )}
            for fraction, contacts in coverage[person][1]
        ]
    call_volume = Counter(dict.fromkeys(graph, 0))
    for (a, b), count in weights.items():
        call_volume[a] += count
        call_volume[b] += count
    bursts, anchored = detect_bursts(groups, evidence, incidents)
    cycles = detect_cycles(transfers)
    return {
        "people": len(people), "calls": sum(weights.values()), "transfers": len(transfers),
        "contacts": {p: sorted(graph[p]) for p in graph},
        "person_links": [
            {"people": list(pair), "call_count": weights[pair], "source_file": "calls.csv",
             "call_ids": sorted(item["id"] for item in evidence[pair])}
            for pair in sorted(weights)
        ],
        "dense_groups": [sorted(group) for group in groups],
        "rankings": {
            "call_volume": ranking(call_volume), "pagerank": ranking(pagerank(graph)),
            "betweenness": ranking(betweenness(graph)), "connector": group_ranking,
        },
        "bursts": bursts, "incident_bursts": anchored,
        "cycles": cycles,
        "amount_filtered_cycles": [
            cycle for cycle in cycles if min(cycle["amounts_inr"]) >= CYCLE_MIN_AMOUNT
        ],
    }


def score(result, truth):
    def summarize(total, hit, **details):
        return {"hits": int(hit), "misses": int(not hit), "false_alarms": total - int(hit), **details}

    middleman = truth["middleman"]["person_id"]
    volunteer = truth["innocent_connector"]["person_id"]
    delivery = truth["high_volume_caller"]["person_id"]
    scores = {}
    for method, leaders in result["rankings"].items():
        selected = {row["person_id"] for row in leaders[:TOP_K]}
        scores[method] = summarize(
            len(selected), middleman in selected,
            volunteer_flagged=volunteer in selected, delivery_flagged=delivery in selected,
        )

    def overlaps(flag, label):
        expected = set(truth[label]["call_ids"])
        return len(expected.intersection(flag["call_ids"])) * 2 > len(expected)

    for method in ("bursts", "incident_bursts"):
        flags = result[method]
        scores[method] = summarize(
            len(flags), any(overlaps(flag, "call_burst") for flag in flags),
            innocent_burst_flagged=any(overlaps(flag, "innocent_burst") for flag in flags),
        )
    labels = truth["transaction_cycles"]
    for method in ("cycles", "amount_filtered_cycles"):
        flagged = {tuple(row["transaction_ids"]) for row in result[method]}
        scores[method] = summarize(
            len(flagged), tuple(labels["planted_cycle"]["transaction_ids"]) in flagged,
            friends_cycle_flagged=tuple(labels["friends_cycle"]["transaction_ids"]) in flagged,
        )
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).parent / "data")
    parser.add_argument("--uri", default="bolt://localhost:7687")
    parser.add_argument("--user", default="neo4j")
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--csv", action="store_true", help="read exported fixtures instead of Neo4j")
    parser.add_argument("--score", action="store_true", help="score against the same run's answer key")
    parser.add_argument("--output", type=Path, default=Path("stage5_results.json"))
    args = parser.parse_args()
    inputs = read_fixture(args.data) if args.csv else read_graph(args.uri, args.user, args.database)
    incidents = read_csv(args.data / "incidents.csv")
    result = analyze(*inputs, incidents)
    print(f"People: {result['people']:,} | Calls: {result['calls']:,} | Transfers: {result['transfers']:,}")
    print(f"Person pairs: {len(result['person_links']):,} | Dense groups: {len(result['dense_groups'])}")
    for method, rows in result["rankings"].items():
        print(f"{method}: " + ", ".join(row["person_id"] for row in rows[:5]))
    print(f"Bursts: {len(result['bursts'])} | Incident bursts: {len(result['incident_bursts'])}")
    print(f"Cycles: {len(result['cycles'])} | Amount-filtered cycles: {len(result['amount_filtered_cycles'])}")
    if args.score:
        truth = json.loads((args.data / "ground_truth.json").read_text(encoding="utf-8"))
        result["scorecard"] = score(result, truth)
        middleman = truth["middleman"]["person_id"]
        print(f"Planted middleman {middleman}: {len(result['contacts'][middleman])} distinct contacts")
        for method, metrics in result["scorecard"].items():
            print(f"{method}: {metrics['hits']} hits, {metrics['misses']} misses, "
                  f"{metrics['false_alarms']} false alarms")
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()