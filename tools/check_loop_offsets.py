"""Independently slice the looping cutter case with GEOS planar offsets.

Read a JSON report from an earlier Garnet export. The kernel does not call
this program. No benchmark answers, geometry files or test grades are used.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import LineString


def offset_measures(chords, nodes):
    # Planar cubic from the public swept/bull-nose-along-a-looping-spline
    # problem statement. Its vertical projection is the cutter centre.
    points = np.array([[0., 0.], [30., 20.], [-10., 20.], [20., 0.]])
    t = np.linspace(0., 1., chords + 1)
    u = 1. - t
    path = LineString(np.stack([u**3, 3*u*u*t, 3*u*t*t, t**3], axis=1) @ points)

    def offset(r):
        return path.buffer(r, quad_segs=chords // 2)

    # The upper mill has radius 2 and 1 mm engagement. Below the
    # shoulder the radius is 1.5 + 0.5 sin(angle). Height and slant
    # increments are 0.5 sin(angle) d_angle and 0.5 d_angle.
    stock_area = 2 * (40 * 35 + (40 + 35) * 8)
    upper = offset(2.)
    floor = offset(1.5)
    volume = 40 * 35 * 8 - upper.area
    area = stock_area - upper.area + upper.length + floor.area
    xs, weights = np.polynomial.legendre.leggauss(nodes)
    for x, w in zip(xs, weights):
        angle = (x + 1) * math.pi / 4
        section = offset(1.5 + 0.5 * math.sin(angle))
        ds = 0.5 * w * math.pi / 4
        volume -= ds * math.sin(angle) * section.area
        area += ds * section.length
    return {"volume": volume, "area": area}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JSON from --bench, not an STL file")
    parser.add_argument("--chords", type=int, default=2048)
    parser.add_argument("--nodes", type=int, default=192)
    args = parser.parse_args()
    if args.chords < 4 or args.nodes < 2:
        parser.error("Use at least 4 chords and 2 quadrature nodes")
    report = json.loads(args.report.read_text(encoding="utf-8-sig"))
    if report.get("status") != "ok":
        parser.error("The supplied report does not contain a completed export")
    reference = offset_measures(args.chords, args.nodes)
    diff = {key: value - report[key] for key, value in reference.items()}
    print(json.dumps({"chords": args.chords, "nodes": args.nodes,
                      "offset_measures": reference, "offset_minus_native": diff}))


if __name__ == "__main__":
    main()

