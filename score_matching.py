"""Score matches.json against the answer key and compare it with simple baselines."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

from match import DATA, load_mentions, load_registry, match_all

COLUMNS = ("correct", "wrong", "review", "unmatched", "not_found")


def load_answers(directory):
    """(record ID, field) -> the person that name really refers to."""
    truth = json.loads((directory / "ground_truth.json").read_text(encoding="utf-8"))
    answers = {
        (record_id, "report"): value["person_id"]
        for record_id, value in truth["fir_person_mentions"].items()
    }
    for record_id, fields in truth["additional_source_person_matches"].items():
        for field, person_id in fields.items():
            field = "report" if field == "person_mention" else field
            answers[(record_id, field)] = person_id
    return answers


def source_of(record_id):
    prefixes = {"SYN-FIR": "fir", "SYN-SURV": "surveillance", "SYN-SOC": "social_media",
                "SYN-HIST": "criminal_history", "SYN-INT": "intelligence"}
    return prefixes[record_id.rsplit("-", 1)[0]]


def outcome(results, true_id):
    """Judge one expected mention. Any wrong match counts as wrong."""
    matched = [r["person_id"] for r in results if r["decision"] == "matched"]
    if any(person_id != true_id for person_id in matched):
        return "wrong"
    if matched:
        return "correct"
    if any(r["decision"] == "review" for r in results):
        return "review"
    return "unmatched" if results else "not_found"


def score(results, answers):
    grouped = {}
    for result in results:
        grouped.setdefault((result["record_id"], result["field"]), []).append(result)
    counts = {}
    for key, true_id in answers.items():
        counts.setdefault(source_of(key[0]), Counter())[outcome(grouped.get(key, []), true_id)] += 1
    return counts, grouped


def exact_baseline(mentions, people, use_city):
    """Match only when exactly one person has exactly this name (and city)."""
    index = {}
    for person_id, person in people.items():
        index.setdefault(person["name"].lower(), []).append(person_id)
    results = []
    for item in mentions:
        candidates = index.get(item["name"].lower(), [])
        if use_city and item["cities"]:
            candidates = [p for p in candidates if people[p]["city"] in item["cities"]]
        choice = "matched" if len(candidates) == 1 else "review" if candidates else "unmatched"
        results.append({
            "record_id": item["record_id"], "field": item["field"], "decision": choice,
            "person_id": candidates[0] if choice == "matched" else None,
        })
    return results


def without_some_people(people, owners, share=0.10):
    """Pretend a tenth of the people were never registered."""
    gone = set(random.Random(0).sample(sorted(people), int(len(people) * share)))
    return (
        {key: value for key, value in people.items() if key not in gone},
        {key: value for key, value in owners.items() if value not in gone},
    )


def row(label, counts):
    total = sum(counts[c] for c in COLUMNS)
    automatic = counts["correct"] + counts["wrong"]
    precision = f"{counts['correct'] / automatic:.1%}" if automatic else "-"
    found = f"{counts['correct'] / total:.1%}" if total else "-"
    values = "".join(f"{counts[c]:>10}" for c in COLUMNS)
    print(f"{label:<20}{total:>7}{values}{precision:>11}{found:>9}")


def header(title):
    print(f"\n{title}")
    names = "".join(f"{c:>10}" for c in COLUMNS)
    print(f"{'':<20}{'total':>7}{names}{'precision':>11}{'solved':>9}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=DATA)
    directory = parser.parse_args().data
    answers = load_answers(directory)
    people, owners = load_registry(directory)
    mentions = load_mentions(directory)
    results = json.loads((directory / "matches.json").read_text(encoding="utf-8"))
    counts, grouped = score(results, answers)

    header("Our matcher, by source")
    for source in sorted(counts):
        row(source, counts[source])
    header("Compared with simple baselines")
    methods = {
        "exact name": exact_baseline(mentions, people, use_city=False),
        "exact name + city": exact_baseline(mentions, people, use_city=True),
        "our matcher": results,
    }
    for label, method_results in methods.items():
        total = sum(score(method_results, answers)[0].values(), Counter())
        row(label, total)

    header("Stress test: 10% of people missing from the registry")
    smaller, smaller_owners = without_some_people(people, owners)
    stressed = match_all(mentions, smaller, smaller_owners)
    row("our matcher", sum(score(stressed, answers)[0].values(), Counter()))

    in_review = [(k, v) for k, v in answers.items() if outcome(grouped.get(k, []), v) == "review"]
    listed = sum(any(v in r["candidates"] for r in grouped[k]) for k, v in in_review)
    print(f"\nReview cases that list the right person: {listed} of {len(in_review)}")

    wrong = [(k, v) for k, v in answers.items() if outcome(grouped.get(k, []), v) == "wrong"]
    print(f"Wrong matches (first 10 of {len(wrong)}):")
    for key, true_id in wrong[:10]:
        for r in grouped[key]:
            if r["decision"] == "matched":
                print(f"  {key[0]}  '{r['name']}' -> {r['person_id']}, "
                      f"correct {true_id} ({people[true_id]['name']}): {r['reason']}")


if __name__ == "__main__":
    main()
