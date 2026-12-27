"""Propose matched homogeneous subdivisions of unresolved CADFS history pairs.
Run under Linux with NumPy and the project's check_sweep.py. End loops are
preserved to roundoff. The interpolating wall changes and requires review.
"""

import argparse
import csv
import hashlib
import itertools
import json
import math
import multiprocessing
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import check_sweep

GRID = np.linspace(0, 1, 129)


def evaluate(control, t):
    """Evaluate the source Cartesian curve using Bernstein polynomials."""
    n = len(control) - 1
    b = np.stack([math.comb(n, i) * t**i * (1 - t) ** (n - i) for i in range(n + 1)], axis=1)
    q = b @ control
    return q[:, :2] / q[:, 2:]


def split(h, t):
    """de Casteljau in homogeneous coordinates, retaining both restrictions."""
    a, b = [h[0]], [h[-1]]
    while len(h) > 1:
        h = (1 - t) * h[:-1] + t * h[1:]
        a.append(h[0])
        b.append(h[-1])
    return np.array(a), np.array(b[::-1])


def homogeneous(points):
    return np.array([[p["x"] * p["w"], p["y"] * p["w"], p["w"]] for p in points])


class Loop:
    def __init__(self, profile, arclength=False):
        if profile["kind"] != "custom" or any(profile.get(k, 0) for k in ("dx", "dy", "seam")):
            raise ValueError("Expected extracted CADFS custom contours")
        self.spans = profile["spans"]
        self.poles = [homogeneous(s["points"]) for s in self.spans]
        self.samples = np.array([evaluate(h, GRID) for h in self.poles])
        lengths = np.linalg.norm(np.diff(self.samples, axis=1), axis=2)
        self.table = np.cumsum(np.pad(lengths, ((0, 0), (1, 0))), axis=1)
        # Keep the measured lengths independent of the normalized lookup table.
        measured = self.table[:, -1].copy()
        if not np.all(np.isfinite(measured) & (measured > 0)):
            raise ValueError("Expected finite, positive span lengths")
        self.table /= measured[:, None]
        # Preserve historical equal-span proposals unless explicitly requested.
        self.length = measured if arclength else np.ones_like(measured)

    def distribution(self, power):
        distance = np.cumsum(np.r_[0.0, self.length**power])
        return distance / distance[-1]

    def signature(self, stations):
        abscissa = (stations[:-1, None] + np.diff(stations)[:, None] * self.table)[:, :-1].ravel()
        p = self.samples[:, :-1].reshape(-1, 2)
        t = np.arange(256) / 256
        x, y = (np.interp(t, abscissa, col, period=1.0) for col in p.T)
        v = x + 1j * y
        v -= v.mean()
        return v / np.linalg.norm(v)

    def refine(self, start, stations, breaks):
        n = len(self.poles)
        out, mapping = [], []
        for k, (lo, hi) in enumerate(itertools.pairwise(stations)):
            i = (k + start) % n
            source = self.spans[i]["points"]
            h = self.poles[i]
            cuts = [t for t in breaks if lo + 1e-10 < t < hi - 1e-10]
            times = np.interp((np.asarray(cuts) - lo) / (hi - lo), self.table[i], GRID)
            left = 0.0
            for right in [*times, 1.0]:
                if right == 1:
                    piece = h
                else:
                    piece, h = split(h, (right - left) / (1.0 - left))
                points = [{"x": x / w, "y": y / w, "w": w} for x, y, w in piece]
                if left == 0:
                    points[0] = source[0]
                if right == 1:
                    points[-1] = source[-1]
                out.append({"points": points})
                mapping.append((i, float(left), float(right)))
                left = right
        return {"kind": "custom", "spans": out}, mapping


def rotations(a, b, power):
    x, y = a.distribution(power), b.distribution(power)
    sa, sb = a.signature(x), b.signature(y)
    fit = np.fft.ifft(np.fft.fft(sb) * np.conj(np.fft.fft(sa))).real
    choices = {}
    for i, s in enumerate(x[:-1]):
        for j, t in enumerate(y[:-1]):
            delta = (t - s) % 1.0
            k = round(delta * 256) % 256
            rank = (-float(fit[k]), min(delta, 1 - delta), i, j)
            if rank < choices.get(k, (float("inf"),)):
                choices[k] = rank
    selected = sorted(choices.values())
    for _, _, i, j in selected:
        yield i, j


def anchored(loop, phase, count, power):
    """Bind successive extreme vertices to a common sequence of directions."""
    pts = loop.samples[:, 0, :]
    scale = np.ptp(pts, axis=0)
    scale[scale == 0] = 1.0
    angles = phase + np.arange(count) * (2 * math.pi / count)
    directions = np.array([np.cos(angles), np.sin(angles)])
    support = np.argmax((pts / scale) @ directions, axis=0)
    start = int(support[0])
    indices = [*map(int, (support - start) % len(pts)), len(pts)]
    if min(np.diff(indices)) <= 0:
        return None
    return start, section(loop, start, indices, power)


def alternatives(a, b):
    seen = set()
    for count in [4, 3, 2, 5, 6]:
        for offset in (0, -0.25, 0.25, -0.45, 0.45, -0.8, 0.8):
            for power in (1.0, 0.5, 0.1, 1.5):
                phase = -3 * math.pi / 4
                lower = anchored(a, phase, count, power)
                upper = anchored(b, phase + offset, count, power)
                if not lower or not upper:
                    continue
                i, x = lower
                j, y = upper
                tag = (i, j, tuple(x), tuple(y))
                if tag in seen:
                    continue
                seen.add(tag)
                yield x, y, (power, i, j, f"anchors={count},offset={offset}")

    powers = [1.0, 0.5, 1.5, 0.25]
    ranked = [[(p, i, j) for i, j in rotations(a, b, p)] for p in powers]
    for params in itertools.chain.from_iterable(itertools.zip_longest(*ranked)):
        if params is None:
            continue
        power, i, j = params

        def rotated(loop, k, power=power):
            partition = np.r_[0.0, np.cumsum(np.roll(loop.length**power, -k))]
            return partition / partition[-1]

        x, y = rotated(a, i), rotated(b, j)
        yield x, y, (power, i, j, "perimeter")


def landmarks(loop):
    """Alternate assignments of span boundaries near the four box corners."""
    points = loop.samples[:, 0, :]
    if len(points) < 4 or not np.all(np.ptp(points, axis=0)):
        return []
    uv = (points - points.min(axis=0)) / np.ptp(points, axis=0)
    dist = np.linalg.norm(uv[:, None, :] - np.array([[0, 0], [1, 0], [1, 1], [0, 1]]), axis=2)
    choices = []
    for indices in itertools.product(*np.argsort(dist, axis=0)[:4].T):
        offsets = tuple((int(i) - int(indices[0])) % len(points) for i in indices) + (len(points),)
        if all(x < y for x, y in itertools.pairwise(offsets)):
            cost = sum(dist[index, k] for k, index in enumerate(indices))
            choices.append((cost, int(indices[0]), offsets))
    return sorted(choices)[:12]


def section(loop, start, indices, power):
    weights = np.roll(loop.length**power, -start)
    stations = [0.0]
    for k, (u, v) in enumerate(itertools.pairwise(indices)):
        xs = np.cumsum(weights[u:v])
        stations.extend((k + xs / xs[-1]) / (len(indices) - 1))
    return np.asarray(stations)


def proposals(a, b):
    """Candidate order. Favor nearby corners before trying other weights."""
    choices = sorted((x[0] + y[0], x, y) for x in landmarks(a) for y in landmarks(b))
    seen = set()
    for _, (_, i, idx), (_, j, jdx) in choices[:12]:
        x, y = section(a, i, idx, 1.0), section(b, j, jdx, 1.0)
        tag = (i, j, tuple(x), tuple(y))
        seen.add(tag)
        yield x, y, (1.0, i, j, "matched corners")
    for x, y, params in alternatives(a, b):
        _, i, j, _ = params
        if (i, j, tuple(x), tuple(y)) not in seen:
            yield x, y, params


def propose(a, b, limit):
    for x, y, params in proposals(a, b):
        _power, i, j, _mode = params
        lower, ma = a.refine(i, x, y)
        upper, mb = b.refine(j, y, x)
        if len(ma) == len(mb) <= 64:
            yield lower, upper, ma, mb, params
            limit -= 1
            if not limit:
                return


def verify_end(source, mapping, rows):
    # Source by the Bernstein formula, resolved row by independent de Casteljau.
    if len(mapping) != len(rows):
        raise ValueError("Resolved span count changed")
    for i in range(len(source.spans)):
        intervals = [(a, b) for index, a, b in mapping if index == i]
        if (
            not intervals
            or intervals[0][0] != 0
            or intervals[-1][1] != 1
            or any(a >= b for a, b in intervals)
            or any(end != start for (_, end), (start, _) in itertools.pairwise(intervals))
        ):
            raise ValueError("Incomplete source parameter coverage")
    error = 0.0
    grid = np.linspace(0.0, 1.0, 17)
    for (index, a, b), row in zip(mapping, rows, strict=True):
        expected = evaluate(source.poles[index], a + (b - a) * grid)
        h = homogeneous(row)[None, :, :]
        t = grid[:, None, None]
        while h.shape[1] > 1:
            h = (1 - t) * h[:, :-1] + t * h[:, 1:]
        got = h[:, 0, :2] / h[:, 0, 2:]
        distances = np.linalg.norm(got - expected, axis=1)
        if not np.isfinite(distances).all():
            raise ValueError("Non-finite endpoint comparison")
        error = max(error, distances.max())
    return float(error)


def history(a, b, lower, upper):
    return {
        "pitch": 1.0,
        "features": [
            {
                "id": f"cadfs-{a}-{b}",
                "op": "base",
                "kind": "loft",
                "lower": lower,
                "upper": upper,
                "neck": 9,
                "height": 58,
                "collar": 9,
            }
        ],
    }


def trial(job):
    a, b, pa, pb, args = job
    left, right = Loop(pa, args.arclength), Loop(pb, args.arclength)
    n = 0
    reasons = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        path, plan, mesh = work / "history.json", work / "plan.json", work / "mesh.obj"
        for lower, upper, ma, mb, params in propose(left, right, args.limit):
            n += 1
            candidate = history(a, b, lower, upper)
            path.write_text(json.dumps(candidate, allow_nan=False))

            def run(mode, output):
                return subprocess.run(
                    [args.exe, mode, path, output], capture_output=True, timeout=60, text=True, check=False
                )

            out = run("--resolve", plan)
            if out.returncode:
                reasons.append("resolve")
                continue
            doc = json.loads(plan.read_text(), parse_float=check_sweep.F)
            try:
                report = check_sweep.audit(doc, args.steps)
            except ValueError:
                reasons.append("format")
                continue
            if not report["passed"]:
                reasons.append("contact")
                continue
            patches = json.loads(plan.read_text())["patches"]
            m = len(ma)
            error = max(
                verify_end(left, ma, [p["rows"][0] for p in patches[:m]]),
                verify_end(right, mb, [p["rows"][-1] for p in patches[2 * m :]]),
            )
            if not error < 1e-8:
                reasons.append("endpoint")
                continue
            out = run("--mesh", mesh)
            metrics = re.search(r"volume: ([0-9.eE+-]+), area: [^,]+, shells: 1, euler: 2\b", out.stdout)
            if (
                out.returncode
                or not metrics
                or float(metrics[1]) <= 0
                or not mesh.is_file()
                or not mesh.stat().st_size
            ):
                reasons.append("mesh")
                continue
            name = f"{a}-{b}"
            (args.output / f"{name}.json").write_text(json.dumps(candidate, indent=2))
            record = {
                "lower": a,
                "upper": b,
                "lower_ranges": ma,
                "upper_ranges": mb,
                "attempts": n,
                "params": params,
                "max_end_error_mm": error,
                "mesh": out.stdout.strip(),
                "sweep": report,
            }
            (args.output / f"{name}.audit.json").write_text(json.dumps(record, indent=2))
            return a, b, n, "proposed", m, *params, error, metrics[1], reasons.count("contact")
    return a, b, n, "unresolved", "", "", "", "", "", "", "", reasons.count("contact")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("seams", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--steps", type=int, default=32)
    parser.add_argument(
        "--arclength",
        action="store_true",
        help="weight span intervals using measured chord lengths instead of uniform span weights",
    )
    args = parser.parse_args()
    if not (1 <= args.workers <= 16 and 1 <= args.limit <= 4096 and 2 <= args.steps <= 256):
        parser.error("Expected 1 to 16 workers, 1 to 4096 attempts and 2 to 256 chords per span")
    args.exe = args.exe.resolve()
    args.output.mkdir(exist_ok=False)
    meta = {
        "arclength": args.arclength,
        "steps": args.steps,
        "limit": args.limit,
        "sha256": {
            item.name: hashlib.sha256(item.read_bytes()).hexdigest()
            for item in (args.profiles, args.seams, args.exe, Path(__file__), Path(check_sweep.__file__))
        },
    }
    (args.output / "manifest.json").write_text(json.dumps(meta, indent=2))
    p = json.loads(args.profiles.read_text())
    with args.seams.open() as stream:
        ids = [(r["lower"], r["upper"]) for r in csv.DictReader(stream) if r["result"] == "unresolved"]
    if any(not a.isdigit() or not b.isdigit() for a, b in ids):
        parser.error("Expected numeric CADFS identifiers")
    jobs = [(a, b, p[a], p[b], args) for a, b in ids]
    with (
        multiprocessing.Pool(args.workers) as pool,
        (args.output / "results.csv").open("w", newline="") as file,
    ):
        writer = csv.writer(file)
        writer.writerow(
            [
                "lower",
                "upper",
                "attempts",
                "result",
                "spans",
                "power",
                "lower_start",
                "upper_start",
                "method",
                "max_end_error_mm",
                "mesh_mm3",
                "contacts_rejected",
            ]
        )
        for row in pool.imap(trial, jobs):
            writer.writerow(row)
            file.flush()
            print(*row, flush=True)


if __name__ == "__main__":
    main()
