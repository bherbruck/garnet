"""Screen bore clearance on the actual OBJ triangles, independent of the field."""
import argparse
import json
from pathlib import Path
import numpy as np
from audit import load_obj


def trace(path, axes):
    vertices, faces = load_obj(path)
    count = 0
    for name, start, end, clearance in axes:
        a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        z = (b-a) / np.linalg.norm(b-a)
        x = np.cross(z, [0., 1., 0.])
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        # In this frame every ray is vertical. Cull triangle bounding boxes
        # first, then solve for barycentric weights at the projected point.
        chart = ((vertices-a) @ np.column_stack([x, y, z]))[faces]
        lo, hi = chart.min(axis=1), chart.max(axis=1)
        length = np.linalg.norm(b-a)
        for u, v in [(0, 0), (clearance, 0), (-clearance, 0), (0, clearance), (0, -clearance)]:
            ids = ((lo[:, 0] <= u) & (hi[:, 0] >= u) & (lo[:, 1] <= v) & (hi[:, 1] >= v)
                   & (lo[:, 2] <= length) & (hi[:, 2] >= 0))
            p, q, r = chart[ids].transpose(1, 0, 2)
            e, f = q-p, r-p
            det = e[:, 0]*f[:, 1] - f[:, 0]*e[:, 1]
            live = np.abs(det)>1e-13
            du, dv = u-p[:, 0], v-p[:, 1]
            s = ((du*f[:, 1]-dv*f[:, 0])[live])/det[live]
            t = ((dv*e[:, 0]-du*e[:, 1])[live])/det[live]
            d = p[live, 2] + s*e[live, 2] + t*f[live, 2]
            if np.any((s>=-1e-9) & (t>=-1e-9) & (s+t<=1+1e-9) & (d>=0) & (d<=length)):
                raise ValueError(f"{name} blocked at offset {u}, {v}")
            count += 1
    return dict(triangles=len(faces), passages=len(axes), clear_segments=count)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    out = cli.parse_args().folder
    features = json.loads((out/"rook/rook.json").read_text(encoding="utf8"))["features"]
    x = 36-features[1]["height"]
    intake = [("intake", [x-5, 0, -5], [x+75, 0, 75], 2.5)]
    for row in features:
        if row["id"].endswith("-center"):
            x, y = row["at"]["x"], row["at"]["y"]
            intake.append((row["id"], [x, y, -5], [x, y, 35], 2))
    report = {"rook": trace(out/"rook/rook.obj", intake),
              "hybrid": trace(out/"hybrid/hybrid.obj", [("reamed", [0, 0, -25], [0, 0, 29], 5.5)])}
    (out/"passages.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
