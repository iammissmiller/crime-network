"""Step 5: shared notes, watchlist, evidence packs and the access log.

conftest.py points CNA_DB at a temporary file, so these tests never touch app_data.db.
"""

import pytest

from app import app

H = {"X-Officer": "  Insp.   Rao  "}


@pytest.fixture(scope="module")
def client():
    return app.test_client()


def test_notes_are_saved_shared_and_validated(client):
    r = client.post("/api/cases/SYN-CASE-0022/notes", json={"text": "Check CCTV near the Surat scene"}, headers=H)
    assert r.status_code == 201 and r.get_json()["officer"] == "Insp. Rao"
    # a note on a linked case shows up on the anchor case's board too
    notes = client.get("/api/cases/SYN-CASE-0041").get_json()["notes"]
    assert any(n["case_id"] == "SYN-CASE-0022" for n in notes)
    assert client.post("/api/cases/SYN-CASE-0041/notes", json={"text": "   "}).status_code == 400
    assert client.post("/api/cases/SYN-CASE-0041/notes", json={"text": "x" * 2001}).status_code == 400
    assert client.post("/api/cases/SYN-CASE-9999/notes", json={"text": "hi"}).status_code == 404


def test_watchlist_add_alerts_and_remove(client):
    assert client.post("/api/watchlist", json={"q": "MH-16-ZX-2985", "reason": "money loop"}, headers=H).status_code == 201
    w = client.get("/api/watchlist").get_json()
    item = next(i for i in w["items"] if i["person_id"] == "P0454")
    money = {a["record"]: a for a in item["alerts"] if a["kind"] == "money"}
    assert money["T006765"]["level"] == "high"  # the planted ₹48,000 loop transfer
    assert client.get("/api/person/P0454").get_json()["watch"]["reason"] == "money loop"
    assert client.delete("/api/watchlist/P0454").status_code == 200
    assert client.delete("/api/watchlist/P0454").status_code == 404


def test_watchlist_since_date_and_errors(client):
    client.post("/api/watchlist", json={"q": "P0454", "since": "2026-01-12"})
    item = next(i for i in client.get("/api/watchlist").get_json()["items"] if i["person_id"] == "P0454")
    assert all(a["time"] >= "2026-01-12" for a in item["alerts"])
    assert "T006765" not in {a["record"] for a in item["alerts"]}  # 11 Jan, before the date picked
    client.delete("/api/watchlist/P0454")
    assert client.post("/api/watchlist", json={"q": "Meena Sharma"}).status_code == 409
    assert client.post("/api/watchlist", json={"q": "nobody at all"}).status_code == 404
    assert client.post("/api/watchlist", json={}).status_code == 400


@pytest.mark.parametrize("query", ["person=P0286", "case=SYN-CASE-0041", "from=P0286&to=P0454"])
def test_evidence_packs_have_sources_and_a_stable_fingerprint(client, query):
    a = client.get(f"/api/evidence?{query}", headers=H).get_json()
    b = client.get(f"/api/evidence?{query}").get_json()
    assert a["sections"] and a["generated_by"] == "Insp. Rao"
    assert a["sha256"] == b["sha256"] and len(a["sha256"]) == 64


def test_evidence_errors(client):
    assert client.get("/api/evidence").status_code == 400
    assert client.get("/api/evidence?person=P9999").status_code == 404


def test_access_log_records_who_did_what(client):
    client.get("/api/person/P0286", headers={"X-Officer": "SI Mehta"})
    client.get("/api/search", query_string={"q": "9000095561"}, headers={"X-Officer": "SI Mehta"})
    log = client.get("/api/log", query_string={"officer": "SI Mehta"}).get_json()
    actions = {(e["action"], e["target"]) for e in log["entries"]}
    assert ("open person", "P0286") in actions and ("search", None) in actions
    assert {"open case", "add note", "watch", "unwatch", "evidence pack"} <= set(client.get("/api/log").get_json()["actions"])
    nameless = client.get("/api/log", query_string={"officer": "unknown"}).get_json()
    assert nameless["entries"]  # requests without a name are still logged


def test_pages_served(client):
    for path in ["/watchlist.html", "/log.html", "/evidence.html", "/static/watchlist.js", "/static/log.js", "/static/evidence.js"]:
        assert client.get(path).status_code == 200
