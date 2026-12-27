"""Check the flower pocket's custom CAD transfer by independent Green integrals.

Run beside brep.py, with a resolved JSON plan for examples/profiles/flower.json.
The reference formula assumes this smooth pocket and no offset cusps.
"""
import json
from math import comb, hypot, pi
from pathlib import Path
import sys

import brep


def section(spans):
    """Green's theorem for area. Simpson quadrature for the rational curves."""
    area = perimeter = 0.0
    for segment in spans:
        pts = segment["points"]
        xyz = []
        for p in pts:
            weight = p.get("w", 1.0)
            xyz.append((p["x"] * weight, p["y"] * weight, weight))
        n = len(pts) - 1
        deriv = [[n * (b-a) for a, b in zip(r, s)] for r, s in zip(xyz, xyz[1:])]

        def value(poles, t):
            d = len(poles) - 1
            b = [comb(d, k) * (1 - t)**(d-k) * t**k for k in range(d+1)]
            return [sum(v*c for v, c in zip(row, b)) for row in zip(*poles)]

        steps = 256
        for i in range(steps + 1):
            t = i / steps
            x, y, w = value(xyz, t)
            dx, dy, dw = value(deriv, t)
            coeff = (1 if i in (0, steps) else 4 if i % 2 else 2) / (3 * steps)
            area += coeff * (x * dy - y * dx) / (2 * w**2)
            perimeter += coeff * hypot(w * dx - x * dw, w * dy - y * dw) / w**2
    return area, perimeter


def reference(plan):
    stock, tool = plan["features"]
    brep.require(stock["id"] == "stock" and tool["id"] == "petals" and tool["edge"] == "bottom",
                 "expected the flower pocket plan with bottom rim")
    area, perimeter = section(tool["spans"])
    depth = stock["height"]/2 - (tool["center"]["z"] - tool["height"]/2)
    outer, inner = tool["blend"], tool["rim"]
    # A parallel contour offset by s has area A + P*s + pi*s².
    # A quarter-circle blend offsets by ±r*(1-cos(t)), with dz=r*cos(t)dt.
    # The two integrals below give the linear and quadratic corrections.
    pocket = (depth * area
              + perimeter * (outer**2-inner**2) * (1 - pi/4)
              + pi * (outer**3+inner**3) * (5/3 - pi/2))
    return stock["length"] * stock["width"] * stock["height"] - pocket


if __name__ == "__main__":
    plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    volume = brep.properties(brep.build(plan))["volume_mm3"]
    ideal = reference(plan)
    error = abs(volume/ideal - 1)
    print(json.dumps(dict(ideal_mm3=ideal, occt_mm3=volume, relative_error=error)))
    if error > 1e-6:
        raise ValueError("flower pocket volume outside regression limit")

