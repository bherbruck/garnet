"""Inspect triangular OBJ, STL or Garnet preview .bin files, in millimetres.

Run python -B tools/quality.py before.obj after.stl --report comparison.json
NumPy only. STL always welds exactly coincident vertices. For OBJ and .bin
add --weld to reindex exact Cartesian matches, e.g. duplicated STEP seams.

Angles describe individual facets. Aspect = sqrt(3)/2 times longest edge
divided by minimum altitude. Mean ratio = 4 sqrt(3) area / sum(edge²).
An equilateral triangle scores 1 on both. Low mean ratio and high aspect
indicate skinny elements. Zero-area triangles have angle and quality zero
and are excluded from finite aspect ratios. Topology checks are combinatorial.
"""
from __future__ import annotations

import argparse
from array import array
import json
import math
from pathlib import Path
import struct

import numpy as np


def _obj(path):
    xyz, faces = array("d"), array("q")
    with path.open("rb") as stream:
        for i, line in enumerate(stream, 1):
            row = line.partition(b"#")[0].split()
            if not row:
                continue
            if row[0] == b"v":
                if len(row) != 4:
                    raise ValueError(f"expected xyz vertex at line {i}")
                xyz.extend(map(float, row[1:]))
            elif row[0] == b"f":
                if len(row) != 4:
                    raise ValueError(f"expected triangle at line {i}")
                for token in row[1:]:
                    index = int(token.split(b"/", 1)[0])
                    if index == 0:
                        raise ValueError(f"invalid OBJ index at line {i}")
                    faces.append(index - 1 if index > 0 else len(xyz)//3 + index)
    return np.frombuffer(xyz, np.float64).reshape(-1, 3), np.frombuffer(faces, np.int64).reshape(-1, 3)


def _stl(path):
    with path.open("rb") as stream:
        header = stream.read(84)
        if len(header) == 84 and 84 + 50 * struct.unpack_from("<I", header, 80)[0] == path.stat().st_size:
            dtype = np.dtype([("normal", "<3f"), ("xyz", "<f4", (3, 3)), ("tag", "<u2")])
            points = np.fromfile(stream, dtype=dtype)["xyz"].reshape(-1, 3)
        else:
            stream.seek(0)
            vertices = array("d")
            for line in stream:
                row = line.split()
                if row and row[0].lower() == b"vertex":
                    if len(row) != 4:
                        raise ValueError("invalid ASCII STL vertex")
                    vertices.extend(map(float, row[1:]))
            points = np.frombuffer(vertices, np.float64).reshape(-1, 3)
    return points, np.arange(len(points)).reshape(-1, 3)


def _preview(path):
    with path.open("rb") as stream:
        n, m = struct.unpack("<II", stream.read(8))
        if path.stat().st_size not in (8+(n+m)*12, 8+(n+4*m)*12):
            raise ValueError("invalid Garnet binary preview length")
        return (np.fromfile(stream, "<f4", 3*n).reshape(-1, 3),
                np.fromfile(stream, "<u4", 3*m).reshape(-1, 3))


def _summary(values):
    if not len(values):
        return None
    levels = (0, 1, 5, 25, 50, 75, 95, 99, 100)
    names = ("min", "p01", "p05", "p25", "median", "p75", "p95", "p99", "max")
    return dict(zip(names, np.percentile(values, levels).tolist()))


def _components(n, u, v):
    # Point connectivity, including the two fans of a pinched vertex.
    roots = np.arange(n)
    while len(u):
        x, y = roots[u], roots[v]
        mask = x != y
        u, v = x[mask], y[mask]
        np.minimum.at(roots, np.maximum(u, v), np.minimum(u, v))
        while not np.array_equal(roots, roots[roots]):
            roots = roots[roots]
    return int(np.count_nonzero(roots == np.arange(n)))


def _topology(points, faces):
    n = len(points)
    corners = faces.ravel()
    degree = np.bincount(corners, minlength=n)
    unused = int((degree == 0).sum())
    targets = np.roll(faces, -1, axis=1).ravel()
    # One scalar key per undirected edge. Sorting retains the two directed uses.
    keys = np.minimum(corners, targets) * n + np.maximum(corners, targets)
    order = keys.argsort()
    ids, first, count = np.unique(keys[order], return_index=True, return_counts=True)
    u, v = ids // n, ids % n
    pairs = first[count == 2]
    mismatch = int((corners[order[pairs]] != targets[order[pairs+1]]).sum())
    boundary = int((count == 1).sum())
    overused = int((count > 2).sum())
    paired = not (mismatch or boundary or overused or np.any(u == v))
    pinches = None
    if paired:
        # next(twin(corner)) traverses one directed fan. Repeated doubling
        # labels each cyclic fan by its smallest corner ID.
        twins = np.empty_like(order)
        twins[order] = order.reshape(-1, 2)[:, ::-1].ravel()
        successor = twins + np.where(twins % 3 == 2, -2, 1)
        labels = np.arange(len(corners))
        for _ in range(int(degree.max()).bit_length()):
            labels = np.minimum(labels, labels[successor])
            successor = successor[successor]
        reps = corners[labels == np.arange(len(corners))]
        pinches = int((np.bincount(reps) > 1).sum())
    edge_lengths = np.linalg.norm(points[u] - points[v], axis=1)
    sorted_faces = np.sort(faces, axis=1)
    unique = len(np.unique(sorted_faces, axis=0))
    return dict(vertices=n, referenced_vertices=n-unused, unreferenced=unused,
                triangles=len(faces), duplicate_faces=len(faces)-unique,
                edges=len(u), boundary_edges=boundary, overused_edges=overused,
                orientation_mismatches=mismatch, opposite_edge_pairs_ok=paired,
                split_fan_vertices=pinches,
                vertex_components=_components(n, u, v)-unused,
                euler=n-unused-len(u)+len(faces),
                edge_length_mm=_summary(edge_lengths),
                zero_length_edges=int((edge_lengths == 0).sum()))


def measure(points, faces):
    """Return diagnostics for a finite indexed triangle mesh. No geometry repair."""
    points = np.asarray(points, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    if not len(faces) or not np.isfinite(points).all() or faces.min() < 0 or faces.max() >= len(points):
        raise ValueError("empty, nonfinite or out-of-range mesh")
    report = _topology(points, faces)
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    ab, ac, bc = b-a, c-a, c-b
    normal = np.cross(ab, ac)
    twice_area = np.linalg.norm(normal, axis=1)
    valid = twice_area > 0
    sq = np.stack([np.einsum("ij,ij->i", e, e) for e in (ab, ac, bc)], axis=1)
    longest = sq.max(axis=1)
    aspect = (math.sqrt(3)/2) * longest[valid] / twice_area[valid]
    ratio = np.zeros(len(faces))
    ratio[valid] = 2 * math.sqrt(3) * twice_area[valid] / sq[valid].sum(axis=1)
    # atan2 remains well conditioned for near-0 and near-180 degree angles.
    dot = np.stack([np.einsum("ij,ij->i", x, y)
                    for x, y in ((ab, ac), (-ab, bc), (ac, bc))], axis=1)
    angles = np.degrees(np.arctan2(twice_area[:, None], dot))
    smallest = angles.min(axis=1)
    smallest[~valid] = 0
    total = float(twice_area.sum())
    counts = {}
    for limit in (1, 5, 10, 15, 20, 30):
        low = smallest < limit
        counts[str(limit)] = dict(triangles=int(low.sum()), percent=float(100 * low.mean()),
                                  area_percent=float(100 * twice_area[low].sum()/total) if total else None)
    origin = a[0]
    signed = math.fsum(np.einsum("ij,ij->i", a-origin, normal)) / 6
    degenerate = int((~valid).sum())
    closed = (report["opposite_edge_pairs_ok"] and report["split_fan_vertices"] == 0 and
              not (report["duplicate_faces"] or report["unreferenced"] or degenerate))
    report.update(closed_oriented_manifold=closed, degenerate_triangles=degenerate,
                  signed_volume_mm3=signed if closed else None, area_mm2=0.5*total,
                  triangle_area_mm2=_summary(0.5*twice_area), min_angle_deg=_summary(smallest),
                  max_angle_deg=_summary(angles.max(axis=1)), min_angle_below_deg=counts,
                  aspect_ratio=_summary(aspect), mean_ratio_quality=_summary(ratio),
                  aspect_above_10=int((aspect > 10).sum()))
    return report


def inspect(path, weld=False):
    path = Path(path)
    kind = path.suffix.lower()
    reader = {".obj": _obj, ".stl": _stl, ".bin": _preview}.get(kind)
    if reader is None:
        raise ValueError("supply triangular OBJ, STL or Garnet preview .bin")
    xyz, faces = reader(path)
    raw_count = len(xyz)
    weld = weld or kind == ".stl"
    if weld:
        if not len(faces) or faces.min() < 0 or faces.max() >= len(xyz):
            raise ValueError("empty or out-of-range mesh")
        xyz, remap = np.unique(xyz, axis=0, return_inverse=True)
        faces = remap.reshape(-1)[faces]
    return dict(source=path.name, exact_weld=weld, input_vertices=raw_count, **measure(xyz, faces))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--weld", action="store_true", help="merge identical XYZ positions")
    parser.add_argument("--report", type=Path, help="also write results to JSON")
    args = parser.parse_args()
    if args.report and (args.report.suffix.lower() != ".json" or
                        args.report.resolve() in {p.resolve() for p in args.files}):
        parser.error("choose a separate .json report")
    try:
        text = json.dumps([inspect(p, args.weld) for p in args.files], indent=2, allow_nan=False)
        if args.report:
            args.report.write_text(text + "\n", encoding="utf-8")
        print(text)
    except (ValueError, OSError, struct.error) as exc:
        parser.exit(1, f"quality: {exc}\n")


if __name__ == "__main__":
    main()
