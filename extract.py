"""Milestone 1: pull entities out of FIR text."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent

# Indian mobile: optional +91, starts with 6-9, 10 digits, may be split 5+5
PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
# Vehicle: state, district (may end in a letter, as in DL 3C), series, number
VEHICLE = re.compile(r"\b[A-Z]{2}[\s-]?\d{1,2}[A-Z]?[\s-]?[A-Z]{1,3}[\s-]?\d{4}\b")
# Digits count as a bank account only if "account" or "A/c" comes first
ACCOUNT = re.compile(
    r"(?:account|a/c)(?:\s+(?:number|no\.?))?\s*:?\s*(\d{9,18})\b",
    re.IGNORECASE,
)

# spaCy label -> our entity type
SPACY_TYPES = {"PERSON": "PERSON", "ORG": "ORG", "GPE": "LOCATION", "LOC": "LOCATION"}


def extract_patterns(text):
    """Entities with a fixed shape. Values are cleaned so variants match."""
    found = []
    for m in PHONE.finditer(text):
        digits = re.sub(r"\D", "", m.group())[-10:]
        found.append({"type": "PHONE", "value": digits, "text": m.group()})
    for m in VEHICLE.finditer(text):
        plate = re.sub(r"[\s-]", "", m.group())
        found.append({"type": "VEHICLE", "value": plate, "text": m.group()})
    for m in ACCOUNT.finditer(text):
        found.append({"type": "ACCOUNT", "value": m.group(1), "text": m.group(1)})
    for item in found:
        item["method"] = "regex"
    return found


def extract_names(doc):
    """People, organisations and places found by spaCy's trained model."""
    return [
        {"type": SPACY_TYPES[e.label_], "value": e.text, "text": e.text, "method": "spacy"}
        for e in doc.ents
        if e.label_ in SPACY_TYPES
    ]


def add_rules(nlp):
    """Hand-written rules that override the model where they match."""
    ruler = nlp.add_pipe("entity_ruler", after="ner", config={"overwrite_ents": True})
    places = ["Karol Bagh", "Lajpat Nagar", "Rohini", "Saket", "Pune", "Gurugram"]
    ruler.add_patterns([{"label": "GPE", "pattern": p} for p in places])
    # Capitalised words ending in a business word form an organisation
    ruler.add_patterns([{"label": "ORG", "pattern": [
        {"TEXT": {"REGEX": "^[A-Z]"}, "OP": "+"},
        {"TEXT": {"IN": ["Traders", "Logistics", "Couriers"]}},
    ]}])


def main():
    import spacy

    model = sys.argv[2] if len(sys.argv) > 2 else "en_core_web_sm"
    nlp = spacy.load(model)
    add_rules(nlp)
    name = sys.argv[1] if len(sys.argv) > 1 else "firs.json"
    firs = json.loads((HERE / name).read_text(encoding="utf-8"))

    results = []
    for fir in firs:
        patterns = extract_patterns(fir["text"])
        # Drop "names" that are only a piece of a pattern match, such as "MH"
        names = [n for n in extract_names(nlp(fir["text"]))
                 if not any(n["text"] in p["text"] for p in patterns)]
        entities = names + patterns
        print(f"\n{fir['id']}")
        for e in entities:
            print(f"  {e['type']:<9} {e['value']}  ({e['method']})")
            # fir_id is the evidence: it records where each entity came from
            results.append({"fir_id": fir["id"], **e})

    out = HERE / "entities.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved {len(results)} entities to {out.name}")


if __name__ == "__main__":
    main()
