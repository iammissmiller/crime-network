"""Read-only data store for the web app.

Loads the same files Stage 4 puts into Neo4j, plus the Stage 5 results, once,
and keeps simple indexes in memory so each request is a dictionary lookup.
"""

import csv
import json
from collections import Counter, defaultdict
from functools import cached_property
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def read_json(path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


class Store:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.data = self.root / "data"

    # ---------- raw files ----------
    @cached_property
    def people(self):
        """person_id -> registry row."""
        return {r["person_id"]: r for r in read_csv(self.data / "people.csv")}

    @cached_property
    def results(self):
        return read_json(self.root / "stage5_results.json")

    @cached_property
    def matches(self):
        return read_json(self.data / "matches.json")

    @cached_property
    def calls(self):
        return read_csv(self.data / "calls.csv")

    @cached_property
    def incidents(self):
        return {r["incident_id"]: r for r in read_csv(self.data / "incidents.csv")}

    # ---------- indexes ----------
    @cached_property
    def by_phone(self):
        return {r["phone"]: pid for pid, r in self.people.items()}

    @cached_property
    def by_account(self):
        return {r["account"]: pid for pid, r in self.people.items()}

    @cached_property
    def by_vehicle(self):
        return {r["vehicle"]: pid for pid, r in self.people.items()}

    @cached_property
    def records(self):
        """record_id -> {source, text, time, location} for every source record."""
        out = {}
        for row in read_json(self.data / "synthetic_firs.json"):
            out[row["id"]] = {"source": "fir", "text": row["text"], "time": None, "location": None}
        for row in read_json(self.data / "intelligence_reports.json"):
            out[row["id"]] = {"source": "intelligence", "text": row["text"], "time": None, "location": None}
        for row in read_csv(self.data / "surveillance.csv"):
            text = (f"“{row['subject_name']}” seen with “{row['companion_name']}”, "
                    f"{row['location']}, vehicle {row['vehicle_registration']}.")
            out[row["record_id"]] = {"source": "surveillance", "text": text,
                                     "time": row["timestamp"], "location": row["location"]}
        for row in read_csv(self.data / "social_media.csv"):
            text = f"@{row['handle']} · “{row['text']}”"
            out[row["record_id"]] = {"source": "social_media", "text": text,
                                     "time": row["timestamp"], "location": row["location"]}
        for row in read_csv(self.data / "criminal_history.csv"):
            text = f"{row['name']} · {row['case_type']} case in {row['location']} ({row['case_status']})"
            out[row["record_id"]] = {"source": "criminal_history", "text": text,
                                     "time": row["case_date"], "location": row["location"]}
        return out

    @cached_property
    def matched_records(self):
        """person_id -> list of accepted match decisions."""
        out = defaultdict(list)
        for m in self.matches:
            if m["decision"] == "matched" and m["person_id"]:
                out[m["person_id"]].append(m)
        return out

    @cached_property
    def review_count(self):
        return sum(1 for m in self.matches if m["decision"] == "review")

    @cached_property
    def contacts(self):
        """person_id -> set of contacts (from Stage 5)."""
        return {p: set(c) for p, c in self.results["contacts"].items()}

    @cached_property
    def groups(self):
        """Dense groups from Stage 5, named G1.. in order of their lowest person_id."""
        ordered = sorted((sorted(g) for g in self.results["dense_groups"]), key=lambda g: g[0])
        return {f"G{i + 1}": g for i, g in enumerate(ordered)}

    @cached_property
    def group_of(self):
        return {p: gid for gid, members in self.groups.items() for p in members}

    def group_id(self, members):
        key = set(members)
        for gid, g in self.groups.items():
            if set(g) == key:
                return gid
        return None

    def groups_touched(self, person_id):
        """Groups (other than their own) that a person's contacts belong to, with counts."""
        own = self.group_of.get(person_id)
        counts = Counter(self.group_of[c] for c in self.contacts.get(person_id, ())
                         if c in self.group_of and self.group_of[c] != own)
        return dict(sorted(counts.items()))

    @cached_property
    def pair_calls(self):
        out = Counter()
        for r in self.calls:
            a, b = self.by_phone.get(r["caller_phone"]), self.by_phone.get(r["callee_phone"])
            if a and b and a != b:
                out[tuple(sorted((a, b)))] += 1
        return out

    @cached_property
    def transactions(self):
        return read_csv(self.data / "transactions.csv")

    @cached_property
    def pair_transfers(self):
        """(a, b) sorted person pair -> list of transfers between their accounts."""
        out = defaultdict(list)
        for r in self.transactions:
            a, b = self.by_account.get(r["from_account"]), self.by_account.get(r["to_account"])
            if a and b and a != b:
                out[tuple(sorted((a, b)))].append({
                    "id": r["transaction_id"], "time": r["timestamp"], "amount": int(r["amount_inr"]),
                    "from": a, "to": b})
        return out

    @cached_property
    def surveillance_people(self):
        """record_id -> {field: person_id} for surveillance records with accepted matches."""
        out = defaultdict(dict)
        for m in self.matches:
            if m["source"] == "surveillance" and m["decision"] == "matched":
                out[m["record_id"]][m["field"]] = m["person_id"]
        return out

    @cached_property
    def pair_sightings(self):
        """(a, b) sorted person pair -> surveillance records where both were seen together."""
        out = defaultdict(list)
        for rid, fields in self.surveillance_people.items():
            a, b = fields.get("subject_name"), fields.get("companion_name")
            if a and b and a != b:
                rec = self.records[rid]
                out[tuple(sorted((a, b)))].append({"id": rid, "time": rec["time"], "location": rec["location"]})
        return out

    @cached_property
    def pair_possible_sightings(self):
        """Like pair_sightings, but one of the two names is only a review candidate (unconfirmed)."""
        out = defaultdict(list)
        review = defaultdict(dict)
        for m in self.matches:
            if m["source"] == "surveillance" and m["decision"] == "review" and len(m["candidates"]) == 1:
                review[m["record_id"]][m["field"]] = m["candidates"][0]
        for rid, fields in review.items():
            known = self.surveillance_people.get(rid, {})
            for field, cand in fields.items():
                other_field = "companion_name" if field == "subject_name" else "subject_name"
                other = known.get(other_field)
                if other and other != cand:
                    rec = self.records[rid]
                    out[tuple(sorted((other, cand)))].append({
                        "id": rid, "time": rec["time"], "location": rec["location"],
                        "confirmed": other, "unconfirmed": cand})
        return out

    @cached_property
    def pair_call_dates(self):
        """(a, b) -> (first call, last call, up to 5 call IDs)."""
        out = {}
        for r in self.calls:
            a, b = self.by_phone.get(r["caller_phone"]), self.by_phone.get(r["callee_phone"])
            if not a or not b or a == b:
                continue
            k = tuple(sorted((a, b)))
            t = r["timestamp"]
            if k not in out:
                out[k] = [t, t, [r["call_id"]]]
            else:
                v = out[k]
                v[0] = min(v[0], t); v[1] = max(v[1], t)
                if len(v[2]) < 5:
                    v[2].append(r["call_id"])
        return out

    @cached_property
    def calls_by_person(self):
        """person_id -> list of (timestamp, other person_id, call_id), oldest first."""
        out = defaultdict(list)
        for r in self.calls:
            a, b = self.by_phone.get(r["caller_phone"]), self.by_phone.get(r["callee_phone"])
            if a and b and a != b:
                out[a].append((r["timestamp"], b, r["call_id"]))
                out[b].append((r["timestamp"], a, r["call_id"]))
        for v in out.values():
            v.sort()
        return out

    def person_summary(self, pid):
        r = self.people[pid]
        return {"person_id": pid, "name": r["name"], "city": r["city"], "phone": r["phone"],
                "account": r["account"], "vehicle": r["vehicle"], "group": self.group_of.get(pid)}


_store = None


def get_store():
    global _store
    if _store is None:
        _store = Store()
    return _store
