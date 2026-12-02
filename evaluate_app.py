"""Step 4: score the web app's answers against the answer key, like Stages 3, 5 and 7.

Runs the same functions the API serves (search, person file, link finder, case linking)
and checks them against data/ground_truth.json. The app itself never reads that file.

  python evaluate_app.py                     current data folder (seed 42)
  python evaluate_app.py --seeds 52 53 54    fresh datasets: generate → analyse → score
                                             (Stage 3 matching needs spaCy extraction, so fresh
                                             datasets run without matched records)
  python evaluate_app.py --json out.json     also save the numbers
"""

import argparse
import json
import random
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
PIPELINE = ("generate.py", "analyze_graph.py", "score_connectors.py", "link_cases.py")


class Timer:
    def __init__(self):
        self.ms = defaultdict(list)

    def run(self, name, fn, *args):
        start = time.perf_counter()
        out = fn(*args)
        self.ms[name].append((time.perf_counter() - start) * 1000)
        return out


def evaluate(root, sample=40, seed=0):
    """Score one dataset folder (needs data/, stage5_results.json)."""
    from api.cases import _linker
    from api.graph import FileGraph
    from api.link import build_link
    from api.overview import build_overview
    from api.person import build_person
    from api.search import search
    from api.store import Store
    from link_cases import CaseLinker, read_csv, score as score_cases

    _linker.cache_clear()
    store = Store(root)
    graph = FileGraph(store)
    truth = json.loads((Path(root) / "data" / "ground_truth.json").read_text(encoding="utf-8"))
    rng = random.Random(seed)
    t = Timer()
    out = {}

    # ---- overview (also warms the indexes) ----
    t.run("overview", build_overview, store)

    # ---- search: identifiers typed the way people type them ----
    people = rng.sample(sorted(store.people), sample)
    ok = Counter()
    for pid in people:
        p = store.people[pid]
        for kind, query in (("phone", f"+91 {p['phone'][:5]}-{p['phone'][5:]}"), ("account", p["account"]),
                            ("vehicle", f"{p['vehicle'][:2]}-{p['vehicle'][2:4]}-{p['vehicle'][4:6]}-{p['vehicle'][6:]}"),
                            ("person_id", pid.lower())):
            r = t.run("search", search, store, query)
            ok[kind] += [x["person_id"] for x in r["people"]] == [pid]
    out["search_identifiers"] = {k: f"{v}/{sample}" for k, v in ok.items()}

    # ---- search: names as written in FIRs (misspellings included) ----
    mentions = list(truth.get("fir_person_mentions", {}).items())
    rng.shuffle(mentions)
    found = top = sizes = 0
    for fir_id, m in mentions[:sample]:
        r = t.run("search", search, store, m["text"])
        ids = [x["person_id"] for x in r["people"]]
        found += m["person_id"] in ids
        top += bool(ids) and ids[0] == m["person_id"]
        sizes += len(ids)
    n = min(sample, len(mentions))
    out["search_fir_names"] = {"true_person_listed": f"{found}/{n}", "listed_first": f"{top}/{n}",
                               "avg_people_listed": round(sizes / max(n, 1), 1)}

    # ---- person file: roles of the planted people ----
    middleman = truth["middleman"]["person_id"]
    volunteer = truth["innocent_connector"]["person_id"]
    delivery = truth["high_volume_caller"]["person_id"]
    pm = t.run("person", build_person, store, middleman)
    pv = t.run("person", build_person, store, volunteer)
    pd = t.run("person", build_person, store, delivery)
    members = [p for g in truth["groups"].values() for p in g]
    member_roles = Counter((t.run("person", build_person, store, p) or {}).get("role") for p in rng.sample(members, 10))
    out["person_roles"] = {
        "middleman_flagged": pm["flagged"],
        "volunteer_flagged (decoy)": pv["flagged"],
        "middleman_lists_volunteer_as_lookalike": volunteer in {o["person_id"] for o in pm["lookalikes"]},
        "delivery_agent_role": pd["role"], "delivery_agent_flagged (decoy)": pd["flagged"],
        "group_members_labelled_bridge_or_hub": sum(v for k, v in member_roles.items() if k),
    }

    # ---- link finder ----
    cyc = truth["transaction_cycles"]["planted_cycle"]["person_ids"]
    cycle_ok = 0
    for a, b in zip(cyc, cyc[1:] + cyc[:1]):
        r = t.run("link", build_link, store, graph, a, b)
        cycle_ok += r["direct"] and "money" in r["routes"][0]["kinds"]
    hops = []
    for g in truth["middleman"]["connects"]:
        target = rng.choice(truth["groups"][g])
        r = t.run("link", build_link, store, graph, middleman, target)
        hops.append(r["hops"])
    rand_hops = []
    for _ in range(10):
        a, b = rng.sample(sorted(store.people), 2)
        rand_hops.append(t.run("link", build_link, store, graph, a, b)["hops"])
    out["link_finder"] = {
        "money_loop_steps_found_direct_with_money": f"{cycle_ok}/{len(cyc)}",
        "middleman_to_bridged_groups_hops": hops,
        "random_pairs_hops": dict(Counter(rand_hops)),
    }

    # ---- case linking (Stage 7) ----
    if "case_series" in truth and (Path(root) / "data" / "cases.csv").exists():
        results = json.loads((Path(root) / "stage5_results.json").read_text(encoding="utf-8"))
        linker = CaseLinker(read_csv(Path(root) / "data" / "cases.csv"), read_csv(Path(root) / "data" / "people.csv"), results)
        out["case_linking"] = t.run("cases", score_cases, linker, truth)

    out["speed_ms"] = {k: {"avg": round(sum(v) / len(v), 1), "max": round(max(v), 1), "calls": len(v)}
                       for k, v in t.ms.items()}
    return out


def fresh(seed, workdir):
    """generate → analyse one seed inside workdir; returns the folder.

    Stage 3 (match.py) needs entities from extract.py's spaCy model, which is too slow to run per
    seed, so fresh datasets get an empty matches.json: records and sightings are left out.
    """
    folder = Path(workdir) / f"seed{seed}"
    folder.mkdir()
    for name in PIPELINE:
        shutil.copyfile(ROOT / name, folder / name)
    run = lambda *cmd: subprocess.run([sys.executable, *cmd], cwd=folder, check=True, capture_output=True, text=True)
    run("generate.py", "--seed", str(seed))
    (folder / "data" / "matches.json").write_text("[]", encoding="utf-8")
    run("analyze_graph.py", "--csv", "--data", "data", "--score", "--output", "stage5_results.json")
    return folder


def show(name, result):
    print(f"\n=== {name} ===")
    for section, values in result.items():
        print(f"{section}:")
        for k, v in values.items():
            print(f"  {k}: {v}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", help="evaluate on freshly generated datasets")
    parser.add_argument("--sample", type=int, default=40, help="people / FIR names to try per dataset")
    parser.add_argument("--json", type=Path, help="save all results here")
    args = parser.parse_args()
    results = {}
    if args.seeds:
        with TemporaryDirectory() as tmp:
            for seed in args.seeds:
                folder = fresh(seed, tmp)
                results[f"seed {seed}"] = evaluate(folder, args.sample, seed)
                show(f"seed {seed}", results[f"seed {seed}"])
    else:
        results["current data"] = evaluate(ROOT, args.sample)
        show("current data", results["current data"])
    if args.json:
        args.json.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nSaved {args.json}")


if __name__ == "__main__":
    main()
