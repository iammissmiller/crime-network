"""Step 2: person file, link finder, and (optionally) Neo4j agreeing with the files.

Run: python -m pytest tests -q
The Neo4j check runs only when NEO4J_PASSWORD is set and the database is loaded (Stage 4).
"""

import os

import pytest

from api.graph import FileGraph, shortest_routes
from api.store import get_store
from app import app


@pytest.fixture(scope="module")
def client():
    return app.test_client()


def person(client, pid):
    return client.get(f"/api/person/{pid}").get_json()


def link(client, a, b):
    return client.get("/api/link", query_string={"from": a, "to": b})


def test_person_bridge(client):
    p = person(client, "P0286")
    assert p["role"] == "bridge" and p["flagged"]
    assert set(p["groups_touched"]) == {"G2", "G4"}
    called = [c for c in p["contacts"] if c["calls"]]
    assert len(called) == 12 and p["call_total"] == 132
    assert [o["person_id"] for o in p["lookalikes"]] == ["P0102"]  # the decoy volunteer has the same pattern


def test_person_unresolved_sighting(client):
    p = person(client, "P0286")
    sighting = next(t for t in p["timeline"] if t["record_id"] == "SYN-SURV-00155")
    assert sighting["unresolved"]["name"] == "Lkshmi Reddy"


def test_person_hub_and_member(client):
    hub = person(client, "P0066")
    assert hub["role"] == "hub" and not hub["flagged"]
    member = person(client, "P0454")
    assert member["group"] and member["role"] is None  # group members are never bridges


def test_person_incident(client):
    member = person(client, "P0033")  # in the group with the incident burst
    assert member["incidents"][0]["incident"]["incident_id"] == "SYN-INC-00001"
    assert member["incidents"][0]["relation"] == "member"


def test_person_missing(client):
    assert client.get("/api/person/P9999").status_code == 404


def test_link_best_route_uses_calls_and_money(client):
    r = link(client, "P0286", "P0454").get_json()
    assert not r["direct"] and r["hops"] == 2
    best = r["routes"][0]
    assert [p["person_id"] for p in best["people"]] == ["P0286", "P0171", "P0454"]
    assert best["kinds"] == ["calls", "money"]
    assert "T006765" in {t["id"] for t in best["hops"][1]["transfers"]}  # the planted ₹48,000 loop
    assert r["shared"]["same_city"] == "Ludhiana" and len(r["shared"]["common_contacts"]) == 6


def test_link_accepts_identifiers(client):
    r = link(client, "+91 90000-95561", "MH-16-ZX-2985").get_json()
    assert (r["from"]["person_id"], r["to"]["person_id"]) == ("P0286", "P0454")


def test_link_ambiguous_name(client):
    res = link(client, "Meena Sharma", "P0454")
    assert res.status_code == 409
    assert {c["person_id"] for c in res.get_json()["candidates"]} == {"P0286", "P0023", "P0138"}


def test_link_errors(client):
    assert link(client, "P0286", "P0286").status_code == 400
    assert link(client, "P0286", "nobody at all").status_code == 404
    assert client.get("/api/link").status_code == 400


def test_routes_are_shortest():
    g = FileGraph(get_store())
    routes = shortest_routes(g, "P0286", "P0454")
    assert routes and all(len(r) == 3 for r in routes)
    adj = g.adj
    assert all(b in adj[a] for r in routes for a, b in zip(r, r[1:]))


@pytest.mark.skipif(not os.getenv("NEO4J_PASSWORD"), reason="set NEO4J_PASSWORD to compare with Neo4j")
def test_neo4j_matches_files():
    pytest.importorskip("neo4j")
    from api.graph import Neo4jGraph

    neo, files = Neo4jGraph(), FileGraph(get_store())
    try:
        for a, b in [("P0286", "P0454"), ("P0286", "P0102"), ("P0001", "P0499")]:
            assert sorted(map(tuple, shortest_routes(neo, a, b))) == sorted(map(tuple, shortest_routes(files, a, b)))
    finally:
        neo.close()
