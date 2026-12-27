"""Search oriented CADFS span correspondences by monotone tangent matching.

Run from the project root under Linux or WSL. The two prior batch reports
define the input cohort. Accepted histories and audits go in a new directory.
"""

import argparse
import csv
import hashlib
import json
import multiprocessing
import re
import subprocess
import tempfile
from math import pi
from pathlib import Path

import check_sweep
import numpy as np
import rematch


def arrays(loop, delta):
    """Rows hold tangent angle, length estimate, source index and parameter limits."""
    d = np.diff(loop.samples, axis=1)
    t = np.unwrap(np.arctan2(d[:, :, 1], d[:, :, 0]).ravel()).reshape(len(d), -1)
    out = []
    for i, q in enumerate(t):
        n = max(1, int(np.ceil(np.ptp(q) / delta)))
        for k in range(n):
            a = k / n
            b = (k + 1) / n
            first = round(a * len(q))
            last = round(b * len(q))
            if last <= first:
                raise ValueError("Insufficient tangent samples")
            u = np.mean(q[first:last])
            size = np.linalg.norm(d[i, first:last], axis=1).sum()
            out.append((u, size, i, a, b))
    return np.array(out)


def search(a, b):
    """Try every circular start on B. Walk each loop once, without backtracking."""
    n, m = len(a), len(b)
    paths = []
    for j in range(m):
        # Extend by one cell so B's starting span may straddle A's seam.
        angles = np.r_[b[j:, 0], b[: j + 1, 0] + 2 * pi]
        diff = a[:, 0, None] - angles[None, :]
        diff -= 2 * pi * round(diff[0, 0] / (2 * pi))
        if abs(diff[0, 0]) >= pi - 1e-6:
            continue
        cost = np.full_like(diff, np.inf)
        prev = np.zeros_like(diff, dtype=int)
        for x in range(n):
            for y in range(m + 1):
                if abs(diff[x, y]) >= pi - 1e-6:
                    continue
                w = diff[x, y] ** 2
                if x == 0 and y == 0:
                    cost[0, 0] = w
                    continue
                options = [
                    cost[x - 1, y - 1] if x and y else np.inf,
                    cost[x - 1, y] if x else np.inf,
                    cost[x, y - 1] if y else np.inf,
                ]
                best = min(options)
                cost[x, y] = best + w + 0.1
                prev[x, y] = options.index(best)
        for y in [m - 1, m]:
            if not np.isfinite(cost[-1, y]):
                continue
            row = []
            x = n - 1
            score = cost[-1, y]
            while True:
                row.append((x, (j + y) % m))
                if x == 0 and y == 0:
                    break
                k = prev[x, y]
                x -= k != 2
                y -= k != 1
            paths.append((score, row[::-1]))
    return sorted(paths)


def spans(loop, arr, other, row, axis, power):
    """Partition each piece in proportion to the powered lengths of its partners."""
    sizes = np.array([other[pair[1 - axis], 1] ** power for pair in row])
    pos = np.array([pair[axis] for pair in row])
    source = np.array([int(arr[index, 2]) for index in pos])
    ts = np.zeros((len(pos), 2))
    for idx in np.unique(pos):
        indices = np.where(pos == idx)[0]
        # One span can wrap around the cut. Rotate to begin at its first occurrence.
        if indices[0] == 0 and indices[-1] == len(pos) - 1:
            cut = np.argmax(np.diff(indices)) + 1
            indices = np.roll(indices, -cut)
        d = np.r_[0, np.cumsum(sizes[indices])]
        t = arr[idx, 3] + d / d[-1] * (arr[idx, 4] - arr[idx, 3])
        t[0] = arr[idx, 3]
        t[-1] = arr[idx, 4]
        ts[indices, 0] = t[:-1]
        ts[indices, 1] = t[1:]
    # Split each source pole net once, then rotate resulting spans.
    start = np.where((source == 0) & (ts[:, 0] == 0))[0][0]
    order = np.roll(np.arange(len(pos)), -start)
    out = [None] * len(row)
    mapping = [None] * len(row)
    for k in order:
        i = int(source[k])
        lo, hi = map(float, ts[k])
        if lo == 0:
            h = loop.poles[i]
        if hi == 1:
            piece = h
        else:
            piece, h = rematch.split(h, (hi - lo) / (1 - lo))
        pts = [{"x": x / w, "y": y / w, "w": w} for x, y, w in piece]
        if lo == 0:
            pts[0] = loop.spans[i]["points"][0]
        if hi == 1:
            pts[-1] = loop.spans[i]["points"][-1]
        out[k] = {"points": pts}
        mapping[k] = (i, lo, hi)
    return {"kind": "custom", "spans": out}, mapping


def propose(a, b, limit):
    """Visit low-cost paths first and retain a common original span boundary."""
    seen = set()
    for sep in [pi, 1.0, 0.5]:
        x, y = arrays(a, sep), arrays(b, sep)
        for score, row in search(x, y):
            if len(row) > 64:
                continue
            for power in [1.0, 0.0, 0.5, 1.5, 2.0]:
                lower, left = spans(a, x, y, row, 0, power)
                upper, u = spans(b, y, x, row, 1, power)
                k = next(
                    (m for m in range(len(left)) if left[m][1] == u[m][1] == 0), None
                )
                if k is None:
                    continue
                for section in [lower["spans"], upper["spans"], left, u]:
                    section[:] = section[k:] + section[:k]
                tag = tuple(left), tuple(u)
                if tag in seen:
                    continue
                seen.add(tag)
                yield (
                    lower,
                    upper,
                    left,
                    u,
                    (power, left[0][0], u[0][0], "turn=" + str(sep)),
                )
                limit -= 1
                if not limit:
                    return


def trial(job):
    src, dst, a, b, args = job
    left, right = rematch.Loop(a), rematch.Loop(b)
    pair = f"{src}-{dst}"
    report = {
        "lower": src,
        "upper": dst,
        "attempts": 0,
        "result": "unresolved",
        "spans": "",
        "max_end_error_mm": "",
        "mesh_mm3": "",
        "first_rejection": "",
    }
    with tempfile.TemporaryDirectory(dir=args.output) as temp:
        root = Path(temp)
        history = root / "history.json"
        plan = root / "plan.json"
        mesh = root / "mesh.obj"

        def run(mode, out):
            return subprocess.run(
                [args.exe, mode, history, out],
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )

        def reject(why):
            if not report["first_rejection"]:
                report["first_rejection"] = why.strip()

        for name, profile in ((src, a), (dst, b)):
            history.write_text(
                json.dumps(
                    rematch.history(name, name, profile, profile), allow_nan=False
                )
            )
            result = run("--resolve", plan)
            if result.returncode:
                reject(f"{name} self-loft: {result.stderr}")
                return report, None
        for lo, hi, ma, mb, params in propose(left, right, args.limit):
            report["attempts"] += 1
            candidate = rematch.history(src, dst, lo, hi)
            history.write_text(json.dumps(candidate, allow_nan=False))
            result = run("--resolve", plan)
            if result.returncode:
                reject(result.stderr)
                continue
            text = plan.read_text()
            data = json.loads(text, parse_float=check_sweep.F)
            results = [check_sweep.audit(data, 32)]
            if results[0]["passed"]:
                results.append(check_sweep.audit(data, 128))
            if not results[-1]["passed"]:
                reject(results[-1]["reason"])
                continue
            patches = json.loads(text)["patches"]
            m = len(ma)
            error = max(
                rematch.verify_end(left, ma, [q["rows"][0] for q in patches[:m]]),
                rematch.verify_end(
                    right, mb, [q["rows"][-1] for q in patches[2 * m :]]
                ),
            )
            if not error < 1e-8:
                reject("end comparison")
                continue
            result = run("--mesh", mesh)
            volume = re.search(
                r"volume: ([0-9.eE+-]+), area: [^,]+, shells: 1, euler: 2\b",
                result.stdout,
            )
            if (
                result.returncode
                or not volume
                or float(volume[1]) <= 0
                or not mesh.is_file()
                or not mesh.stat().st_size
            ):
                reject(result.stderr or "mesh acceptance")
                continue
            report.update(
                result="proposed", spans=m, max_end_error_mm=error, mesh_mm3=volume[1]
            )
            path = args.output / f"{pair}.json"
            path.write_text(json.dumps(candidate, indent=2))
            audit = dict(
                lower_ranges=ma,
                upper_ranges=mb,
                params=params,
                mesh=result.stdout.strip(),
                sweeps=results,
                history_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                **report,
            )
            return report, audit
    if not report["attempts"]:
        reject("No admissible tangent path under selected partitions")
    return report, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--batch", type=Path, default=Path("docs/checks/cadfs-rematch.csv")
    )
    parser.add_argument(
        "--confirmation", type=Path, default=Path("docs/checks/cadfs-rematch-128.jsonl")
    )
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.workers <= 16 or not 1 <= args.limit <= 4096:
        parser.error("Use 1 to 16 workers and 1 to 4096 attempts")
    profiles = json.loads(args.profiles.read_text())
    with args.batch.open() as file:
        pairs = [
            (row["lower"], row["upper"])
            for row in csv.DictReader(file)
            if row["result"] == "unresolved"
        ]
    for line in args.confirmation.read_text().splitlines():
        row = json.loads(line)
        if not row["passed"]:
            pairs.append(tuple(row["pair"].split("-")))
    if not pairs or any(not i.isdigit() or not j.isdigit() for i, j in pairs):
        parser.error("Need numeric CADFS pairs")
    args.output.mkdir(exist_ok=False)
    manifest = {
        "limit": args.limit,
        "sha256": {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in (
                args.profiles,
                args.batch,
                args.confirmation,
                args.exe,
                Path(__file__),
                Path(rematch.__file__),
                Path(check_sweep.__file__),
            )
        },
        "proposals": [],
    }
    jobs = [(i, j, profiles[i], profiles[j], args) for i, j in pairs]
    with (
        multiprocessing.Pool(args.workers) as pool,
        (args.output / "cadfs-angle.csv").open("w", newline="") as file,
    ):
        for k, (report, audit) in enumerate(pool.imap(trial, jobs)):
            if k == 0:
                writer = csv.DictWriter(file, fieldnames=list(report))
                writer.writeheader()
            writer.writerow(report)
            file.flush()
            if audit:
                manifest["proposals"].append(audit)
                print(report, flush=True)
    (args.output / "cadfs-angle.json").write_text(json.dumps(manifest, indent=2))
    print(len(manifest["proposals"]), "of", len(jobs), "proposed")


if __name__ == "__main__":
    main()
