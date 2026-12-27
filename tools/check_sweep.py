"""Check an entire quintic transition for crossings of sampled moving chords.

The decision uses exact arithmetic on decimal JSON controls. Angular sampling
still limits the conclusion to the polygon. See docs/sweep.md for scope.
"""
import argparse
import json
from fractions import Fraction as F
from math import comb, gcd, isqrt, lcm

import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def outline_rows(plan):
    """Check the interpolating row pattern before reducing motion to a line."""
    patches = plan["patches"]
    n, remainder = divmod(len(patches), 3)
    require(not remainder and n >= 2, "expected three rings of at least two patches")
    size = len(patches[0]["rows"][0])
    require(3 <= size <= 21, "expected angular degree 2 through 20")
    rings = []
    heights = []
    for k in range(3):
        ring = []
        for patch in patches[k*n:(k+1)*n]:
            rows = patch["rows"]
            require(len(rows) == 6 and all(len(row) == size for row in rows),
                    "inconsistent control dimensions")
            for row in rows:
                for p in row:
                    require(all(type(p[key]) in (int, F) for key in "xyzw") and p["w"] > 0,
                            "expected finite coordinates and positive weights")
                require(all(p["z"] == row[0]["z"] for p in row), "height varies by angle")
            z = [row[0]["z"] for row in rows]
            require(all(a < b for a, b in zip(z, z[1:])), "non-increasing height controls")
            if not ring:
                heights.append(z)
            require(z == heights[k], "inconsistent angular heights")
            ring.append([[(p["x"], p["y"], p["w"]) for p in row] for row in rows])
        rings.append(ring)

    lower, upper = [], []
    for before, change, after in zip(*rings):
        a, b = change[0], change[-1]
        require(before == [a]*6 and after == [b]*6 and change == [a]*3 + [b]*3,
                "expected constant collars and quintic 000111 blend")
        require(all(p[2] == q[2] for p, q in zip(a, b)), "weights vary across the blend")
        lower.append(a)
        upper.append(b)
    gap_z = max(abs(a[-1] - b[0]) for a, b in zip(heights, heights[1:]))
    gap_xy = max(abs(loop[i-1][-1][axis] - loop[i][0][axis])
                 for loop in (lower, upper) for i in range(n) for axis in (0, 1))
    require(max(gap_z, gap_xy) <= F(1, 10**9), "plan seam exceeds 1e-9 mm")
    return lower, upper, gap_xy, gap_z


def sample(loop, steps):
    """Choose the outgoing span's initial control at each angular seam."""
    degree = len(loop[0]) - 1
    # Uniform rational parameters j / steps. The common steps**degree cancels.
    basis = [[comb(degree, i) * j**i * (steps-j)**(degree-i) for i in range(degree+1)]
             for j in range(steps)]
    for span in loop:
        for row in basis:
            weights = [c*p[2] for c, p in zip(row, span)]
            total = sum(weights)
            yield tuple(F(sum(w*p[k] for w, p in zip(weights, span)), total) for k in (0, 1))


def motion(a, b):
    """Linear motion with one common positive integer denominator."""
    d = lcm(*(x.denominator for x in (*a, *b)))
    return (int(a[0]*d), int(a[1]*d), int((b[0]-a[0])*d), int((b[1]-a[1])*d), d)


def displacement(p, q):
    # The positive common denominator has no influence on signs or roots.
    return tuple(p[i]*q[4] - q[i]*p[4] for i in range(4))


def polynomials(p, a, b):
    """Return cross(A-P, B-P) and dot(A-P, B-P) in descending powers."""
    x, y, u, v = displacement(a, p)
    X, Y, U, V = displacement(b, p)
    return ((u*V - v*U, u*Y + x*V - v*X - y*U, x*Y - y*X),
            (u*U + v*V, u*X + x*U + v*Y + y*V, x*X + y*Y))


def sign(x):
    return (x > 0) - (x < 0)


def radical_sign(a, b, d):
    """Sign of a + b sqrt(d), using integer comparisons only."""
    if not b or not d:
        return sign(a)
    if not a or sign(a) == sign(b):
        return sign(b)
    return sign(a) * sign(a*a - b*b*d)


# A root is (p + r sqrt(d)) / q, where q > 0 and r is -1, 0 or 1.
ZERO = (0, 0, 0, 1)
ONE = (1, 0, 0, 1)


def roots(a, b, c):
    if not a:
        if b:
            yield (-c*sign(b), 0, 0, abs(b))
        return
    factor = gcd(a, b, c)
    a, b, c = (k*sign(a)//factor for k in (a, b, c))
    disc = b*b - 4*a*c
    if disc >= 0:
        yield (-b, -1, disc, 2*a)
        if disc:
            yield (-b, 1, disc, 2*a)


def contact(cross, dot, adjacent=False):
    """Find any collinear instant with the requested position on the line."""
    a, b, c = dot
    if any(cross):
        candidates = roots(*cross)
    else:
        # Persistent collinearity. A quadratic reaches extrema at the ends
        # or where its derivative vanishes.
        candidates = (ZERO, ONE, *roots(0, 2*a, b))
    for p, r, d, q in candidates:
        if radical_sign(p, r, d) < 0 or radical_sign(p-q, r, d) > 0:
            continue
        s = radical_sign(a*(p*p + r*r*d) + b*p*q + c*q*q, r*(2*a*p + b*q), d)
        # Nonadjacent contact means point between the ends, inclusive.
        # At a shared endpoint, only two rays in the same direction overlap.
        if (s > 0) == adjacent:
            return p, r, d, q
    return None


def intersect(a, b, c, d):
    tests = [polynomials(*triple) for triple in
             ((a, c, d), (b, c, d), (c, a, b), (d, a, b))]
    x, y, z, w = (sign(cross[2]) for cross, _ in tests)
    if x*y < 0 and z*w < 0:
        return ZERO
    for cross, dot in tests:
        hit = contact(cross, dot)
        if hit is not None:
            return hit
    return None


def enclosure(root):
    """Outward dyadic bounds for display only. Width at most 2**-48."""
    p, r, d, q = root
    scale = 1 << 48
    # Floor of r * sqrt(d) * scale, including the negative irrational case.
    square = d * scale**2
    k = isqrt(square)
    numerator = p*scale + r*k - int(r < 0 and k*k != square)
    low = numerator // q
    exact = radical_sign(p*scale-low*q, r*scale, d) == 0
    return [low/scale, (low + int(not exact))/scale]


def candidate_pairs(start, end):
    """Reject strictly separated pairs with O(n) NumPy scratch, using ranks."""
    n = len(start)
    bounds = []
    for axis in (0, 1):
        values = [pt[axis] for pt in (*start, *end)]
        rank = {v: i for i, v in enumerate(sorted(set(values)))}
        x = np.array([rank[v] for v in values], dtype=np.int64).reshape(2, n)
        y = np.roll(x, -1, axis=1)
        bounds.append((np.minimum(x, y), np.maximum(x, y)))
    for i in range(n-2):
        # At both stations the same segment lies strictly on one side.
        # Every endpoint difference is linear, so that order persists.
        offset = i + 2
        keep = np.ones(n-offset, dtype=bool)
        if i == 0:
            keep[-1] = False
        for low, high in bounds:
            keep &= ~((high[0, i] < low[0, offset:]) & (high[1, i] < low[1, offset:]))
            keep &= ~((low[0, i] > high[0, offset:]) & (low[1, i] > high[1, offset:]))
        for j in np.flatnonzero(keep):
            yield i, offset + int(j)


def polygon(start, end):
    n = len(start)
    require(n == len(end) and n >= 3, "need corresponding polygons with at least three chords")
    vertices = [motion(a, b) for a, b in zip(start, end)]
    result = {"passed": False, "chords": n, "nonadjacent_pairs": n*(n-3)//2,
              "nonadjacent_pairs_tested_after_filter": 0}

    def failure(reason, i, j, hit):
        return dict(result, reason=reason, chords_involved=[i, j],
                    blend_fraction_bounds=enclosure(hit))

    for i, p in enumerate(vertices):
        q = vertices[(i+1) % n]
        hit = contact(*polynomials(p, q, q))
        if hit is not None:
            return failure("collapsed chord", i, i, hit)
        hit = contact(*polynomials(p, vertices[i-1], q), adjacent=True)
        if hit is not None:
            return failure("adjacent overlap", (i-1) % n, i, hit)
    for i, j in candidate_pairs(start, end):
        result["nonadjacent_pairs_tested_after_filter"] += 1
        hit = intersect(vertices[i], vertices[i+1], vertices[j], vertices[(j+1) % n])
        if hit is not None:
            return failure("nonadjacent intersection", i, j, hit)
    result["passed"] = True
    return result


def audit(plan, steps):
    lower, upper, gap_xy, gap_z = outline_rows(plan)
    result = polygon(list(sample(lower, steps)), list(sample(upper, steps)))
    result.update(chords_per_span=steps, spans=len(lower),
                  max_angular_endpoint_adjustment_mm=float(gap_xy),
                  max_axial_seam_gap_mm=float(gap_z),
                  scope="angular chord polygon at all blend fractions")
    return result


def self_test():
    # Four controls provide both moving and stationary segment cases.
    def fixed(x, y):
        return motion((x, y), (x, y))

    def check(condition, label):
        if not condition:
            raise AssertionError(label)

    zero = fixed(0, 0)
    check(intersect(fixed(-1, 0), fixed(1, 0), fixed(0, -1), fixed(0, 1)) == ZERO,
          "initial proper crossing")
    # The window [1/3 - 2^-50, 1/3] contains no multiple of 1/4096.
    h = F(1, 3)
    eps = F(1, 2**50)
    c = motion((-h, 0), (1-h, 0))
    d = motion((-h+eps, 0), (1-h+eps, 0))
    hit = intersect(fixed(0, -1), fixed(0, 1), c, d)
    check(hit is not None and all(not h-eps <= F(i, 4096) <= h for i in range(4097)),
          "narrow crossing between stations")
    # Determinant -(3s-1)^2 only touches zero, with no sign change.
    a = motion((1, -1), (1, 2))
    b = motion((-2, 1), (1, -2))
    tangent = contact(*polynomials(zero, a, b))
    check(tangent is not None and enclosure(tangent)[0] <= h <= enclosure(tangent)[1],
          "isolated double root")
    check(contact((2, 0, -1), (0, -2, 1)) is not None and
          contact((2, 0, -1), (0, 2, -1)) is None, "irrational root dot signs")
    check(contact((0, 0, 0), (9, -6, 1)) is not None, "persistent collinearity")
    square = [(0, 0), (2, 0), (2, 2), (0, 2)]
    check(polygon(square, [(x+7, y-1) for x, y in square])["passed"], "simple translation")
    check(not polygon(square, square[2:]+square[:2])["passed"], "midway collapse")
    folded = [(0, 0), (2, 0), (1, 0), (1, 2)]
    check(polygon(folded, folded)["reason"] == "adjacent overlap", "backtracking")
    # A closed plan whose two end profiles are simple. The moving top edge
    # grazes the central notch exactly at s = 1/3, then separates again.
    def notch(t):
        return [(8, 2*t), (-8-2*t, -2*t), (-8, -16), (0, 0), (8, -16)]

    plan = {"patches": []}
    for k in range(3):
        for i in range(5):
            rows = []
            for j in range(6):
                path = notch(-1 if 6*k+j < 9 else 2)
                first, last = path[i], path[(i+1) % 5]
                mid = tuple((x+y)//2 for x, y in zip(first, last))
                rows.append([dict(x=x, y=y, z=5*k+j, w=1) for x, y in (first, mid, last)])
            plan["patches"].append({"rows": rows})
    trial = audit(plan, 4)
    check(not trial["passed"] and trial["reason"] == "nonadjacent intersection" and
          trial["blend_fraction_bounds"] == enclosure(tangent), "closed notch plan")
    return {"passed": True, "cases": 9, "narrow_crossing_bounds": enclosure(hit),
            "isolated_tangency_bounds": enclosure(tangent)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", nargs="?")
    parser.add_argument("--steps", type=int, default=32, help="chords per angular span")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            report = self_test()
        else:
            require(args.plan, "specify a plan or --self-test")
            require(args.steps >= 2, "at least two chords per span required")
            with open(args.plan, encoding="utf-8-sig") as source:
                report = audit(json.load(source, parse_float=F), args.steps)
    except (OSError, KeyError, ValueError, TypeError, IndexError, ArithmeticError,
            AssertionError) as error:
        report = {"passed": False, "error": str(error)}
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

