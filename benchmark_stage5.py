"""Run the Stage 5 scorecard on freshly generated, isolated synthetic datasets."""

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_graph import analyze, read_csv, read_fixture, score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generator", type=Path, default=Path(__file__).parent / "generate.py")
    parser.add_argument("--seeds", type=int, nargs="+", required=True)
    args = parser.parse_args()
    if len(args.seeds) != len(set(args.seeds)):
        parser.error("Use distinct seeds")
    totals = defaultdict(Counter)
    with TemporaryDirectory() as directory:
        generator = Path(directory) / "generate.py"
        shutil.copyfile(args.generator, generator)
        data = generator.parent / "data"
        for seed in args.seeds:
            subprocess.run([sys.executable, str(generator), "--seed", str(seed)],
                           check=True, capture_output=True, text=True)
            result = analyze(*read_fixture(data), read_csv(data / "incidents.csv"))
            truth = json.loads((data / "ground_truth.json").read_text(encoding="utf-8"))
            for method, metrics in score(result, truth).items():
                totals[method].update(metrics)
            print(f"Seed {seed} scored", flush=True)
    for method, counts in totals.items():
        print(f"{method}: {dict(counts)}")


if __name__ == "__main__":
    main()
