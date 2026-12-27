"""Offer a new loft history with different seam correspondence if a mesh folds.

Run using Linux or WSL. Input and output files are never overwritten.
The candidate is a proposed change of shape, with the same end contours.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import tempfile
from cadfs_bench import evaluate
from cadfs_profiles import loft


def count(section):
    kind = section["kind"]
    if kind == "custom":
        n = len(section["spans"])
        if not 1 <= n <= 64:
            raise ValueError("Expected 1 to 64 spans")
        return n
    if kind == "rounded":
        d = 2*section["radius"]
        return 4 + 2*(section["length"] != d) + 2*(section["width"] != d)
    if kind == "spline" and section.get("radius", 0) > 0:
        return 8
    if kind in {"circle", "ellipse", "spline", "box", "organic"}:
        return 4
    raise ValueError("Unsupported section profile")


def alternatives(feature):
    # Match at the union of the two sets of span boundaries. A simultaneous
    # rotation by the same fraction just reorders the same matched spans.
    a, b = feature["lower"], feature["upper"]
    u, v = a.get("seam", 0), b.get("seam", 0)
    n, m = count(a), count(b)
    if not (type(u) is int and type(v) is int and 0 <= u < n and 0 <= v < m):
        raise ValueError("Starting seam is outside the profile")
    best = {}
    for i in range(n):
        for j in range(m):
            delta = (j*n - i*m) % (n*m)
            s, t = (u+i) % n, (v+j) % m
            score = (min(delta,n*m-delta), min(i,n-i)*m+min(j,m-j)*n,
                     int(i!=0)+int(j!=0), int(i!=0), s, t)
            if delta not in best or score < best[delta]:
                best[delta] = score
    for *_, first, second in sorted(best.values()):
        yield first, second


def checked_sweep(exe, folder, steps):
    from fractions import Fraction
    import subprocess
    from check_sweep import audit
    source = folder / "history.json"
    dest = folder / "plan.json"
    subprocess.run([exe, "--resolve", source, dest], check=True, timeout=20)
    plan = json.loads(dest.read_text(encoding="utf-8"), parse_float=Fraction)
    return audit(plan, steps)


def search(exe, work, history, limit, steps_per_span):
    original, = history["features"]
    if original["kind"] != "loft":
        raise ValueError("Expected one loft feature")
    candidate = deepcopy(history)
    f = candidate["features"][0]
    trials = []
    for a, b in alternatives(original):
        if len(trials) >= limit:
            break
        f["lower"]["seam"], f["upper"]["seam"] = a, b
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            status, volume = evaluate(exe, Path(tmp), candidate)
            sweep = checked_sweep(exe, Path(tmp), steps_per_span) if status == "ok" and steps_per_span else None
        if sweep and not sweep["passed"]:
            status = "Sweep failed: " + sweep["reason"]
        trials.append(dict(lower=a, upper=b, status=status, volume_mm3=volume, sweep=sweep))
        if status == "ok":
            return (history if len(trials) == 1 else candidate), trials
        if not sweep and "LoftError" not in status:
            break
    return None, trials


def process(exe, path, work, limit, steps_per_span):
    source = path.read_bytes()
    history = json.loads(source.decode("utf-8-sig"))
    candidate, trials = search(exe, work, history, limit, steps_per_span)
    result = "unresolved" if candidate is None else "unchanged" if candidate is history else "adjusted"
    report = dict(source=path.name, source_sha256=hashlib.sha256(source).hexdigest(),
                  exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                  result=result, limit=limit, steps=trials)
    if candidate:
        output = work / "proposal.json"
        with output.open("x", encoding="utf-8") as stream:
            json.dump(candidate, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
        report["proposal_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    with (work / "search.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(result, "after", len(trials), "attempts", "see", work)
    return int(candidate is None)


def batch(exe, folder, work, limit, steps_per_span, workers):
    profiles = json.loads((folder / "profiles.json").read_text(encoding="utf-8"))
    counts = Counter()

    def attempt(row):
        a, b = row["lower"], row["upper"]
        history = loft(profiles, a, b)
        candidate, steps = search(exe, work, history, limit, steps_per_span)
        if candidate is history:
            raise ValueError(f"Could not reproduce baseline failure for {a}, {b}")
        return a, b, candidate, steps

    with (folder / "cadfs-bench.csv").open(encoding="utf-8", newline="") as file, \
            (work / "cadfs-seams.csv").open("x", encoding="utf-8", newline="") as out, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["lower", "upper", "attempts", "result", "lower_seam", "upper_seam", "mesh_volume_mm3"])
        failed = (row for row in csv.DictReader(file) if row["lower"] != row["upper"] and row["status"] != "ok")
        for a, b, candidate, steps in pool.map(attempt, failed):
            result = "adjusted" if candidate else "unresolved"
            writer.writerow([a,b,len(steps),result, steps[-1]["lower"] if candidate else None,
                             steps[-1]["upper"] if candidate else None, steps[-1]["volume_mm3"]])
            counts[result] += 1
    print(counts)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, help="new directory for proposal and diagnostics")
    parser.add_argument("--batch", action="store_true", help="use the output folder of cadfs_bench.py as input")
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--limit", type=int, default=24, help="maximum attempts including the original")
    parser.add_argument("--steps", type=int, help="sweep chords per span. Default 32 for one file, 8 for batch. Use 0 for mesh only.")
    parser.add_argument("--workers", default=1, type=int, help="parallel batch workers")
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("Select 1 to 16 workers")
    if args.steps is None:
        args.steps = 8 if args.batch else 32
    if args.steps == 1 or not 0 <= args.steps <= 128:
        parser.error("Need 0 or 2 to 128 chords per span")
    if not 1 <= args.limit <= 4096:
        parser.error("Attempt limit must be 1 to 4096")
    args.output.mkdir(parents=True, exist_ok=False)
    params = (args.exe.resolve(), args.input, args.output, args.limit, args.steps)
    return batch(*params, args.workers) if args.batch else process(*params)


if __name__ == "__main__":
    raise SystemExit(main())

