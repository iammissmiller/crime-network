"""Link finder: how are two people connected, and what is the evidence on every step?"""

from .graph import shortest_routes
from .search import NAME_THRESHOLD, detect, similarity


class Ambiguous(Exception):
    def __init__(self, query, candidates):
        super().__init__(query)
        self.query = query
        self.candidates = candidates


def resolve(store, query):
    """Turn whatever the user typed (ID, phone, account, vehicle or exact name) into one person_id."""
    kind, value = detect(query)
    if kind == "person" and value in store.people:
        return value
    if kind in ("phone", "phone_or_account"):
        pid = store.by_phone.get(value) or store.by_phone.get(value[2:]) or store.by_account.get(value)
        if pid:
            return pid
    if kind == "account" and value in store.by_account:
        return store.by_account[value]
    if kind == "vehicle" and value in store.by_vehicle:
        return store.by_vehicle[value]
    if kind == "name":
        exact = [p for p, r in store.people.items() if r["name"].lower() == value.lower()]
        if len(exact) == 1:
            return exact[0]
        close = exact or [p for p, r in store.people.items() if similarity(value, r["name"]) >= NAME_THRESHOLD]
        if close:
            raise Ambiguous(query, [store.person_summary(p) for p in close])
    raise LookupError(f"No person found for “{query}”")


def hop_evidence(store, a, b):
    k = tuple(sorted((a, b)))
    first, last, ids = store.pair_call_dates.get(k, (None, None, []))
    transfers = sorted(store.pair_transfers.get(k, []), key=lambda t: t["time"])
    sightings = store.pair_sightings.get(k, [])
    calls = store.pair_calls.get(k, 0)
    kinds = [name for name, n in (("calls", calls), ("money", len(transfers)), ("sighting", len(sightings))) if n]
    return {
        "from": a, "to": b, "kinds": kinds,
        "calls": calls, "first_call": first, "last_call": last, "call_ids": ids,
        "transfers": transfers[:5], "transfer_count": len(transfers),
        "transfer_total": sum(t["amount"] for t in transfers),
        "sightings": sightings,
        "possible_sightings": store.pair_possible_sightings.get(k, []),
        "strength": calls + 25 * len(transfers) + 25 * len(sightings),
    }


def shared_context(store, a, b):
    pa, pb = store.people[a], store.people[b]
    ca, cb = store.contacts.get(a, set()), store.contacts.get(b, set())
    common = sorted(ca & cb)
    rec_a = {m["record_id"] for m in store.matched_records.get(a, [])}
    rec_b = {m["record_id"] for m in store.matched_records.get(b, [])}
    # an unresolved name in one person's sightings that looks like the other person
    lookalike_names = []
    for x, y in ((a, b), (b, a)):
        for m in store.matches:
            if m["source"] != "surveillance" or m["decision"] != "review":
                continue
            if m["record_id"] not in {r["record_id"] for r in store.matched_records.get(x, [])}:
                continue
            s = similarity(m["name"], store.people[y]["name"])
            if y in m["candidates"] or s >= 75:
                lookalike_names.append({"record_id": m["record_id"], "seen_with": x, "name": m["name"],
                                        "looks_like": y, "similarity": round(s), "candidate": y in m["candidates"]})
    common_groups = {store.group_of.get(c) for c in common} - {None}
    return {
        "same_city": pa["city"] if pa["city"] == pb["city"] else None,
        "cities": [pa["city"], pb["city"]],
        "groups": [store.group_of.get(a), store.group_of.get(b)],
        "common_contacts": [store.person_summary(c) for c in common],
        "common_contact_groups": sorted(common_groups),
        "records_naming_both": sorted(rec_a & rec_b),
        "lookalike_names": lookalike_names,
        "past_cases": {p: [m["record_id"] for m in store.matched_records.get(p, []) if m["source"] == "criminal_history"]
                       for p in (a, b)},
    }


def build_link(store, graph, source, target, limit=10):
    routes = shortest_routes(graph, source, target)
    ranked = []
    for route in routes:
        hops = [hop_evidence(store, x, y) for x, y in zip(route, route[1:])]
        kinds = sorted({k for h in hops for k in h["kinds"]})
        ranked.append({
            "people": [store.person_summary(p) for p in route],
            "hops": hops,
            "kinds": kinds,
            # a route is only as strong as its weakest step
            "strength": min(h["strength"] for h in hops) if hops else 0,
            "total": sum(h["strength"] for h in hops),
        })
    ranked.sort(key=lambda r: (-len(r["kinds"]), -r["strength"], -r["total"]))
    for i, r in enumerate(ranked, 1):
        r["position"] = i
    return {
        "from": store.person_summary(source),
        "to": store.person_summary(target),
        "backend": graph.name,
        "direct": len(routes) == 1 and len(routes[0]) == 2,
        "hops": (len(routes[0]) - 1) if routes else None,
        "route_count": len(routes),
        "routes": ranked[:limit],
        "shared": shared_context(store, source, target),
    }
