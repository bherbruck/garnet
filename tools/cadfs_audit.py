"""Sweep successful mixed-profile meshes at a fixed angular chord density.

Run from a Linux or WSL shell with NumPy installed. See docs/cadfs-profiles.md.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import tempfile
from cadfs_profiles import loft
from check_sweep import audit


def assess(job):
    base, exe, a, b, lower, upper, history, steps = job
    feature = history["features"][0]
    feature["lower"] = dict(feature["lower"], seam=lower)
    feature["upper"] = dict(feature["upper"], seam=upper)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        source, dest = Path(tmp, "source.json"), Path(tmp, "plan.json")
        source.write_text(json.dumps(history, allow_nan=False), encoding="utf-8")
        subprocess.run([exe, "--resolve", source, dest], check=True, timeout=20)
        plan = json.loads(dest.read_text(encoding="utf-8"), parse_float=Fraction)
    report = audit(plan, steps)
    return dict(lower=a, upper=b, lower_seam=lower, upper_seam=upper, **report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="directory created by cadfs_profiles.py")
    parser.add_argument("--seams", type=Path, help="directory created by seam_search.py --batch, otherwise audit original mixed pairs")
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.steps < 2 or not 1 <= args.workers <= 16:
        parser.error("Need at least two chords per span and 1 to 16 workers")
    profiles = json.loads((args.input / "profiles.json").read_text(encoding="utf-8"))
    counts = Counter()
    base = args.seams or args.input
    table = "cadfs-seams.csv" if args.seams else "cadfs-bench.csv"
    exe = args.exe.resolve()
    jobs = []
    with (base / table).open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            a, b = row["lower"], row["upper"]
            if args.seams:
                if row["result"] != "adjusted":
                    continue
                lower, upper = int(row["lower_seam"]), int(row["upper_seam"])
            else:
                if a == b or row["status"] != "ok":
                    continue
                lower, upper = 0, 0
            jobs.append((base, exe, a, b, lower, upper, loft(profiles, a, b), args.steps))
    with (base / f"cadfs-audit-{args.steps}.jsonl").open("x", encoding="utf-8") as out, \
            ProcessPoolExecutor(max_workers=args.workers) as pool:
        for report in pool.map(assess, jobs):
            counts[report.get("reason", "passed")] += 1
            print(json.dumps(report), file=out, flush=True)
    print(counts)


if __name__ == "__main__":
    main()

