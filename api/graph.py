"""Person-to-person graph used by the person file and the link finder.

Two people are linked when they called each other, moved money between their
accounts, or were recorded together in one surveillance sighting.

`FileGraph` builds the links from the data files (default, no database needed).
`Neo4jGraph` asks the Stage 4 database for the same links (`python app.py --neo4j`).
Both expose `neighbours(person_ids)`, so the route search below works on either.
"""

from collections import defaultdict
from os import getenv


class Link:
    """Everything that connects two people."""

    __slots__ = ("calls", "transfers", "sightings")

    def __init__(self):
        self.calls = 0
        self.transfers = 0
        self.sightings = 0

    @property
    def strength(self):
        # A transfer or a sighting together is stronger evidence than a single call.
        return self.calls + 25 * self.transfers + 25 * self.sightings


class FileGraph:
    name = "files"

    def __init__(self, store):
        self.store = store
        self._adj = None

    @property
    def adj(self):
        if self._adj is None:
            adj = defaultdict(lambda: defaultdict(Link))
            for (a, b), n in self.store.pair_calls.items():
                adj[a][b].calls = adj[b][a].calls = n
            for (a, b), rows in self.store.pair_transfers.items():
                adj[a][b].transfers = adj[b][a].transfers = len(rows)
            for (a, b), rows in self.store.pair_sightings.items():
                adj[a][b].sightings = adj[b][a].sightings = len(rows)
            self._adj = adj
        return self._adj

    def neighbours(self, ids):
        return {p: dict(self.adj.get(p, {})) for p in ids}


NEO4J_NEIGHBOURS = """
UNWIND $ids AS pid
MATCH (p:Person {person_id: pid})
CALL (p) {
  MATCH (p)-[:OWNS]->(:Phone)-[c:CALLED]-(:Phone)<-[:OWNS]-(q:Person) WHERE q <> p
  RETURN q.person_id AS other, 'calls' AS kind, count(c) AS n
  UNION ALL
  MATCH (p)-[:OWNS]->(:Account)-[t:TRANSFERRED]-(:Account)<-[:OWNS]-(q:Person) WHERE q <> p
  RETURN q.person_id AS other, 'transfers' AS kind, count(t) AS n
  UNION ALL
  MATCH (p)-[:MENTIONED_IN]->(r:Record {source: 'surveillance'})<-[:MENTIONED_IN]-(q:Person) WHERE q <> p
  RETURN q.person_id AS other, 'sightings' AS kind, count(DISTINCT r) AS n
}
RETURN pid, other, kind, n
"""


class Neo4jGraph:
    name = "neo4j"

    def __init__(self, uri=None, user=None, database=None, password=None):
        from neo4j import GraphDatabase

        self.database = database or getenv("NEO4J_DATABASE", "neo4j")
        self.driver = GraphDatabase.driver(
            uri or getenv("NEO4J_URI", "bolt://localhost:7687"),
            auth=(user or getenv("NEO4J_USER", "neo4j"), password or getenv("NEO4J_PASSWORD")))
        self.driver.verify_connectivity()

    def neighbours(self, ids):
        out = {p: defaultdict(Link) for p in ids}
        records, _, _ = self.driver.execute_query(NEO4J_NEIGHBOURS, ids=list(ids), database_=self.database)
        for r in records:
            setattr(out[r["pid"]][r["other"]], r["kind"], r["n"])
        return {p: dict(v) for p, v in out.items()}

    def close(self):
        self.driver.close()


def shortest_routes(graph, source, target, max_hops=4, max_routes=200):
    """All shortest person-to-person routes (as lists of person IDs), up to max_routes.

    Breadth-first from both ends, one layer at a time, so even on Neo4j it takes at
    most a few queries.
    """
    if source == target:
        return [[source]]
    # parents[side][node] = set of nodes one step closer to that side's start
    parents = ({source: set()}, {target: set()})
    frontier = ({source}, {target})
    meet = set()
    for _ in range(max_hops):
        side = 0 if len(frontier[0]) <= len(frontier[1]) else 1
        nxt = set()
        found = graph.neighbours(frontier[side])
        for node, links in found.items():
            for other in links:
                if other in parents[side] and other not in nxt:
                    continue
                if other not in parents[side]:
                    parents[side][other] = set()
                    nxt.add(other)
                parents[side][other].add(node)
        frontier = (nxt, frontier[1]) if side == 0 else (frontier[0], nxt)
        meet = set(parents[0]) & set(parents[1])
        if meet or not nxt:
            break
    if not meet:
        return []

    def walk(node, side):
        if not parents[side][node]:
            return [[node]]
        out = []
        for p in sorted(parents[side][node]):
            for rest in walk(p, side):
                out.append(rest + [node])
                if len(out) >= max_routes:
                    return out
        return out

    routes = []
    for m in sorted(meet):
        for left in walk(m, 0):
            for right in walk(m, 1):
                routes.append(left + right[::-1][1:])
        if len(routes) >= max_routes:
            break
    shortest = min(len(r) for r in routes)
    return [r for r in routes if len(r) == shortest][:max_routes]
