"""Case linking screen: police cases across stations (Stage 7 logic in link_cases.py)."""

from collections import defaultdict
from functools import lru_cache

from link_cases import CITY_COORDS, THRESHOLD, WEIGHTS, CaseLinker, read_csv

FACTOR_LABELS = {"type": "Crime type", "method": "Method (words)", "time": "Days apart",
                 "hour": "Time of day", "place": "Distance", "people": "Same person / crew"}


class NoCases(Exception):
    pass


@lru_cache(maxsize=1)
def _linker(root):
    from pathlib import Path

    path = Path(root) / "data" / "cases.csv"
    if not path.exists():
        raise NoCases("data/cases.csv is missing — run `python generate.py` to create the case register")
    import json

    results = json.loads((Path(root) / "stage5_results.json").read_text(encoding="utf-8"))
    return CaseLinker(read_csv(path), read_csv(Path(root) / "data" / "people.csv"), results)


def linker(store):
    return _linker(str(store.root))


def case_card(store, L, cid):
    c = L.cases[cid]
    return {
        "case_id": cid, "station_id": c["station_id"], "city": c["city"], "reported_at": c["reported_at"],
        "crime_type": c["crime_type"], "description": c["description"], "status": c["status"],
        "incident_id": c["incident_id"] or None,
        "suspects": [{"via": kind, "value": value, **store.person_summary(pid)} for kind, value, pid in L.suspects(c)],
        "groups": L.case_groups(c),
        "coords": CITY_COORDS.get(c["city"]),
    }


def list_cases(store, city=None, crime_type=None):
    L = linker(store)
    out = []
    for cid, c in L.cases.items():
        if city and c["city"] != city or crime_type and c["crime_type"] != crime_type:
            continue
        card = case_card(store, L, cid)
        card["linked"] = len(L.series(cid))
        out.append(card)
    out.sort(key=lambda c: (c["incident_id"] is None, -c["linked"], c["reported_at"]))
    return {"cases": out, "cities": sorted(CITY_COORDS), "types": sorted({c["crime_type"] for c in L.cases.values()})}


def build_case(store, cid):
    L = linker(store)
    if cid not in L.cases:
        return None
    anchor = case_card(store, L, cid)
    similar = []
    for r in L.similar(cid, 10):
        similar.append({**r, "case": case_card(store, L, r["case_id"])})
    linked = [s for s in similar if s["linked"]]
    series_cards = [anchor] + [s["case"] for s in linked]

    # people named in more than one case of the series, and crews tied to several cases
    named = defaultdict(list)
    for card in series_cards:
        for s in card["suspects"]:
            named[s["person_id"]].append(card["case_id"])
    crews = defaultdict(list)
    for card in series_cards:
        for g in card["groups"]:
            crews[g].append(card["case_id"])
    suspects = []
    for pid, cases in named.items():
        suspects.append({**store.person_summary(pid), "cases": cases, "how": "named in the case"})
    for g, cases in crews.items():
        if len(cases) < 2:
            continue
        for pid in store.groups.get(g, []):
            if pid not in named:
                suspects.append({**store.person_summary(pid), "cases": cases, "how": f"member of {g}, tied to these cases"})
    suspects.sort(key=lambda s: (s["how"] != "named in the case", -len(s["cases"]), s["person_id"]))
    lead = None
    if crews:
        g, cases = max(crews.items(), key=lambda kv: len(kv[1]))
        if len(cases) >= 2:
            lead = {"group": g, "cases": cases, "size": len(store.groups.get(g, [])),
                    "cities": sorted({L.cases[c]["city"] for c in cases})}
    return {
        "case": anchor,
        "similar": similar,
        "linked_count": len(linked),
        "suspects": suspects,
        "lead": lead,
        "board": [{k: card[k] for k in ("case_id", "station_id", "city", "reported_at", "crime_type", "status")}
                  for card in series_cards],
        "weights": WEIGHTS, "threshold": THRESHOLD, "labels": FACTOR_LABELS,
        "coords": CITY_COORDS,
    }


def cases_for_person(store, pid):
    """Cases where this person is a named suspect, or their dense group is tied to the case."""
    try:
        L = linker(store)
    except NoCases:
        return []
    group = store.group_of.get(pid)
    out = []
    for cid, c in L.cases.items():
        named = [kind for kind, _, p in L.suspects(c) if p == pid]
        groups = L.case_groups(c)
        if named:
            how = f"named as suspect ({', '.join(named)})"
        elif group and group in groups:
            how = f"their group {group}: {groups[group]}"
        else:
            continue
        out.append({"case_id": cid, "city": c["city"], "station_id": c["station_id"], "reported_at": c["reported_at"],
                    "crime_type": c["crime_type"], "how": how, "named": bool(named)})
    out.sort(key=lambda x: (not x["named"], x["reported_at"]))
    return out
