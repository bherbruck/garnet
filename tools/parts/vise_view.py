"""Exact display tools for the native request histories produced by vise.py.

Extrusion tools work in the input sketch's plane. Turned and helical tools
retain the complete meridian in local (radius, axial coordinate) space.
Unsupported edits fall back to the supplied mesh.
"""
import math


def _need(condition):
    if not condition:
        raise ValueError("Unsupported feature")


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _xyz(v):
    _need(len(v) == 3 and all(math.isfinite(c) for c in v))
    return dict(zip("xyz", v))


def _tool(f, op, kind, center, length, width, height, direction=(1, 0), **extra):
    # Rotate the sketch basis for an oblique cutting box.
    _need(length > 0 and height > 0 and width >= 0)
    u, v = direction
    x, y, z = (f[k] for k in "xyz")
    origin = [o + center[0]*a + center[1]*b + center[2]*c
              for o, a, b, c in zip(f["origin"], x, y, z)]
    return dict(op=op, kind=kind, center=_xyz(origin),
                x=_xyz([u*a+v*b for a, b in zip(x, y)]),
                y=_xyz([u*b-v*a for a, b in zip(x, y)]), z=_xyz(z),
                length=length, width=width, height=height,
                rim=0, corner=0, bevel=0, edge="both", chamfer=0, blend=0,
                amplitude=0, combine=None, spans=[], **extra)


def _loop(seq):
    _need(len(seq) >= 3)
    points = []
    for i, edge in enumerate(seq):
        a, b = edge["line"]
        _need(len(a) == 2 and a != b and b == seq[(i+1) % len(seq)]["line"][0])
        _need(all(math.isfinite(x) for x in a))
        points.append(a)
    return points


def _turn(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _inside(poly, p):
    return all(_turn(poly[i-1], b, p) >= 0 for i, b in enumerate(poly))


def _rectangle(f, h, op, left, right, low, high):
    return _tool(f, op, "box", ((left+right)/2, (low+high)/2, h/2),
                 right-left, high-low, h)


def _polygon(f, h, points):
    # The stepped jaws are the union of a convex head and a rectangular
    # stem. Extend the stem into the head to avoid a buried coincident face.
    reflex = [b for i, b in enumerate(points)
              if _turn(points[i-1], b, points[(i+1) % len(points)]) < 0]
    stem = None
    if reflex:
        _need(len(reflex) == 2 and reflex[0][1] == reflex[1][1])
        shoulder = reflex[0][1]
        a, b = sorted(p[0] for p in reflex)
        bottom = min(p[1] for p in points)
        _need(sorted(p for p in points if p[1] < shoulder) == [[a, bottom], [b, bottom]])
        points = [p for p in points if p[1] >= shoulder]
        overlap = (shoulder + min(p[1] for p in points if p[1] > shoulder))/2
        _need(all(_inside(points, (u, overlap)) for u in (a, b)))
        stem = _rectangle(f, h, "join", a, b, bottom, overlap)
    _need(all(_inside(points, p) for p in points))
    xs, ys = zip(*points)
    left, right, low, high = min(xs), max(xs), min(ys), max(ys)
    tools = [_rectangle(f, h, "base", left, right, low, high)]
    # Every exterior half-plane is represented inside the stock by one
    # oriented box. Its depth and tangent span exceed the stock diagonal.
    bound = math.hypot(right-left, high-low)
    for i, (x, y) in enumerate(points):
        a, b = points[i-1]
        if (a == x and x in (left, right)) or (b == y and y in (low, high)):
            continue
        length = math.hypot(x-a, y-b)
        u, v = (x-a)/length, (y-b)/length
        center = ((a+x)/2 + v*bound, (b+y)/2 - u*bound, h/2)
        tools.append(_tool(f, "cut", "box", center, 2*bound, 2*bound, 2*h, (u, v)))
    if stem:
        tools.append(stem)
    return tools


def _rounded(f, h, seq):
    # Recognize four equal quarter arcs joined by common axis tangents.
    _need(len(seq) == 8)
    arcs = [seq[i]["arc"] for i in range(0, 8, 2)]
    r = arcs[0]["radius"]
    right, high = arcs[0]["center"]
    left, low = arcs[2]["center"]
    _need(left < right and low < high and r > 0)
    expected = [(right, high), (left, high), (left, low), (right, low)]
    tangent = [(0, r), (-r, 0), (0, -r), (r, 0)]
    for i, arc in enumerate(arcs):
        _need(arc["radius"] == r and tuple(arc["center"]) == expected[i])
        _need(arc["start"] == i*math.pi/2 and arc["sweep"] == math.pi/2)
        dx, dy = tangent[i]
        ends = [[x+dx, y+dy] for x, y in (expected[i], expected[(i+1) % 4])]
        _need(seq[2*i+1]["line"] == ends)
    tools = [_rectangle(f, h, "base", left-r, right+r, low, high),
             _rectangle(f, h, "join", left, right, low-r, high+r)]
    for x, y in expected:
        tools.append(_tool(f, "join", "circle", (x, y, h/2), 2*r, 0, h))
    return tools


def _extrude(cmd):
    f, h = cmd["frame"], cmd["height"]
    outer, *holes = cmd["profile"]
    if "arc" in outer[0]:
        tools = _rounded(f, h, outer)
    else:
        tools = _polygon(f, h, _loop(outer))
    for hole in holes:
        _need(len(hole) == 1)
        arc = hole[0]["arc"]
        _need(abs(arc["sweep"]) == math.tau)
        x, y = arc["center"]
        tools.append(_tool(f, "cut", "circle", (x, y, h/2), 2*arc["radius"], 0, 2*h))
    return tools


def _turned(commands):
    cmd = commands[0]
    f = cmd["frame"]
    _need(len(cmd["profile"]) == 1)
    loop = _loop(cmd["profile"][0])
    radii, levels = zip(*loop)
    _need(min(radii) >= 0)
    profile = loop + [loop[0]]
    diameter = 2*max(radii)
    # Center is the original frame origin, so z in the profile is not
    # shifted. Keep the closing edge on the axis for polygon containment.
    if cmd["cmd"] == "revolve":
        _need(len(commands) == 1 and abs(cmd["angle"]) == math.tau)
        return [_tool(f, "base", "revolve", (0, 0, 0), diameter, diameter,
                      max(levels)-min(levels), profile=profile)]

    # The screw is clipped axially by a coaxial cylinder. Its radius must
    # contain the whole swept profile, otherwise a radial cut is also needed.
    _, cylinder, cut = commands
    _need(cmd["cmd"] == "screw" and cylinder["cmd"] == "cylinder")
    _need(cut["cmd"] == "intersection" and {cut["a"], cut["b"]} == {1, 2})
    _need(cylinder["radius"] >= max(radii) and cylinder["frame"]["z"] == f["z"])
    delta = [a-b for a, b in zip(cylinder["frame"]["origin"], f["origin"])]
    _need(_dot(delta, f["x"]) == 0 and _dot(delta, f["y"]) == 0)
    lo = _dot(delta, f["z"])
    hi = lo + cylinder["height"]
    rise, angle = cmd["rise"], cmd["angle"]
    _need(rise > 0 and angle > 0 and min(radii) > 0)
    _need(lo >= max(levels) and hi <= min(levels) + angle*rise)
    return [_tool(f, "base", "screw", (0, 0, 0), diameter, diameter, hi-lo,
                  profile=profile, rise=rise, angle=angle, clip=[lo, hi])]


def analytic(history):
    """Decode a vise history, returning resolved tools or None if unsupported."""
    try:
        if not isinstance(history, list) or not history:
            return None
        commands = []
        for cmd in history:
            if cmd["cmd"] in ("check", "volume", "mesh"):
                _need(cmd["s"] == len(commands))
            else:
                commands.append(cmd)
        if len(commands) == 1 and commands[0]["cmd"] == "extrude":
            tools = _extrude(commands[0])
        else:
            tools = _turned(commands)
        for i, tool in enumerate(tools):
            tool["id"] = f"vise-{i}"
        return tools
    except (KeyError, ValueError, TypeError, IndexError, ArithmeticError):
        return None
