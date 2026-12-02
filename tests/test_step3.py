"""Step 3: police case register, cross-station case linking, and the case screen.

Run: python -m pytest tests -q
"""

import json

import pytest

from api.store import ROOT
from app import app
from link_cases import load, score


@pytest.fixture(scope="module")
def client():
    return app.test_client()


@pytest.fixture(scope="module")
def truth():
    return json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))["case_series"]


def test_register_has_stations_and_one_incident_case():
    linker = load()
    assert len(linker.cases) == 63
    assert len({c["station_id"] for c in linker.cases.values()}) >= 10
    assert [c["incident_id"] for c in linker.cases.values() if c["incident_id"]] == ["SYN-INC-00001"]


def test_combined_score_finds_the_series_and_skips_copycats(truth):
    result = score(load(), {"case_series": truth})
    assert result["combined"] == {"hits": 3, "misses": 0, "false_alarms": 0, "copycats_flagged": 0}
    assert result["type_and_time"]["copycats_flagged"] == 3  # the naive rule falls for every copycat


def test_case_api(client, truth):
    d = client.get(f"/api/cases/{truth['anchor']}").get_json()
    linked = {s["case_id"] for s in d["similar"] if s["linked"]}
    assert linked == set(truth["series"]) - {truth["anchor"]}
    assert d["lead"]["group"] == "G3" and len(d["lead"]["cases"]) >= 3
    named = {s["person_id"] for s in d["suspects"] if s["how"] == "named in the case"}
    assert named == set(truth["suspects"].values())
    assert d["board"][0]["case_id"] == truth["anchor"]


def test_case_list_and_missing(client):
    r = client.get("/api/cases", query_string={"type": "robbery"}).get_json()
    assert r["cases"] and all(c["crime_type"] == "robbery" for c in r["cases"])
    assert client.get("/api/cases/SYN-CASE-9999").status_code == 404


def test_person_and_search_know_about_cases(client, truth):
    case_id, pid = next(iter(truth["suspects"].items()))
    p = client.get(f"/api/person/{pid}").get_json()
    assert any(c["case_id"] == case_id and c["named"] for c in p["cases"])
    s = client.get("/api/search", query_string={"q": case_id}).get_json()
    assert s["kind"] == "case" and s["people"][0]["person_id"] == pid


def test_overview_links_incident_to_case(client, truth):
    groups = client.get("/api/overview").get_json()["groups"]
    assert [g["case_id"] for g in groups if g["incident"]] == [truth["anchor"]]
