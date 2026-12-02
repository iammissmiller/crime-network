"""Search screen: work out what the query is, then find people and records."""

import re
from collections import Counter

try:
    from rapidfuzz import fuzz

    def similarity(a, b):
        return fuzz.ratio(a.lower(), b.lower())
except ImportError:  # same scale (0-100) without the extra package
    from difflib import SequenceMatcher

    def similarity(a, b):
        return 100 * SequenceMatcher(None, a.lower(), b.lower()).ratio()

NAME_THRESHOLD = 85
RECORD_RE = re.compile(r"SYN-[A-Z]+-\d+")
VEHICLE_RE = re.compile(r"[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{3,4}")
PERSON_RE = re.compile(r"P\d{4}")
SOURCES = {"fir": "FIR", "surveillance": "SIGHTING", "social_media": "SOCIAL",
           "criminal_history": "HISTORY", "intelligence": "INTEL"}


def detect(query):
    """Return (kind, normalised value). kind: record, person, phone, account, vehicle, number, name."""
    raw = query.strip()
    compact = re.sub(r"[\s\-+().]", "", raw).upper()
    if not compact:
        return "empty", ""
    if RECORD_RE.fullmatch(raw.upper().replace(" ", "")):
        return "record", raw.upper().replace(" ", "")
    if PERSON_RE.fullmatch(compact):
        return "person", compact
    if compact.isdigit():
        if len(compact) == 12 and compact.startswith("91"):
            return "phone_or_account", compact
        if len(compact) == 10:
            return "phone", compact
        if len(compact) == 12:
            return "account", compact
        return "number", compact
    if VEHICLE_RE.fullmatch(compact):
        return "vehicle", compact
    return "name", " ".join(raw.split())


def person_card(store, pid, why, score=100):
    from .overview import role

    kind, touched = role(store, pid)
    linked = store.matched_records.get(pid, [])
    rank = next((i for i, r in enumerate(store.results["rankings"].get("connector", []), 1)
                 if r["person_id"] == pid), None)
    return {
        **store.person_summary(pid),
        "why": why,
        "score": round(score),
        "contacts": len(store.contacts.get(pid, ())),
        "linked_records": len(linked),
        "linked_by_source": dict(Counter(m["source"] for m in linked)),
        "role": kind,
        "groups_touched": touched,
        "connector_rank": rank if rank and rank <= 10 else None,
    }


def record_card(store, m, score=100):
    rec = store.records.get(m["record_id"], {})
    owner = store.people.get(m["person_id"]) if m.get("person_id") else None
    return {
        "record_id": m["record_id"],
        "source": m["source"],
        "source_label": SOURCES.get(m["source"], m["source"].upper()),
        "text": rec.get("text", ""),
        "time": rec.get("time"),
        "name_in_record": m["name"],
        "field": m["field"],
        "decision": m["decision"],
        "person_id": m.get("person_id"),
        "person_name": owner["name"] if owner else None,
        "candidates": m.get("candidates", []),
        "reason": m["reason"],
        "score": round(score),
    }


def records_for_identifier(store, pid, value):
    out = []
    for m in store.matched_records.get(pid, []):
        text = re.sub(r"[\s\-+]", "", store.records.get(m["record_id"], {}).get("text", "")).upper()
        if value in m["reason"].replace(" ", "") or value in text:
            out.append(record_card(store, m))
    return out


def search(store, query, limit_people=20, limit_records=50):
    kind, value = detect(query)
    people, records = [], []

    def by_identifier(index, label):
        pid = index.get(value)
        if pid:
            people.append(person_card(store, pid, f"{label} {value} is registered to {pid}"))
            records.extend(records_for_identifier(store, pid, value))
        return bool(pid)

    if kind == "phone":
        by_identifier(store.by_phone, "Phone")
    elif kind == "account":
        by_identifier(store.by_account, "Account")
    elif kind == "phone_or_account":
        if not by_identifier(store.by_account, "Account"):
            value = value[2:]
            kind = "phone"
            by_identifier(store.by_phone, "Phone")
    elif kind == "vehicle":
        by_identifier(store.by_vehicle, "Vehicle")
    elif kind == "person":
        if value in store.people:
            people.append(person_card(store, value, "Person ID"))
    elif kind == "number":
        for index, label in ((store.by_phone, "Phone"), (store.by_account, "Account")):
            for number, pid in index.items():
                if number.startswith(value) and len(people) < limit_people:
                    people.append(person_card(store, pid, f"{label} {number} starts with {value}", 90))
    elif kind == "record" and value.startswith("SYN-CASE-"):
        from .cases import NoCases, case_card, linker

        try:
            L = linker(store)
            if value in L.cases:
                case = case_card(store, L, value)
                for s in case["suspects"]:
                    people.append(person_card(store, s["person_id"], f"Suspect {s['via']} {s['value']} in {value}"))
                return {"query": query, "kind": "case", "value": value, "case": case,
                        "counts": {"people": len(people)}, "people": people, "records": [], "total_records": 0}
        except NoCases:
            pass
    elif kind == "record":
        for m in store.matches:
            if m["record_id"] == value:
                records.append(record_card(store, m))
        for r in records:
            if r["person_id"] and all(p["person_id"] != r["person_id"] for p in people):
                people.append(person_card(store, r["person_id"], f"Named in {value}"))
        if not records and value in store.records:
            rec = store.records[value]
            records.append({"record_id": value, "source": rec["source"],
                            "source_label": SOURCES.get(rec["source"], rec["source"].upper()),
                            "text": rec["text"], "time": rec["time"], "decision": "unlinked",
                            "person_id": None, "person_name": None, "candidates": [],
                            "reason": "No person linked to this record", "score": 100,
                            "name_in_record": None, "field": None})
    elif kind == "name":
        for pid, row in store.people.items():
            s = similarity(value, row["name"])
            if s >= NAME_THRESHOLD:
                why = "Exact name" if s == 100 else f"Similar name ({round(s)}%)"
                people.append(person_card(store, pid, why, s))
        for m in store.matches:
            s = similarity(value, m["name"])
            if s >= NAME_THRESHOLD:
                records.append(record_card(store, m, s))

    people.sort(key=lambda p: (-p["score"], -(p["role"] is not None), -p["linked_records"]))
    records.sort(key=lambda r: (-r["score"], r["decision"] != "matched", r["record_id"]))
    counts = Counter(r["source"] for r in records)
    return {
        "query": query,
        "kind": kind,
        "value": value,
        "counts": {"people": len(people), **{SOURCES[s]: n for s, n in counts.items() if s in SOURCES}},
        "people": people[:limit_people],
        "records": records[:limit_records],
        "total_records": len(records),
    }
