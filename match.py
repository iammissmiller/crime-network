"""Stage 3: decide which registry person each name in a record refers to.

Reads the source records and people.csv. It never reads ground_truth.json.
"""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from rapidfuzz import fuzz

DATA = Path(__file__).parent / "data"
NAME_AGREE = 85  # identifier found: how similar the owner's name must be
NAME_CLOSE = 92  # no identifier: how similar a name must be to count at all
ID_COLUMNS = {"PHONE": "phone", "ACCOUNT": "account", "VEHICLE": "vehicle"}


def similarity(first, second):
    """0 to 100, where 100 means the same spelling (capitals ignored)."""
    return fuzz.ratio(first.lower(), second.lower())


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_registry(directory):
    """Return people by ID, and the owner of every phone, account and vehicle."""
    rows = read_csv(directory / "people.csv")
    people = {row["person_id"]: row for row in rows}
    owners = {
        (kind, row[column]): row["person_id"]
        for row in rows for kind, column in ID_COLUMNS.items()
    }
    return people, owners


def mention(source, record_id, field, name, cities=(), identifiers=()):
    """One name in one record, with whatever other clues that record gives."""
    return {
        "source": source, "record_id": record_id, "field": field, "name": name,
        "cities": list(cities), "identifiers": list(identifiers),
    }


def report_mentions(source, path):
    """Group the extractor's output by report, then list each person found."""
    reports = {}
    for entity in json.loads(path.read_text(encoding="utf-8")):
        reports.setdefault(entity["fir_id"], []).append(entity)
    found = []
    for record_id, entities in reports.items():
        cities = [e["value"] for e in entities if e["type"] == "LOCATION"]
        identifiers = [(e["type"], e["value"]) for e in entities if e["type"] in ID_COLUMNS]
        found.extend(
            mention(source, record_id, "report", e["value"], cities, identifiers)
            for e in entities if e["type"] == "PERSON"
        )
    return found


def table_mentions(directory):
    """Read the names from the three CSV sources."""
    found = []
    for row in read_csv(directory / "surveillance.csv"):
        plate = re.sub(r"[^A-Z0-9]", "", row["vehicle_registration"])
        # The vehicle and location belong to the subject, not the companion.
        found.append(mention("surveillance", row["record_id"], "subject_name",
                             row["subject_name"], [row["location"]], [("VEHICLE", plate)]))
        found.append(mention("surveillance", row["record_id"], "companion_name",
                             row["companion_name"]))
    for row in read_csv(directory / "social_media.csv"):
        found.append(mention("social_media", row["record_id"], "display_name",
                             row["display_name"], [row["location"]]))
    for row in read_csv(directory / "criminal_history.csv"):
        found.append(mention("criminal_history", row["record_id"], "name",
                             row["name"], [row["location"]]))
    return found


def decision(item, outcome, reason, person_id=None, candidates=()):
    return {
        "source": item["source"], "record_id": item["record_id"], "field": item["field"],
        "name": item["name"], "decision": outcome, "person_id": person_id,
        "candidates": sorted(candidates), "reason": reason,
    }


def match_by_identifier(item, people, owners):
    """Use a phone, account or vehicle. Returns None if the registry knows none."""
    evidence = {}
    for kind, value in item["identifiers"]:
        owner = owners.get((kind, value))
        if owner:
            evidence.setdefault(owner, []).append(f"{kind} {value}")
    if not evidence:
        return None
    agreeing = [p for p in evidence if similarity(item["name"], people[p]["name"]) >= NAME_AGREE]
    if len(agreeing) == 1:
        person = agreeing[0]
        score = similarity(item["name"], people[person]["name"])
        reason = (f"{', '.join(evidence[person])} is registered to {person}; "
                  f"name similarity {score:.0f}")
        return decision(item, "matched", reason, person)
    return decision(item, "review", "identifier owner and name do not clearly agree",
                    candidates=evidence)


def match_by_name(item, people):
    """Use the name, narrowed by city when the record has one."""
    scored = [
        (similarity(item["name"], person["name"]), person_id)
        for person_id, person in people.items()
        if not item["cities"] or person["city"] in item["cities"]
    ]
    best = max((score for score, _ in scored), default=0)
    if best < NAME_CLOSE:
        return decision(item, "unmatched", "no registry name is close enough")
    candidates = [person_id for score, person_id in scored if score == best]
    clues = "name and city" if item["cities"] else "name only"
    if len(candidates) > 1:
        return decision(item, "review", f"{len(candidates)} people fit the {clues}",
                        candidates=candidates)
    if not item["cities"]:
        return decision(item, "review", "one person fits, but a name alone is weak evidence",
                        candidates=candidates)
    return decision(item, "matched", f"only person fitting the {clues}; name similarity {best:.0f}",
                    candidates[0], candidates)


def match_one(item, people, owners):
    by_identifier = match_by_identifier(item, people, owners)
    if by_identifier:
        return by_identifier
    by_name = match_by_name(item, people)
    # An unknown identifier hints that this may be someone outside the registry.
    if item["identifiers"] and by_name["decision"] == "matched":
        return decision(item, "review", "name fits, but the identifier is not in the registry",
                        candidates=by_name["candidates"])
    return by_name


def match_all(mentions, people, owners):
    return [match_one(item, people, owners) for item in mentions]


def load_mentions(directory):
    mentions = table_mentions(directory)
    for source, filename in (("fir", "fir_entities.json"),
                             ("intelligence", "intelligence_entities.json")):
        path = directory / filename
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run extract.py first and copy entities.json there.")
        mentions.extend(report_mentions(source, path))
    return mentions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=DATA)
    directory = parser.parse_args().data
    people, owners = load_registry(directory)
    results = match_all(load_mentions(directory), people, owners)
    out = directory / "matches.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    counts = Counter(r["decision"] for r in results)
    print(f"Mentions: {len(results)}")
    for name in ("matched", "review", "unmatched"):
        print(f"  {name:<10} {counts[name]}")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
