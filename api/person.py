"""Person file: one person's identifiers, contacts, money, records and timeline."""

from collections import Counter
from datetime import datetime, timedelta

from .overview import FLAG_SCORE, role
from .cases import cases_for_person
from .search import SOURCES


def contact_rows(store, pid):
    rows = []
    others = set(store.contacts.get(pid, ()))
    others |= {b if a == pid else a for (a, b) in store.pair_transfers if pid in (a, b)}
    others |= {b if a == pid else a for (a, b) in store.pair_sightings if pid in (a, b)}
    for other in others:
        k = tuple(sorted((pid, other)))
        calls = store.pair_calls.get(k, 0)
        first, last, call_ids = store.pair_call_dates.get(k, (None, None, []))
        transfers = store.pair_transfers.get(k, [])
        rows.append({
            **store.person_summary(other),
            "calls": calls, "first_call": first, "last_call": last, "call_ids": call_ids,
            "transfers": len(transfers),
            "sent": sum(t["amount"] for t in transfers if t["from"] == pid),
            "received": sum(t["amount"] for t in transfers if t["to"] == pid),
            "sightings": len(store.pair_sightings.get(k, [])),
        })
    rows.sort(key=lambda r: (-r["calls"], -r["transfers"], r["person_id"]))
    return rows


def relay_calls(store, pid, window=timedelta(hours=1)):
    """Calls into one group followed within an hour by a call into a different group."""
    phone = store.people[pid]["phone"]
    seq = []
    for r in store.calls:
        if phone in (r["caller_phone"], r["callee_phone"]):
            other = store.by_phone.get(r["callee_phone"] if r["caller_phone"] == phone else r["caller_phone"])
            g = store.group_of.get(other)
            if g:
                seq.append((datetime.fromisoformat(r["timestamp"]), g))
    seq.sort()
    count = 0
    for i, (t, g) in enumerate(seq):
        for t2, g2 in seq[i + 1:]:
            if t2 - t > window:
                break
            if g2 != g:
                count += 1
                break
    return count


def calls_by_day(store, pid):
    phone = store.people[pid]["phone"]
    days = Counter(r["timestamp"][:10] for r in store.calls if phone in (r["caller_phone"], r["callee_phone"]))
    if not days:
        return []
    start = datetime.fromisoformat(min(days))
    end = datetime.fromisoformat(max(days))
    out, d = [], start
    while d <= end:
        key = d.strftime("%Y-%m-%d")
        out.append({"day": key, "calls": days.get(key, 0)})
        d += timedelta(days=1)
    return out


def money(store, pid):
    acct = store.people[pid]["account"]
    out_rows = [r for r in store.transactions if r["from_account"] == acct]
    in_rows = [r for r in store.transactions if r["to_account"] == acct]
    with_groups = Counter()
    for r in out_rows + in_rows:
        other = store.by_account.get(r["to_account"] if r["from_account"] == acct else r["from_account"])
        if other in store.group_of:
            with_groups[store.group_of[other]] += 1
    largest = sorted(out_rows + in_rows, key=lambda r: -int(r["amount_inr"]))[:5]
    return {
        "sent": {"count": len(out_rows), "total": sum(int(r["amount_inr"]) for r in out_rows)},
        "received": {"count": len(in_rows), "total": sum(int(r["amount_inr"]) for r in in_rows)},
        "with_groups": dict(sorted(with_groups.items())),
        "largest": [{
            "id": r["transaction_id"], "time": r["timestamp"], "amount": int(r["amount_inr"]),
            "direction": "out" if r["from_account"] == acct else "in",
            "other": store.by_account.get(r["to_account"] if r["from_account"] == acct else r["from_account"]),
        } for r in largest],
    }


def timeline(store, pid):
    items = []
    for m in store.matched_records.get(pid, []):
        rec = store.records.get(m["record_id"], {})
        item = {
            "record_id": m["record_id"], "source": m["source"],
            "source_label": SOURCES.get(m["source"], m["source"].upper()),
            "time": rec.get("time"), "text": rec.get("text", ""), "name_in_record": m["name"],
            "field": m["field"], "reason": m["reason"], "note": None,
        }
        if m["source"] == "surveillance":
            other_field = "companion_name" if m["field"] == "subject_name" else "subject_name"
            other = store.surveillance_people.get(m["record_id"], {}).get(other_field)
            review = next((x for x in store.matches if x["record_id"] == m["record_id"]
                           and x["field"] == other_field and x["decision"] == "review"), None)
            if other:
                item["note"] = f"Seen with {store.people[other]['name']} ({other}), confirmed"
            elif review:
                c = review["candidates"]
                item["note"] = (f"Companion “{review['name']}” not resolved"
                                + (f" — possible: {', '.join(c)}" if c else " — no candidate"))
                item["unresolved"] = {"name": review["name"], "candidates": c}
        items.append(item)
    items.sort(key=lambda x: (x["time"] is None, x["time"] or "", x["record_id"]))
    return items


def possible_mentions(store, pid):
    """Records where this person is one of the candidates but no decision was made."""
    out = []
    for m in store.matches:
        if m["decision"] == "review" and pid in m["candidates"]:
            rec = store.records.get(m["record_id"], {})
            out.append({"record_id": m["record_id"], "source": m["source"],
                        "source_label": SOURCES.get(m["source"], m["source"].upper()),
                        "name_in_record": m["name"], "time": rec.get("time"), "text": rec.get("text", ""),
                        "candidates": m["candidates"], "reason": m["reason"]})
    return out


def lookalikes(store, pid, kind, touched):
    """Other people with the same role between the same groups (e.g. a second bridge)."""
    if not kind:
        return []
    out = []
    for row in store.results["rankings"].get("connector", []):
        other = row["person_id"]
        if other == pid:
            continue
        k2, t2 = role(store, other)
        if k2 == kind and set(t2) == set(touched):
            out.append({**store.person_summary(other), "score": row["score"]})
    return out


def incidents_near(store, pid):
    """Incidents preceded by a burst in a group this person belongs to or calls into."""
    out = []
    own = store.group_of.get(pid)
    touched = store.groups_touched(pid)
    for raw in store.results.get("incident_bursts", []):
        b = {"group": store.group_id(raw["group"]), "call_count": raw["call_count"], "start": raw["start"],
             "incident": store.incidents.get(raw["incident_id"])}
        if not b["incident"]:
            continue
        if b["group"] == own:
            hops = "member"
        elif b["group"] in touched:
            hops = "1 hop"
        else:
            continue
        out.append({"incident": b["incident"], "group": b["group"], "relation": hops,
                    "burst_calls": b["call_count"], "start": b["start"]})
    return out


def build_person(store, pid):
    if pid not in store.people:
        return None
    kind, touched = role(store, pid)
    ranking = store.results["rankings"].get("connector", [])
    rank = next((i for i, r in enumerate(ranking, 1) if r["person_id"] == pid), None)
    score = next((r["score"] for r in ranking if r["person_id"] == pid), None)
    contacts = contact_rows(store, pid)
    same = lookalikes(store, pid, kind, touched)
    return {
        **store.person_summary(pid),
        "role": kind,
        "flagged": kind == "bridge" and (score or 0) >= FLAG_SCORE,
        "groups_touched": touched,
        "connector": {"score": score, "rank": rank, "of": len(store.people)},
        "contacts": contacts,
        "call_total": sum(c["calls"] for c in contacts),
        "relay_calls": relay_calls(store, pid) if kind == "bridge" else None,
        "lookalikes": [{**o, "relay_calls": relay_calls(store, o["person_id"])} for o in same],
        "calls_by_day": calls_by_day(store, pid),
        "money": money(store, pid),
        "timeline": timeline(store, pid),
        "possible_mentions": possible_mentions(store, pid),
        "incidents": incidents_near(store, pid),
        "past_cases": [t for t in timeline(store, pid) if t["source"] == "criminal_history"],
        "cases": cases_for_person(store, pid),
    }
