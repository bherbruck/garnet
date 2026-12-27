"""Sampled geometric G2 audit of three rings of rational Bezier patches in axial order.
Run python check_transition.py [--corners] plan.json with Python 3 and NumPy installed.
"""
import json
import math
import sys

import numpy as np


def controls(document):
    patches = document["patches"]
    if not isinstance(patches, list) or len(patches) < 6 or len(patches) % 3:
        raise ValueError("expected 3 rings with the same number of patches (at least two each)")
    first = patches[0]["rows"]
    if len(first) != 6 or not 3 <= len(first[0]) <= 21:
        raise ValueError("expected six axial rows of 3 to 21 angular controls")
    nu = len(first[0])
    net = np.empty((len(patches), 6, nu, 4))
    for p, patch in enumerate(patches):
        rows = patch["rows"]
        if len(rows) != 6 or any(len(row) != nu for row in rows):
            raise ValueError(f"patch {p} must have six rows of {nu} angular controls")
        for j, row in enumerate(rows):
            for i, point in enumerate(row):
                values = [point[key] for key in "xyzw"]
                if any(type(v) not in (float, int) for v in values):
                    raise ValueError(f"invalid control in patch {p}, row {j}, column {i}")
                net[p, j, i] = values
    if not np.isfinite(net).all() or np.any(net[..., 3] <= 0):
        raise ValueError("coordinates must be finite and weights positive and finite")
    size = float(np.linalg.norm(np.ptp(net[..., :3].reshape(-1, 3), axis=0)))
    if size <= 0:
        raise ValueError("zero extent")
    # Center the control net before differentiation for translated parts.
    net[..., :3] -= net[0, 0, 0, :3].copy()
    net[..., 3] /= np.max(net[..., 3], axis=(1, 2), keepdims=True)
    net[..., :3] *= net[..., 3:]
    return net, size


def bernstein(n, t):
    return np.column_stack([math.comb(n, i) * t**i * (1 - t)**(n - i)
                            for i in range(n + 1)])


def derivatives(net, u, v):
    """Evaluate position and first and second derivatives at paired samples."""
    degree_u, degree_v = net.shape[2] - 1, net.shape[1] - 1

    def h(du, dv):
        # Differentiate the homogeneous polynomial by forward differences.
        d = net
        for k in range(du):
            d = (degree_u - k) * np.diff(d, axis=2)
        for k in range(dv):
            d = (degree_v - k) * np.diff(d, axis=1)
        basis = bernstein(degree_v - dv, v)[:, :, None] * bernstein(degree_u - du, u)[:, None, :]
        return basis.reshape(len(u), -1) @ d.reshape(len(net), -1, 4)

    p, pu, pv = h(0, 0), h(1, 0), h(0, 1)
    weight = p[..., 3:]
    if np.any(weight <= 0):
        raise ValueError("zero rational denominator")
    point = p[..., :3] / weight

    def quotient(d):
        return (d[..., :3] - point * d[..., 3:]) / weight

    # Differentiate H_xyz = W * point twice, including the mixed term.
    a, b = quotient(pu), quotient(pv)
    wu, wv = pu[..., 3:] / weight, pv[..., 3:] / weight
    aa = quotient(h(2, 0)) - 2 * a * wu
    ab = quotient(h(1, 1)) - a * wv - b * wu
    bb = quotient(h(0, 2)) - 2 * b * wv
    return point, a, b, aa, ab, bb


def norm(x):
    return np.linalg.norm(x, axis=-1)


def dot(x, y):
    return np.sum(x * y, axis=-1)


def geometry(net, u, v, size):
    point, a, b, aa, ab, bb = derivatives(net, u, v)
    cross = np.cross(a, b)
    area = norm(cross)
    speed_a, speed_b = norm(a), norm(b)
    if np.any(np.minimum(speed_a, speed_b) <= size * 1e-13):
        raise ValueError("singular or numerically unresolved partial derivative")
    sine = area / (speed_a * speed_b)
    if np.any(sine <= 1e-10):
        raise ValueError("singular or nearly parallel surface tangents")
    normal = cross / area[..., None]

    # Dual vectors convert a world-space tangent to parameter increments.
    # Express the second fundamental form in Cartesian space to compare all
    # normal curvatures, including the twist term, across reparametrizations.
    dual_u = np.cross(b, normal) / area[..., None]
    dual_v = np.cross(normal, a) / area[..., None]
    dual = np.stack((dual_u, dual_v), axis=-2)
    e, f, g = dot(normal, aa), dot(normal, ab), dot(normal, bb)
    second = np.stack((e, f, f, g), axis=-1).reshape(*area.shape, 2, 2)
    curvature = dual.swapaxes(-1, -2) @ second @ dual
    if not all(np.isfinite(x).all() for x in (point, normal, curvature, area, sine)):
        raise ValueError("nonfinite surface geometry")
    return point, normal, curvature, area, sine


def compare(left, right):
    p, n, shape = left[:3]
    q, m, other = right[:3]
    delta = shape - other
    # At a shared tangent plane, the largest absolute eigenvalue equals
    # the maximum normal curvature discrepancy over all unit tangents.
    eigenvalues = np.linalg.eigvalsh((delta + delta.swapaxes(-1, -2)) / 2)
    return {
        "position": float(norm(p - q).max()),
        "unit_normal": float(norm(n - m).max()),
        "normal_curvature": float(np.abs(eigenvalues).max()),
    }


def audit(document, corners=False):
    net, size = controls(document)
    t = np.linspace(0.0, 1.0, 257)
    zeros, ones = np.zeros_like(t), np.ones_like(t)
    count = len(net) // 3
    sections = np.arange(len(net)).reshape(3, count)
    following = np.roll(sections, -1, axis=1).ravel()
    angular = compare(geometry(net, ones, t, size),
                       geometry(net[following], zeros, t, size))
    axial = compare(geometry(net[:-count], t, ones, size),
                    geometry(net[count:], t, zeros, size))
    s = np.linspace(0.0, 1.0, 33)
    u, v = np.meshgrid(s, s)
    _, _, _, jacobian, sine = geometry(net, u.ravel(), v.ravel(), size)
    maxima = {key: max(axial[key], angular[key]) for key in axial}
    tolerances = {"position": 1e-10 * size, "unit_normal": 1e-9,
                  "normal_curvature": 1e-7 / size}
    axial_ok = all(axial[key] <= tolerances[key] for key in axial)
    angular_ok = all(angular[key] <= tolerances[key]
                     for key in (["position"] if corners else tolerances))
    return {
        "passed": axial_ok and angular_ok,
        "axial_G2_passed": axial_ok,
        "angular_requirement": "C0" if corners else "G2",
        "angular_passed": angular_ok,
        "degree_u": net.shape[2] - 1,
        "degree_v": net.shape[1] - 1,
        "samples_per_seam": len(t),
        "axial_seams": 2 * count,
        "angular_seams_including_wrap": len(net),
        "axial_max": axial,
        "angular_max": angular,
        "max_error": maxima,
        "tolerance": tolerances,
        "regularity_grid_per_patch": [len(s), len(s)],
        "min_jacobian": float(jacobian.min()),
        "min_tangent_sine": float(sine.min()),
    }


def main():
    try:
        args = sys.argv[1:]
        corners = "--corners" in args
        if corners:
            args.remove("--corners")
        if len(args) != 1:
            raise ValueError("usage: python check_transition.py [--corners] plan.json")
        with open(args[0], encoding="utf-8-sig") as source, np.errstate(
                divide="raise", over="raise", invalid="raise"):
            report = audit(json.load(source), corners=corners)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, np.linalg.LinAlgError) as exc:
        report = {"passed": False, "error": str(exc)}
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
