"""Step 4: odd input never crashes the app, and every endpoint keeps its shape.

Run: python -m pytest tests -q
"""

import pytest

from app import app

ODD = ["", " ", "a", "Ω≈ç√", "Meena Sharma", "' OR 1=1 --", "<script>alert(1)</script>", "x" * 500,
       "+91", "000000000000", "SYN-", "SYN-CASE-", "P", "P99999", "HR-06", "../../etc/passwd", "%00", "😀"]


@pytest.fixture(scope="module")
def client():
    return app.test_client()


@pytest.mark.parametrize("q", ODD)
def test_search_never_crashes(client, q):
    res = client.get("/api/search", query_string={"q": q})
    assert res.status_code == 200
    body = res.get_json()
    assert {"query", "kind", "people", "records", "counts"} <= body.keys()


@pytest.mark.parametrize("q", ODD)
def test_link_answers_cleanly(client, q):
    res = client.get("/api/link", query_string={"from": q, "to": "P0454"})
    assert res.status_code in (200, 400, 404, 409)
    assert res.is_json


@pytest.mark.parametrize("path", ["/api/person/x", "/api/person/%20", "/api/person/P0000",
                                  "/api/cases/x", "/api/cases/SYN-CASE-0000"])
def test_unknown_ids_are_404(client, path):
    res = client.get(path)
    assert res.status_code == 404 and "error" in res.get_json()


def test_case_filters_unknown_values(client):
    r = client.get("/api/cases", query_string={"city": "Atlantis", "type": "piracy"}).get_json()
    assert r["cases"] == []


@pytest.mark.parametrize("path", ["/../app.py", "/..%2Fapp.py", "/static/../../app.py", "/%2e%2e/app.py"])
def test_no_files_outside_web_folder(client, path):
    res = client.get(path)
    assert res.status_code == 404 or b"Flask" not in res.data


def test_lowercase_ids_work(client):
    assert client.get("/api/person/p0286").status_code == 200
    assert client.get("/api/cases/syn-case-0041").status_code == 200


def test_endpoint_shapes(client):
    o = client.get("/api/overview").get_json()
    assert {"totals", "groups", "bridges", "hubs", "rankings", "bursts", "cycles", "scorecard"} <= o.keys()
    p = client.get("/api/person/P0286").get_json()
    assert {"contacts", "timeline", "money", "calls_by_day", "lookalikes", "cases"} <= p.keys()
    lk = client.get("/api/link", query_string={"from": "P0286", "to": "P0454"}).get_json()
    assert {"routes", "shared", "hops", "backend"} <= lk.keys()
    c = client.get("/api/cases/SYN-CASE-0041").get_json()
    assert {"case", "similar", "suspects", "board", "weights", "threshold"} <= c.keys()


def test_app_does_not_read_the_answer_key():
    """The web app must never use data/ground_truth.json (only the evaluators may)."""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for path in [root / "app.py", *(root / "api").glob("*.py"), *(root / "web").rglob("*.js")]:
        assert "ground_truth" not in path.read_text(encoding="utf-8"), path
