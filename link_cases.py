"""Stage 7: link police cases across stations.

For a case, every other case gets a similarity score built from five clues:
  crime type   same type of crime
  method       how it was done (TF-IDF cosine of the descriptions)
  time         days apart (closer = higher)
  hour         time of day (crews keep their habits: a noon crew rarely strikes at 2 a.m.)
  place        distance between the cities (crews travel, so this counts little)
  people       a suspect phone/vehicle/account belongs to the same person or the same
               dense call group (from Stage 5), or the case is an incident preceded by a
               burst in that group

Run:
  python link_cases.py SYN-CASE-0025            similar cases for one case
  python link_cases.py --score                  score the planted series (reads the answer key)
  python link_cases.py --seeds 52 53 54         benchmark on freshly generated datasets
"""

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
WEIGHTS = {"type": 0.15, "method": 0.35, "time": 0.10, "hour": 0.15, "place": 0.05, "people": 0.20}
THRESHOLD = 0.45  # chosen on seeds 52-61, checked on 62-71 (see PROGRESS.md)
TIME_SCALE_DAYS = 10
CITY_COORDS = {  # approximate city centres (lat, lon)
    "Delhi": (28.61, 77.21), "Mumbai": (19.08, 72.88), "Pune": (18.52, 73.86), "Jaipur": (26.91, 75.79),
    "Surat": (21.17, 72.83), "Lucknow": (26.85, 80.95), "Kochi": (9.93, 76.27), "Hyderabad": (17.39, 78.49),
    "Ludhiana": (30.90, 75.85), "Gurugram": (28.46, 77.03),
}
STOPWORDS = set("""a an the and or of to in on at by for from with was were is are be been it its this that
their they them while into out up as after before about within under over no not one two three four five
who which what when where all any some""".split())


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def tokens(text):
    words = re.findall(r"[a-z]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOPWORDS]


def km(a, b):
    (la1, lo1), (la2, lo2) = CITY_COORDS.get(a, (0, 0)), CITY_COORDS.get(b, (0, 0))
    p1, p2 = math.radians(la1), math.radians(la2)
    d = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(d))


def name_groups(dense_groups):
    """Same naming as the web app: G1.. ordered by each group's lowest person ID."""
    ordered = sorted((sorted(g) for g in dense_groups), key=lambda g: g[0])
    return {f"G{i + 1}": g for i, g in enumerate(ordered)}


class CaseLinker:
    def __init__(self, cases, people, results):
        self.cases = {c["case_id"]: c for c in cases}
        self.people = {p["person_id"]: p for p in people}
        self.by_phone = {p["phone"]: p["person_id"] for p in people}
        self.by_account = {p["account"]: p["person_id"] for p in people}
        self.by_vehicle = {p["vehicle"]: p["person_id"] for p in people}
        self.groups = name_groups(results.get("dense_groups", []))
        self.group_of = {p: g for g, members in self.groups.items() for p in members}
        self.incident_group = {}
        for b in results.get("incident_bursts", []):
            key = set(b["group"])
            gid = next((g for g, m in self.groups.items() if set(m) == key), None)
            if gid:
                self.incident_group[b["incident_id"]] = gid
        self._vectors()

    def _vectors(self):
        docs = {cid: Counter(tokens(c["description"])) for cid, c in self.cases.items()}
        df = Counter(w for d in docs.values() for w in d)
        n = len(docs)
        self.vec = {}
        for cid, d in docs.items():
            v = {w: tf * math.log((1 + n) / (1 + df[w])) for w, tf in d.items()}
            norm = math.sqrt(sum(x * x for x in v.values())) or 1
            self.vec[cid] = {w: x / norm for w, x in v.items()}

    def suspects(self, case):
        out = []
        phone = re.sub(r"\D", "", case["suspect_phone"])[-10:]
        if phone in self.by_phone:
            out.append(("phone", case["suspect_phone"], self.by_phone[phone]))
        vehicle = re.sub(r"[^A-Z0-9]", "", case["suspect_vehicle"].upper())
        if vehicle in self.by_vehicle:
            out.append(("vehicle", case["suspect_vehicle"], self.by_vehicle[vehicle]))
        if case["suspect_account"] in self.by_account:
            out.append(("account", case["suspect_account"], self.by_account[case["suspect_account"]]))
        return out

    def case_groups(self, case):
        """Dense groups tied to a case, and why."""
        out = {}
        for kind, value, pid in self.suspects(case):
            g = self.group_of.get(pid)
            if g:
                out[g] = f"suspect {kind} {value} belongs to {pid}, a member of {g}"
        g = self.incident_group.get(case.get("incident_id", ""))
        if g:
            out[g] = f"{g} had a call burst just before incident {case['incident_id']}"
        return out

    def compare(self, a_id, b_id):
        a, b = self.cases[a_id], self.cases[b_id]
        va, vb = self.vec[a_id], self.vec[b_id]
        method = sum(x * vb.get(w, 0) for w, x in va.items())
        days = abs((datetime.fromisoformat(a["reported_at"]) - datetime.fromisoformat(b["reported_at"])).total_seconds()) / 86400
        distance = km(a["city"], b["city"])
        ha = datetime.fromisoformat(a["reported_at"]); hb = datetime.fromisoformat(b["reported_at"])
        diff = abs((ha.hour * 60 + ha.minute) - (hb.hour * 60 + hb.minute)) / 60
        hours = min(diff, 24 - diff)
        sa, sb = self.suspects(a), self.suspects(b)
        same_person = sorted({p for _, _, p in sa} & {p for _, _, p in sb})
        ga, gb = self.case_groups(a), self.case_groups(b)
        same_group = sorted(set(ga) & set(gb))
        shared_words = sorted(set(va) & set(vb), key=lambda w: -(va[w] * vb[w]))[:6]
        factors = {
            "type": 1.0 if a["crime_type"] == b["crime_type"] else 0.0,
            "method": round(method, 3),
            "time": round(math.exp(-days / TIME_SCALE_DAYS), 3),
            "hour": round(math.exp(-hours / 3), 3),
            "place": round(max(0.0, 1 - distance / 2000), 3),
            "people": 1.0 if same_person or same_group else 0.0,
        }
        score = sum(WEIGHTS[k] * v for k, v in factors.items())
        return {
            "case_id": b_id, "score": round(score, 3), "linked": score >= THRESHOLD, "factors": factors,
            "days_apart": round(days, 1), "hours_apart": round(hours, 1), "km_apart": round(distance), "shared_words": shared_words,
            "same_person": same_person, "same_group": same_group,
            "why_group": {g: [ga[g], gb[g]] for g in same_group},
        }

    def similar(self, case_id, limit=None):
        out = [self.compare(case_id, other) for other in self.cases if other != case_id]
        out.sort(key=lambda r: -r["score"])
        return out[:limit] if limit else out

    def series(self, case_id):
        return [r["case_id"] for r in self.similar(case_id) if r["linked"]]


# ---------- answer-key scoring (same style as Stage 5) ----------

def methods(linker, anchor):
    """Three ways to pick linked cases, to show what each clue adds."""
    rows = linker.similar(anchor)
    a = linker.cases[anchor]
    return {
        "type_and_time": [r["case_id"] for r in rows if linker.cases[r["case_id"]]["crime_type"] == a["crime_type"]
                          and r["days_apart"] <= 10],
        "method_text": [r["case_id"] for r in rows if r["factors"]["method"] >= 0.30],
        "combined": [r["case_id"] for r in rows if r["linked"]],
    }


def score(linker, truth):
    cs = truth["case_series"]
    wanted = set(cs["series"]) - {cs["anchor"]}
    out = {}
    for name, picked in methods(linker, cs["anchor"]).items():
        picked = set(picked)
        out[name] = {"hits": len(picked & wanted), "misses": len(wanted - picked),
                     "false_alarms": len(picked - wanted),
                     "copycats_flagged": len(picked & set(cs["copycats"]))}
    return out


def load(directory=ROOT / "data", results_path=ROOT / "stage5_results.json"):
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    return CaseLinker(read_csv(directory / "cases.csv"), read_csv(directory / "people.csv"), results)


def benchmark(seeds, generator=ROOT / "generate.py"):
    from analyze_graph import analyze, read_fixture

    totals = defaultdict(Counter)
    with TemporaryDirectory() as tmp:
        gen = Path(tmp) / "generate.py"
        shutil.copyfile(generator, gen)
        data = gen.parent / "data"
        for seed in seeds:
            subprocess.run([sys.executable, str(gen), "--seed", str(seed)], check=True, capture_output=True, text=True)
            results = analyze(*read_fixture(data), read_csv(data / "incidents.csv"))
            linker = CaseLinker(read_csv(data / "cases.csv"), read_csv(data / "people.csv"), results)
            truth = json.loads((data / "ground_truth.json").read_text(encoding="utf-8"))
            for name, m in score(linker, truth).items():
                totals[name].update(m)
            print(f"Seed {seed} scored")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case_id", nargs="?", help="show similar cases for this case")
    parser.add_argument("--score", action="store_true", help="score against data/ground_truth.json")
    parser.add_argument("--seeds", type=int, nargs="+", help="benchmark on freshly generated datasets")
    args = parser.parse_args()
    if args.seeds:
        for name, m in benchmark(args.seeds).items():
            print(f"{name}: {dict(m)}")
        return
    linker = load()
    if args.case_id:
        for r in linker.similar(args.case_id, 10):
            c = linker.cases[r["case_id"]]
            print(f"{r['case_id']}  {r['score']:.2f} {'LINKED' if r['linked'] else '      '}  {c['city']:<10} "
                  f"{c['crime_type']:<16} {r['days_apart']:>5} days  {r['factors']}")
    if args.score:
        truth = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))
        print(f"Anchor {truth['case_series']['anchor']}, planted series {truth['case_series']['series']}")
        for name, m in score(linker, truth).items():
            print(f"{name}: {m['hits']} hits, {m['misses']} misses, {m['false_alarms']} false alarms, "
                  f"{m['copycats_flagged']} copycats flagged")
    if not args.case_id and not args.score:
        parser.print_help()


if __name__ == "__main__":
    main()
