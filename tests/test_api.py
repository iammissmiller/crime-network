"""Stage 6 API checks. Run: python -m pytest tests -q"""

import pytest

from api.search import detect
from app import app


@pytest.fixture(scope="module")
def client():
    return app.test_client()


@pytest.fixture(scope="module")
def overview(client):
    return client.get("/api/overview").get_json()


def search(client, q):
    return client.get("/api/search", query_string={"q": q}).get_json()


@pytest.mark.parametrize("query, kind", [
    ("Meena Sharma", "name"), ("9000095561", "phone"), ("+91 90000-95561", "phone_or_account"),
    ("788087209613", "account"), ("HR-06-ZX-2388", "vehicle"), ("hr06zx2388", "vehicle"),
    ("SYN-SURV-00155", "record"), ("p0286", "person"), ("90000", "number"), ("   ", "empty"),
])
def test_detect(query, kind):
    assert detect(query)[0] == kind


def test_overview_totals(overview):
    t = overview["totals"]
    assert (t["people"], t["calls"], t["transfers"], t["groups"]) == (500, 100_000, 20_000, 4)
    assert t["to_review"] == 387


def test_overview_finds_planted_patterns(overview):
    bridge_ids = {b["person_id"] for b in overview["bridges"]}
    assert "P0286" in bridge_ids                        # planted middleman
    assert overview["hubs"][0]["person_id"] == "P0066"  # high-volume caller shown as a hub, not a bridge
    linked = [b for b in overview["bursts"] if b["incident"]]
    assert len(linked) == 1 and linked[0]["incident"]["incident_id"] == "SYN-INC-00001"
    assert max(linked[0]["histogram"]) == linked[0]["call_count"] == 83
    kept = [c for c in overview["cycles"] if c["kept"]]
    assert [p["person_id"] for p in kept[0]["people"]] == ["P0454", "P0171", "P0080"]


def test_search_name_lists_every_namesake(client):
    r = search(client, "Meena Sharma")
    assert {p["person_id"] for p in r["people"]} == {"P0286", "P0023", "P0138"}
    assert r["people"][0]["person_id"] == "P0286"  # the flagged one first


def test_search_misspelt_name_finds_record(client):
    ids = {x["record_id"] for x in search(client, "Meea Sharma")["records"]}
    assert "SYN-SURV-00155" in ids


@pytest.mark.parametrize("query", ["9000095561", "+91 90000-95561", "788087209613", "HR-06-ZX-2388", "P0286"])
def test_search_identifier_finds_owner(client, query):
    r = search(client, query)
    assert [p["person_id"] for p in r["people"]] == ["P0286"]


def test_search_record_links_person(client):
    r = search(client, "SYN-SURV-00155")
    assert r["people"][0]["person_id"] == "P0286"


def test_search_nothing(client):
    r = search(client, "zzqq")
    assert r["people"] == [] and r["records"] == []


def test_pages_served(client):
    for path in ["/", "/search.html", "/static/cna.css", "/static/overview.js"]:
        assert client.get(path).status_code == 200
