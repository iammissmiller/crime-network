"""Stage 6: investigation web app.

Run:  python app.py            then open http://localhost:8000
      python app.py --port 9000

      python app.py --neo4j    link finder searches routes in Neo4j (needs NEO4J_PASSWORD)

Needs Flask (pip install flask). rapidfuzz is used for name search when installed.
"""

import argparse
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from api import storage, watch
from api.cases import NoCases, build_case, list_cases
from api.evidence import build_pack
from api.graph import FileGraph
from api.link import Ambiguous, build_link, resolve
from api.overview import build_overview
from api.person import build_person
from api.search import search
from api.store import get_store

WEB = Path(__file__).resolve().parent / "web"
app = Flask(__name__, static_folder=None)
_overview = None
_graph = None


def officer():
    return storage.clean_officer(request.headers.get("X-Officer"))


def audit(action, target=None, detail=None):
    """Write one access-log line for the current request."""
    storage.log(officer(), action, target, detail, request.remote_addr)


def graph():
    global _graph
    if _graph is None:
        _graph = FileGraph(get_store())
    return _graph


@app.get("/api/overview")
def api_overview():
    global _overview
    if _overview is None:  # Stage 5 results don't change while the app runs
        _overview = build_overview(get_store())
    return jsonify(_overview)


@app.get("/api/search")
def api_search():
    q = request.args.get("q", "")
    started = time.perf_counter()
    result = search(get_store(), q)
    if q.strip():
        audit("search", None, q)
    result["seconds"] = round(time.perf_counter() - started, 3)
    return jsonify(result)


@app.get("/api/person/<pid>")
def api_person(pid):
    result = build_person(get_store(), pid.upper())
    if result is None:
        return jsonify({"error": f"No person {pid}"}), 404
    audit("open person", result["person_id"])
    w = next((x for x in storage.watched() if x["person_id"] == result["person_id"]), None)
    result["watch"] = w
    return jsonify(result)


@app.get("/api/link")
def api_link():
    store = get_store()
    ends = {}
    for side in ("from", "to"):
        q = request.args.get(side, "").strip()
        if not q:
            return jsonify({"error": f"Missing ‘{side}’"}), 400
        try:
            ends[side] = resolve(store, q)
        except Ambiguous as e:
            return jsonify({"error": f"More than one person matches “{e.query}”", "side": side,
                            "candidates": e.candidates}), 409
        except LookupError as e:
            return jsonify({"error": str(e), "side": side}), 404
    if ends["from"] == ends["to"]:
        return jsonify({"error": "Pick two different people"}), 400
    started = time.perf_counter()
    result = build_link(store, graph(), ends["from"], ends["to"])
    audit("find link", f"{ends['from']}→{ends['to']}")
    result["seconds"] = round(time.perf_counter() - started, 3)
    return jsonify(result)


@app.get("/api/cases")
def api_cases():
    try:
        return jsonify(list_cases(get_store(), request.args.get("city"), request.args.get("type")))
    except NoCases as e:
        return jsonify({"error": str(e)}), 404


@app.get("/api/cases/<cid>")
def api_case(cid):
    try:
        result = build_case(get_store(), cid.upper())
    except NoCases as e:
        return jsonify({"error": str(e)}), 404
    if result is None:
        return jsonify({"error": f"No case {cid}"}), 404
    audit("open case", result["case"]["case_id"])
    result["notes"] = storage.notes_for([b["case_id"] for b in result["board"]])
    return jsonify(result)


@app.post("/api/cases/<cid>/notes")
def api_add_note(cid):
    cid = cid.upper()
    try:
        build = build_case(get_store(), cid)
    except NoCases as e:
        return jsonify({"error": str(e)}), 404
    if build is None:
        return jsonify({"error": f"No case {cid}"}), 404
    try:
        note = storage.add_note(cid, officer(), (request.get_json(silent=True) or {}).get("text"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    audit("add note", cid, note["text"][:80])
    return jsonify(note), 201


@app.get("/api/watchlist")
def api_watchlist():
    return jsonify(watch.watchlist(get_store()))


@app.post("/api/watchlist")
def api_watch_add():
    body = request.get_json(silent=True) or {}
    q = str(body.get("q", "")).strip()
    if not q:
        return jsonify({"error": "Give a name, ID, phone, account or vehicle"}), 400
    try:
        pid = watch.add(get_store(), q, body.get("reason"), body.get("since"), officer())
    except Ambiguous as e:
        return jsonify({"error": f"More than one person matches “{e.query}”", "candidates": e.candidates}), 409
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    audit("watch", pid, body.get("reason"))
    return jsonify({"person_id": pid}), 201


@app.delete("/api/watchlist/<pid>")
def api_watch_remove(pid):
    removed = storage.unwatch(pid.upper())
    if not removed:
        return jsonify({"error": f"{pid} is not on the watchlist"}), 404
    audit("unwatch", pid.upper())
    return jsonify({"removed": pid.upper()})


@app.get("/api/evidence")
def api_evidence():
    store = get_store()
    args = {k: request.args.get(k, "").strip() for k in ("person", "case", "from", "to")}
    try:
        if args["from"] and args["to"]:
            args["from"], args["to"] = resolve(store, args["from"]), resolve(store, args["to"])
        pack = build_pack(store, args, officer(), graph())
    except (ValueError, LookupError, Ambiguous) as e:
        return jsonify({"error": str(e) if not isinstance(e, Ambiguous) else f"More than one person matches “{e.query}”"}), 400
    except NoCases as e:
        return jsonify({"error": str(e)}), 404
    if pack is None:
        return jsonify({"error": "Nothing found for that evidence pack"}), 404
    audit("evidence pack", pack["subject"], pack["sha256"][:16])
    return jsonify(pack)


@app.get("/api/log")
def api_log():
    a = request.args
    return jsonify(storage.read_log(a.get("officer"), a.get("action"), a.get("target"), a.get("limit", 500)))


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:name>")
def static_files(name):
    if name.startswith("api/"):  # an API address this version doesn't have: answer in JSON, not HTML
        return jsonify({"error": f"No API endpoint /{name}. If you just updated the code, restart python app.py."}), 404
    return send_from_directory(WEB, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--neo4j", action="store_true", help="find routes in Neo4j instead of the data files")
    args = parser.parse_args()
    if args.neo4j:
        from getpass import getpass
        from os import environ

        from api.graph import Neo4jGraph

        if not environ.get("NEO4J_PASSWORD"):
            environ["NEO4J_PASSWORD"] = getpass("Neo4j password: ")
        try:
            _graph = Neo4jGraph()
            print("Link finder: Neo4j")
        except Exception as exc:  # database not started, wrong password, wrong URI…
            print(f"\nCan't use Neo4j: {type(exc).__name__}: {str(exc).splitlines()[0]}")
            print("Is the database running? Start it in Neo4j Desktop (or `neo4j console`), then try again.")
            print("Continuing with the data files instead.\n")
    print("Loading data…")
    get_store().people, get_store().records  # warm the indexes before the first request
    print(f"Open http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=False)
