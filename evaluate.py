"""Compare extracted entities with the expected answers."""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
PATTERN_TYPES = {"PHONE", "VEHICLE", "ACCOUNT"}


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def report(label, expected, found):
    # & keeps what is in both, counting repeated mentions correctly
    correct = sum((expected & found).values())
    n_found = sum(found.values())
    n_expected = sum(expected.values())
    precision = correct / n_found if n_found else 0
    recall = correct / n_expected if n_expected else 0
    total = precision + recall
    f1 = 2 * precision * recall / total if total else 0
    print(f"{label:<9} precision {precision:.1%} ({correct}/{n_found})  "
          f"recall {recall:.1%} ({correct}/{n_expected})  F1 {f1:.1%}")


def subset(counts, is_pattern):
    return Counter({k: v for k, v in counts.items()
                    if (k[1] in PATTERN_TYPES) == is_pattern})


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: python evaluate.py <answers.json> <results.json>")

    # Each entity is identified by (report id, type, value)
    expected = Counter(
        (fir["id"], kind, value)
        for fir in load(sys.argv[1])
        for kind, value in fir["expected"]
    )
    found = Counter(
        (e["fir_id"], e["type"], e["value"]) for e in load(sys.argv[2])
    )

    report("All", expected, found)
    report("Patterns", subset(expected, True), subset(found, True))
    report("Names", subset(expected, False), subset(found, False))

    print("\nWrong (found but not expected):")
    for item in sorted((found - expected).elements()):
        print("  ", *item)
    print("\nMissed (expected but not found):")
    for item in sorted((expected - found).elements()):
        print("  ", *item)


if __name__ == "__main__":
    main()
