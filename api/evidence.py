"""Evidence pack: everything behind one person, case or link, with every source record ID.

The pack is plain JSON that the evidence page prints (the browser's "Save as PDF" makes the
file). A SHA-256 fingerprint of the content is printed on every pack, so a copy can be checked
against a fresh one generated from the same data.
"""

import hashlib
import json

from .cases import build_case
from .graph import FileGraph
from .link import build_link
from .person import build_person
from . import storage


def fingerprint(content):
    blob = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def person_pack(store, pid):
    p = build_person(store, pid)
    if p is None:
        return None
    sections = [
        {"title": "Identity", "rows": [
            ["Person ID", p["person_id"]], ["Name", p["name"]], ["City", p["city"]], ["Phone", p["phone"]],
            ["Account", p["account"]], ["Vehicle", p["vehicle"]], ["Dense group", p["group"] or "none"],
            ["Role", p["role"] or "none"], ["Flagged", "yes" if p["flagged"] else "no"],
            ["Connector score", "—" if p["connector"]["score"] is None else f"{p['connector']['score']:.3f} (rank {p['connector']['rank']})"]]},
        {"title": "Contacts by calls (source: calls.csv)", "columns": ["Person", "Group", "Calls", "First", "Last", "Sample call IDs"],
         "rows": [[f"{c['name']} {c['person_id']}", c["group"] or "—", c["calls"], (c["first_call"] or "")[:16],
                   (c["last_call"] or "")[:16], ", ".join(c["call_ids"][:3])] for c in p["contacts"] if c["calls"]]},
        {"title": "Largest transfers (source: transactions.csv)", "columns": ["Transaction", "Time", "Direction", "Other person", "Amount (₹)"],
         "rows": [[t["id"], t["time"][:16], t["direction"], t["other"] or "unknown", f"{t['amount']:,}"] for t in p["money"]["largest"]]},
        {"title": "Records naming this person (Stage 3 matches)", "columns": ["Record", "Source", "Time", "Name in record", "Why matched", "Text"],
         "rows": [[t["record_id"], t["source_label"], (t["time"] or "undated")[:16], t["name_in_record"], t["reason"],
                   t["text"] + (f" [{t['note']}]" if t["note"] else "")] for t in p["timeline"]]},
        {"title": "Possible mentions awaiting review", "columns": ["Record", "Source", "Name in record", "Candidates"],
         "rows": [[m["record_id"], m["source_label"], m["name_in_record"], ", ".join(m["candidates"])] for m in p["possible_mentions"]]},
        {"title": "Police cases", "columns": ["Case", "Station", "Reported", "Type", "Link"],
         "rows": [[c["case_id"], c["station_id"], c["reported_at"][:16], c["crime_type"], c["how"]] for c in p["cases"]]},
    ]
    if p["lookalikes"]:
        sections.insert(1, {"title": "Caution", "rows": [[
            "Look-alike", f"{o['name']} {o['person_id']} has the same pattern between the same groups (score {o['score']:.2f}); "
            f"group-hopping calls within an hour: {p['relay_calls']} here vs {o['relay_calls']}."] for o in p["lookalikes"]]})
    return {"kind": "person", "subject": f"{p['name']} ({p['person_id']})", "sections": sections}


def case_pack(store, cid):
    d = build_case(store, cid)
    if d is None:
        return None
    c = d["case"]
    linked = [s for s in d["similar"] if s["linked"]]
    notes = storage.notes_for([b["case_id"] for b in d["board"]])
    return {"kind": "case", "subject": f"{c['case_id']} · {c['city']}", "sections": [
        {"title": "Case", "rows": [["Case ID", c["case_id"]], ["Station", c["station_id"]], ["City", c["city"]],
                                   ["Reported", c["reported_at"]], ["Type", c["crime_type"]], ["Status", c["status"]],
                                   ["Incident", c["incident_id"] or "—"], ["What happened", c["description"]],
                                   ["Suspect identifiers", "; ".join(f"{s['via']} {s['value']} → {s['person_id']}" for s in c["suspects"]) or "none"],
                                   ["Groups tied", "; ".join(f"{g}: {w}" for g, w in c["groups"].items()) or "none"]]},
        {"title": f"Linked cases (score ≥ {d['threshold']})", "columns": ["Case", "Station", "Reported", "Score", "Clues"],
         "rows": [[s["case_id"], s["case"]["station_id"], s["case"]["reported_at"][:16], f"{s['score']:.2f}",
                   ", ".join(f"{k} {v}" for k, v in s["factors"].items()) + (f"; same crew {', '.join(s['same_group'])}" if s["same_group"] else "")]
                  for s in linked]},
        {"title": "Shared suspects", "columns": ["Person", "How", "Cases"],
         "rows": [[f"{s['name']} {s['person_id']}", s["how"], ", ".join(s["cases"])] for s in d["suspects"]]},
        {"title": "Notes from stations", "columns": ["Time", "Officer", "Case", "Note"],
         "rows": [[n["at"][:16], n["officer"], n["case_id"], n["text"]] for n in notes]},
        {"title": "How the score works", "rows": [[k, f"weight {w}"] for k, w in d["weights"].items()]},
    ]}


def link_pack(store, a, b, graph=None):
    r = build_link(store, graph or FileGraph(store), a, b)
    rows = []
    for route in r["routes"]:
        for h in route["hops"]:
            ev = []
            if h["calls"]:
                ev.append(f"{h['calls']} calls {(h['first_call'] or '')[:10]}–{(h['last_call'] or '')[:10]} (e.g. {', '.join(h['call_ids'][:3])})")
            if h["transfer_count"]:
                ev.append(f"{h['transfer_count']} transfers ₹{h['transfer_total']:,} ({', '.join(t['id'] for t in h['transfers'][:3])})")
            if h["sightings"]:
                ev.append("seen together: " + ", ".join(s["id"] for s in h["sightings"]))
            rows.append([f"P{route['position']}", f"{h['from']} → {h['to']}", "; ".join(ev)])
    s = r["shared"]
    return {"kind": "link", "subject": f"{r['from']['name']} ({r['from']['person_id']}) → {r['to']['name']} ({r['to']['person_id']})", "sections": [
        {"title": "Summary", "rows": [["Direct contact", "yes" if r["direct"] else "no"], ["Shortest", f"{r['hops']} hops"],
                                      ["Shortest routes found", r["route_count"]], ["Searched in", r["backend"]],
                                      ["Same city", s["same_city"] or "no"], ["Contacts in common", len(s["common_contacts"])]]},
        {"title": "Routes and the evidence on each step", "columns": ["Route", "Step", "Evidence"], "rows": rows},
    ]}


def build_pack(store, args, officer, graph=None):
    if args.get("person"):
        pack = person_pack(store, args["person"].upper())
    elif args.get("case"):
        pack = case_pack(store, args["case"].upper())
    elif args.get("from") and args.get("to"):
        pack = link_pack(store, args["from"].upper(), args["to"].upper(), graph)
    else:
        raise ValueError("Give person=, case=, or from= and to=")
    if pack is None:
        return None
    pack["generated_at"] = storage.now()
    pack["generated_by"] = storage.clean_officer(officer)
    pack["data_note"] = "Synthetic data (problem statement 26189). Not real people."
    pack["sha256"] = fingerprint({"kind": pack["kind"], "subject": pack["subject"], "sections": pack["sections"]})
    return pack
