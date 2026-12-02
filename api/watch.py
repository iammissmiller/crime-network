"""Watchlist: replay activity of watched people after a chosen date.

The data is a fixed January 2026 snapshot, so "new" means "after the date the officer picked"
(default: the start of the data). On live data the same rules would run as records arrive.
"""

from collections import Counter

from .link import resolve
from .overview import FLAG_SCORE, role
from . import storage

BIG_TRANSFER = 40_000
DATA_START = "2026-01-01"


def flagged_people(store):
    out = set()
    for row in store.results["rankings"].get("connector", []):
        kind, _ = role(store, row["person_id"])
        if kind == "bridge" and row["score"] >= FLAG_SCORE:
            out.add(row["person_id"])
    return out


def alerts_for(store, pid, since, cases=None):
    """Events involving pid at or after `since` (ISO date), most serious and newest first."""
    alerts = []
    flagged = flagged_people(store)
    calls = [c for c in store.calls_by_person.get(pid, []) if c[0] >= since]
    # first call after `since` to someone in a dense group or to a flagged bridge
    first_seen = {}
    earlier = {o for t, o, _ in store.calls_by_person.get(pid, []) if t < since}
    for t, other, cid in calls:
        if other in first_seen:
            continue
        first_seen[other] = (t, cid)
        risky = other in flagged or other in store.group_of
        if other not in earlier and risky:
            why = "a flagged bridge" if other in flagged else f"a member of {store.group_of[other]}"
            alerts.append({"time": t, "level": "medium", "kind": "new contact", "record": cid, "other": other,
                           "text": f"First call with {store.people[other]['name']} ({other}), {why}"})
    # busy days: three times their usual daily calls
    per_day = Counter(t[:10] for t, _, _ in store.calls_by_person.get(pid, []))
    if per_day:
        usual = sum(per_day.values()) / len(per_day)
        for day, n in per_day.items():
            if day >= since[:10] and n >= max(10, 3 * usual):
                alerts.append({"time": day + "T23:59:59+00:00", "level": "medium", "kind": "busy day",
                               "record": None, "other": None, "text": f"{n} calls in one day (usual ≈ {usual:.0f})"})
    # money
    acct = store.people[pid]["account"]
    for r in store.transactions:
        if r["timestamp"] < since or acct not in (r["from_account"], r["to_account"]):
            continue
        out = r["from_account"] == acct
        other = store.by_account.get(r["to_account"] if out else r["from_account"])
        amount = int(r["amount_inr"])
        in_group = other in store.group_of or other in flagged
        if in_group:  # money with a dense-group member or a flagged bridge; big amounts are high
            who = f"{store.people[other]['name']} ({other})"
            alerts.append({"time": r["timestamp"], "level": "high" if amount >= BIG_TRANSFER else "medium",
                           "kind": "money", "record": r["transaction_id"], "other": other,
                           "text": f"{'Sent' if out else 'Received'} ₹{amount:,} {'to' if out else 'from'} {who}"})
    # sightings and cases
    for m in store.matched_records.get(pid, []):
        rec = store.records.get(m["record_id"], {})
        if m["source"] == "surveillance" and rec.get("time") and rec["time"] >= since:
            alerts.append({"time": rec["time"], "level": "medium", "kind": "sighting", "record": m["record_id"],
                           "other": None, "text": rec["text"]})
    for c in cases or []:
        if c["reported_at"] >= since:
            alerts.append({"time": c["reported_at"], "level": "high" if c["named"] else "medium", "kind": "case",
                           "record": c["case_id"], "other": None,
                           "text": f"{c['crime_type'].title()} in {c['city']} ({c['station_id']}): {c['how']}"})
    rank = {"high": 0, "medium": 1}
    alerts.sort(key=lambda a: a["time"], reverse=True)
    alerts.sort(key=lambda a: rank[a["level"]])
    return alerts


def watchlist(store):
    from .cases import cases_for_person

    out = []
    for w in storage.watched():
        pid = w["person_id"]
        if pid not in store.people:
            continue
        alerts = alerts_for(store, pid, w["since"], cases_for_person(store, pid))
        out.append({**w, **store.person_summary(pid), "role": role(store, pid)[0],
                    "alert_count": len(alerts), "high": sum(a["level"] == "high" for a in alerts),
                    "alerts": alerts[:40]})
    return {"items": out, "total_alerts": sum(i["alert_count"] for i in out),
            "high_alerts": sum(i["high"] for i in out), "data_start": DATA_START}


def add(store, query, reason, since, officer):
    pid = resolve(store, query)  # raises Ambiguous / LookupError
    since = (since or DATA_START)[:10]
    storage.watch(pid, query, reason, since, officer)
    return pid
