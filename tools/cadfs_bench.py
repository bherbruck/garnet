"""Exercise all extracted CADFS candidates with the native Blood executable.

Run from a Linux or WSL shell. Data by Pyatov et al., CVPR 2026 (CC BY 4.0).
See docs/cadfs-profiles.md for the source, transformations and limits.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
from cadfs_profiles import loft


def evaluate(exe, folder, history):
    source = folder / "history.json"
    dest = folder / "preview.obj"
    source.write_text(json.dumps(history, allow_nan=False), encoding="utf-8")
    try:
        p = subprocess.run([exe, "--mesh", source, dest], capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "timeout", None
    if p.returncode != 0:
        return (p.stderr.strip() if p.returncode == 1 else f"exit {p.returncode}"), None
    stats = re.search(r"volume: ([-+.eE0-9]+), area: [^,]+, shells: 1, euler: 2\b", p.stdout)
    if not stats or not dest.is_file() or not dest.stat().st_size:
        return "unexpected mesh or topology", None
    volume = float(stats[1])
    return ("ok", volume) if volume > 0 else ("nonpositive volume", None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="directory created by cadfs_profiles.py")
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--workers", default=1, type=int)
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("Select 1 to 16 workers")
    profiles = json.loads((args.input / "profiles.json").read_text(encoding="utf-8"))
    metadata = json.loads((args.input / "index.json").read_text(encoding="utf-8"))["profiles"]
    keys = list(profiles)
    errors = []
    def assess(pair):
        a, b = pair
        history = loft(profiles, a, b)
        with tempfile.TemporaryDirectory(dir=args.input) as tmp:
            status, volume = evaluate(args.exe.resolve(), Path(tmp), history)
        return a, b, status, volume

    with (args.input / "cadfs-bench.csv").open("x", encoding="utf-8", newline="") as f, \
            ThreadPoolExecutor(max_workers=args.workers) as pool:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["lower", "upper", "status", "mesh_volume_mm3", "prism_relative_error"])
        for offset in [0, 1]:
            counts = Counter()
            pairs = zip(keys, keys[offset:] + keys[:offset])
            for a, b, status, volume in pool.map(assess, pairs):
                error = None
                if offset == 0 and status == "ok":
                    target = metadata[a]["signed_area_magnitude_mm2"] * 76.0
                    error = abs(volume - target) / target
                    errors.append(error)
                writer.writerow([a, b, status, volume, error])
                counts[re.sub(r"\d+", "#", status)] += 1
            print("next loop" if offset else "prism", counts, flush=True)
    if errors:
        print("Prism relative volume error, median and max", statistics.median(errors), max(errors))


if __name__ == "__main__":
    main()

