"""Overview screen: everything comes from Stage 5 results, nothing is recomputed."""

from collections import Counter

# A connector score at or above this marks a bridge as flagged and puts bridges/hubs on the web.
FLAG_SCORE = 0.4


def role(store, person_id):
    """bridge = contacts reach exactly two groups it is not part of; hub = three or more.

    Group members are not bridges or hubs: their calls into other groups are background noise.
    """
    touched = store.groups_touched(person_id)
    if person_id in store.group_of:
        return None, touched
    if len(touched) >= 3:
        return "hub", touched
    if len(touched) == 2:
        return "bridge", touched
    return None, touched


def key_persons(store, method="connector", limit=5):
    ranking = store.results["rankings"].get(method, [])[:limit]
    if not ranking:
        return []
    leader = ranking[0]["score"]
    out = []
    for pos, row in enumerate(ranking, 1):
        pid = row["person_id"]
        kind, touched = role(store, pid)
        out.append({
            **store.person_summary(pid),
            "position": pos,
            "score": row["score"],
            "gap": round(leader - row["score"], 4),
            "role": kind,
            "groups_touched": touched,
            "flagged": kind == "bridge" and method == "connector" and row["score"] >= FLAG_SCORE,
        })
    return out


def burst_histogram(store, members, day):
    """Calls inside one group per 30-minute slot on one UTC day (48 slots)."""
    phones = {store.people[p]["phone"] for p in members}
    bins = [0] * 48
    for r in store.calls:
        t = r["timestamp"]
        if t.startswith(day) and r["caller_phone"] in phones and r["callee_phone"] in phones:
            bins[int(t[11:13]) * 2 + int(t[14:16]) // 30] += 1
    return bins


def bursts(store):
    linked = {}
    for b in store.results.get("incident_bursts", []):
        linked[(store.group_id(b["group"]), b["start"][:16])] = b["incident_id"]
    out = []
    for b in store.results.get("bursts", []):
        gid = store.group_id(b["group"])
        incident_id = linked.get((gid, b["start"][:16]))
        if incident_id is None:  # incident-aligned windows are rounded; match on the same day and group
            for (g, start), iid in linked.items():
                if g == gid and start[:10] == b["start"][:10]:
                    incident_id = iid
        incident = store.incidents.get(incident_id) if incident_id else None
        out.append({
            "group": gid,
            "start": b["start"],
            "end": b["end"],
            "call_count": b["call_count"],
            "call_ids": b["call_ids"],
            "incident": incident,
            "histogram": burst_histogram(store, b["group"], b["start"][:10]),
        })
    out.sort(key=lambda x: (x["incident"] is None, -x["call_count"]))
    return out


def cycles(store):
    kept = {tuple(c["transaction_ids"]) for c in store.results.get("amount_filtered_cycles", [])}
    out = []
    for c in store.results.get("cycles", []):
        people = [store.by_account.get(a) for a in c["accounts"][:-1]]
        out.append({
            "people": [store.person_summary(p) if p else None for p in people],
            "accounts": c["accounts"],
            "transaction_ids": c["transaction_ids"],
            "amounts_inr": c["amounts_inr"],
            "span_seconds": c["span_seconds"],
            "kept": tuple(c["transaction_ids"]) in kept,
        })
    out.sort(key=lambda x: not x["kept"])
    return out


SCORECARD_TASKS = [
    ("Find the bridge", [("call_volume", "Call volume"), ("pagerank", "PageRank"),
                         ("betweenness", "Betweenness"), ("connector", "Connector score")]),
    ("Find the burst", [("bursts", "Any 30-min burst"), ("incident_bursts", "Burst before incident")]),
    ("Find the loop", [("cycles", "Any 1-hour cycle"), ("amount_filtered_cycles", "Cycle ≥ ₹40,000")]),
]


def scorecard(store):
    card = store.results.get("scorecard")
    if not card:
        return None
    out = []
    for task, methods in SCORECARD_TASKS:
        rows = []
        for key, label in methods:
            m = card.get(key)
            if not m:
                continue
            found = m["hits"] > 0
            grade = "missed" if not found else ("clean" if m["false_alarms"] == 0 else "found")
            rows.append({"method": key, "label": label, "found": found,
                         "false_alarms": m["false_alarms"], "grade": grade})
        out.append({"task": task, "methods": rows})
    return out


def incident_case(store, incident_id):
    from .cases import NoCases, linker

    try:
        return next((cid for cid, c in linker(store).cases.items() if c["incident_id"] == incident_id), None)
    except NoCases:
        return None


def build_overview(store):
    persons = key_persons(store)
    bridges = [p for p in persons if p["role"] == "bridge" and p["score"] >= FLAG_SCORE]
    hubs = [p for p in persons if p["role"] == "hub" and p["score"] >= FLAG_SCORE]
    burst_list = bursts(store)
    cycle_list = cycles(store)
    groups = []
    burst_groups = {b["group"]: b for b in burst_list}
    for gid, members in store.groups.items():
        b = burst_groups.get(gid)
        groups.append({
            "id": gid,
            "size": len(members),
            "members": [{"person_id": p, "name": store.people[p]["name"]} for p in members],
            "cities": Counter(store.people[p]["city"] for p in members).most_common(3),
            "burst": bool(b),
            "incident": b["incident"]["incident_id"] if b and b["incident"] else None,
            "case_id": incident_case(store, b["incident"]["incident_id"]) if b and b["incident"] else None,
        })
    alerts = (sum(1 for b in burst_list if b["incident"]) + sum(1 for c in cycle_list if c["kept"])
              + (1 if any(p["flagged"] for p in persons) else 0))
    return {
        "totals": {
            "people": store.results["people"],
            "calls": store.results["calls"],
            "transfers": store.results["transfers"],
            "links": len(store.results.get("person_links", [])),
            "groups": len(groups),
            "to_review": store.review_count,
            "alerts": alerts,
        },
        "groups": groups,
        "bridges": [{"person_id": p["person_id"], "name": p["name"], "groups": list(p["groups_touched"]),
                     "flagged": p["flagged"]} for p in bridges],
        "hubs": [{"person_id": p["person_id"], "name": p["name"]} for p in hubs],
        "key_persons": persons,
        "rankings": {m: (persons if m == "connector" else key_persons(store, m))
                     for m in ("connector", "betweenness", "pagerank", "call_volume")},
        "bursts": burst_list,
        "cycles": cycle_list,
        "scorecard": scorecard(store),
    }
