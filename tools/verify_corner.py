#!/usr/bin/env python3
"""Regression audit for Garnet G2 setbacks on three orthogonal edges.

Run from the project root under Linux or WSL with Python 3 and NumPy:
    python3 tools/verify_corner.py
Use --history PATH to override the packaged docs/histories.jsonl.gz.
Add --report docs/verify-corner.json to save the audit. No cache is touched
unless --cache DIR is given. Each validated mesh is replaced atomically.

The reference field uses a separately solved section weight and numerical
integration of the section density. It does not use Garnet's polynomial
approximations, solver, mesh parameterization or quadrature tables.
"""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def require(valid, message):
    if not valid:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        out.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def alpha(t, weight):
    u = 1 - t
    return weight * u**4 / ((u**3 + t**3) * (t + weight*u))


def derivative(t, weight):
    # Complex-step differentiation avoids cancellation near the ends.
    return alpha(t + 1e-20j, weight).imag / 1e-20


class Reference:
    def __init__(self):
        # Match the area loss of a circular quarter round using Simpson's rule.
        t = np.linspace(0, 1, 4097)
        lo, hi = 0.25, 4.0
        for _ in range(50):
            w = (lo + hi)/2
            f = -derivative(t, w)*alpha(1-t, w)
            loss = (f[0]+f[-1]+4*f[1::2].sum()+2*f[2:-1:2].sum())/(3*(len(t)-1))
            if loss > 1 - math.pi/4:
                hi = w
            else:
                lo = w
        self.w = w
        u = np.linspace(0, 1, 500001)
        a, b = derivative(u, w), derivative(1-u, w)
        speed = np.hypot(a, b)
        density = a*b/speed
        values = np.r_[0, np.cumsum((density[1:]+density[:-1])/2)]/(len(u)-1)
        self.scale = float(values[-1])
        self.x = alpha(u, w)[::-1].copy()
        self.value = (values/self.scale)[::-1].copy()
        self.slope = (b/(speed*self.scale))[::-1].copy()
        require(np.all(np.diff(self.slope) >= -1e-12), "Nonconvex profile")

    def field(self, p, setback_ratio):
        # p is measured inward from the selected corner in units of the radius.
        limit = setback_ratio + 2*alpha(0.5, self.w)
        q = np.maximum(0, 1 - p.sum(axis=1)/limit)
        f = np.interp(p, self.x, self.value).sum(axis=1) + 2*q**4 - 1
        g = np.interp(p, self.x, self.slope) - (8*q**3/limit)[:, None]
        return f, g


def topology(v, t):
    require(v.ndim == 2 and v.shape[1] == 3 and np.isfinite(v).all(), "Bad positions")
    require(t.ndim == 2 and t.shape[1] == 3 and t.dtype.kind in "iu", "Bad indices")
    require(t.min() >= 0 and t.max() < len(v), "Index outside vertex array")
    require(len(np.unique(v, axis=0)) == len(v), "Duplicate vertex")
    require(len(np.unique(t)) == len(v), "Unreferenced vertex")
    # Each directed half-edge must be unique and have an opposite.
    starts, ends = t.ravel(), np.roll(t, -1, axis=1).ravel()
    forward = starts*len(v) + ends
    reverse = ends*len(v) + starts
    order = forward.argsort()
    rev = reverse.argsort()
    require(np.all(np.diff(forward[order]) > 0), "Repeated oriented edge")
    require(np.array_equal(forward[order], reverse[rev]), "Missing opposite edge")
    require(len(v) - len(starts)//2 + len(t) == 2, "Euler characteristic differs from 2")
    adjacent = np.empty_like(starts)
    adjacent[order] = rev//3
    adjacent = adjacent.reshape((-1, 3)).tolist()
    seen = {0}
    stack = [0]
    while stack:
        for face in adjacent[stack.pop()]:
            if face not in seen:
                seen.add(face)
                stack.append(face)
    require(len(seen) == len(t), "Disconnected face components")
    # A consistent convex boundary must face away from an interior point.
    inside = v.mean(axis=0)
    a, b, c = (v[t[:, j]] - inside for j in range(3))
    cross = np.cross(b-a, c-a)
    determinants = (a*cross).sum(axis=1)
    require(np.all(determinants > 0), "Inverted or degenerate face")
    return dict(vertices=len(v), triangles=len(t), edges=len(starts)//2,
                euler=2, components=1, volume=float(determinants.sum()/6),
                area=float(np.linalg.norm(cross, axis=1).sum()/2))


def join_samples(ref, ratio, widths):
    # Section tangent and curvature are computed from the 2D curve alone.
    # Sample on the seam, slightly inside the cap and slightly along the
    # extrusion. At the inner probe the cap perturbation is fourth order.
    w = ref.w
    u = np.linspace(0, 1, 17)
    y, z = alpha(u, w), alpha(1-u, w)
    dy, dz = derivative(u, w), -derivative(1-u, w)
    h = 1e-5
    ddy = (derivative(u+h, w) - derivative(u-h, w))/(2*h)
    ddz = (derivative(1-u+h, w) - derivative(1-u-h, w))/(2*h)
    speed = np.hypot(dy, dz)
    bend = np.abs(dy*ddz-dz*ddy)/speed**3
    samples, normals, curvatures = [], [], []
    for axis in range(3):
        step = min(1e-3, (widths[axis]-ratio)/4)
        require(step > 0, "No extrusion span beyond setback")
        for x in [ratio-step, ratio, ratio+step]:
            p = np.column_stack((np.full_like(y, x), y, z))
            n = np.column_stack((np.zeros_like(y), -dz/speed, dy/speed))
            samples.append(np.roll(p, axis, axis=1))
            normals.append(np.roll(n, axis, axis=1))
            curvatures.append(np.column_stack((np.zeros_like(bend), bend)))
    return np.vstack(samples), np.vstack(normals), np.vstack(curvatures)


def audit(row, op, ref, call, cache):
    box = next(obj for obj in row["nodes"] if obj["id"] == op["s"])
    require(box["cmd"] == "box", "Expected a rectangular stock")
    call(cmd="reset")
    a = call(**{k: v for k, v in box.items() if k != "id"})
    b = call(s=a, **{k: v for k, v in op.items() if k not in ("id", "s")})
    mesh = call(cmd="mesh", s=b, tolerance=0.02)
    v = np.asarray(mesh["positions"], dtype=float)
    t = np.asarray(mesh["triangles"])
    info = topology(v, t)
    for quantity in ("volume", "area"):
        exact = call(cmd=quantity, s=b)
        err = abs(info[quantity]/exact - 1)
        require(err < 0.001, f"Mesh {quantity} mismatch {err}")
        info["relative_" + quantity + "_error"] = err

    frame = box["frame"]
    basis = np.array([frame[key] for key in "xyz"])
    size = np.array(box["size"])
    r = op["radius"]
    ratio = op["setback"]/r
    marks = (np.array(op["edges"])-frame["origin"]) @ basis.T
    # Two of the three marks on each coordinate identify its side.
    corner = np.where(np.median(marks, axis=0) > size/2, size, 0)
    origin = frame["origin"] + corner @ basis
    axes = basis * np.where(corner == 0, 1, -1)[:, None]
    p = (v-origin) @ axes.T/r
    require((p >= -1e-9).all() and (p <= size/r+1e-9).all(), "Outside stock")
    active = (p < size/r-1e-8).all(axis=1)
    field, gradient = ref.field(p[active], ratio)
    residual = float(np.max(np.abs(field)))
    require(residual < 1e-7, f"Independent surface mismatch {residual}")

    # Check every mesh chord midpoint and triangle centroid against the
    # convex sublevel set. Test actual support planes against every vertex.
    mids = (p[t] + p[np.roll(t, -1, axis=1)])/2
    probes = np.vstack((mids.reshape((-1, 3)), p[t].mean(axis=1)))
    violation = float(ref.field(probes, ratio)[0].max())
    require(violation < 1e-7, f"Chord leaves implicit solid {violation}")
    subset = np.linspace(0, len(field)-1, 128, dtype=int)
    joins, expected_n, expected_k = join_samples(ref, ratio, size/r)
    samples = np.vstack((joins, p[active][subset]))
    g = gradient[subset]
    expected = np.vstack((expected_n, g/np.linalg.norm(g, axis=1)[:, None]))
    world = (origin + r*samples @ axes).tolist()
    normals = np.asarray(call(cmd="normal", s=b, points=world), dtype=float) @ axes.T
    error = float(np.linalg.norm(normals - expected, axis=1).max())
    require(error < 1e-6, f"Normal mismatch {error}")
    support = normals @ p.T - (samples*normals).sum(axis=1)[:, None]
    excess = float(support.max())
    require(excess < 1e-6, f"Nonconvex support violation {excess}")
    curvatures = np.asarray(call(cmd="curvature", s=b, points=world), dtype=float)*r
    require(np.isfinite(curvatures).all(), "Nonfinite principal curvature")
    min_k = float(curvatures.min())
    require(min_k >= -1e-5, f"Negative principal curvature {min_k}")
    discrepancy = float(np.abs(np.sort(curvatures[:len(joins)], axis=1)-expected_k).max())
    require(discrepancy < 1e-5, f"Join curvature mismatch {discrepancy}")

    payload = json.dumps([mesh["positions"], mesh["triangles"]],
                         allow_nan=False, separators=(",", ":")).encode()
    if cache is not None:
        for key in (row["case"], op["id"]):
            require(re.fullmatch(r"[\w.-]+", key) and key not in (".", ".."), "Unsafe identifier")
        atomic(cache / row["case"] / (op["id"] + ".json.gz"),
               gzip.compress(payload, compresslevel=2, mtime=0))
    return dict(**info, payload_sha256=digest(payload), join_samples=len(joins),
                support_planes=len(samples), max_implicit_residual=residual,
                max_chord_implicit_value=violation, max_support_excess_over_radius=excess,
                max_normal_error=error, min_scaled_curvature=min_k,
                max_scaled_join_curvature_error=discrepancy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT/"bin"/"garnet-linux-x86_64")
    parser.add_argument("--history", type=Path, default=ROOT/"docs"/"histories.jsonl.gz")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--cache", type=Path, help="Explicitly update validated mesh cache entries")
    parser.add_argument("--expected", type=int, default=20, help="Expected number of setback nodes")
    options = parser.parse_args()
    ref = Reference()
    results = []
    with subprocess.Popen([str(options.binary.resolve()), "--conformance"], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def call(**request):
            process.stdin.write(json.dumps(request, allow_nan=False) + "\n")
            process.stdin.flush()
            response = json.loads(process.stdout.readline())
            require("ok" in response, f"Native {request['cmd']} rejected: {str(response)[:160]}")
            return response["ok"]

        with gzip.open(options.history, "rt") as source:
            for line in source:
                if '"fillet_setback_g2"' not in line:
                    continue
                row = json.loads(line)
                for op in row["nodes"]:
                    if op["cmd"] != "fillet_setback_g2":
                        continue
                    result = dict(case=row["case"], node=op["id"], passed=False)
                    try:
                        result.update(audit(row, op, ref, call, options.cache))
                        result["passed"] = True
                    except Exception as exc:
                        result["error"] = str(exc)
                        print(row["case"], exc, file=sys.stderr)
                    results.append(result)
        process.stdin.close()
    passed = sum(r["passed"] for r in results)
    unique = len({(r["case"], r["node"]) for r in results})
    ok = passed == unique == len(results) == options.expected and passed > 0 and process.returncode == 0
    report = dict(binary_sha256=digest(options.binary.read_bytes()),
                  history_sha256=digest(options.history.read_bytes()),
                  passed=passed, total=len(results), expected=options.expected, ok=ok,
                  equal_area_weight=ref.w, section_normalization=ref.scale,
                  scope="Sampled convexity and join checks, plus exhaustive mesh topology checks.",
                  checks=results)
    if options.report:
        atomic(options.report, (json.dumps(report, indent=2, allow_nan=False)+"\n").encode())
    print(f"{passed}/{len(results)} G2 setback nodes passed, expected {options.expected}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
