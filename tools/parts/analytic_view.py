"""Resolve a rectangular extrusion, mounted boss and bores for implicit rendering.

The feature history stays authoritative. An unsupported dependency, profile,
or edge selection returns None so the caller can use the native mesh.
"""
import math


_WORLD = dict(origin=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1))


def _require(condition):
    if not condition:
        raise ValueError("unsupported analytic history")


def _number(value):
    _require(type(value) in (int, float) and math.isfinite(value))
    return float(value)


def _vector(value, n=3):
    _require(isinstance(value, (list, tuple)) and len(value) == n)
    return tuple(map(_number, value))


def _vec(v):
    return dict(zip("xyz", v))


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _offset(p, v, distance):
    return tuple(a+b*distance for a, b in zip(p, v))


def _frame(node):
    f = node.get("frame", _WORLD)
    o, x, y, z = (_vector(f[k]) for k in ("origin", "x", "y", "z"))
    cross = (x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0])
    _require(all(abs(_dot(v, v)-1) < 1e-10 for v in (x, y, z)))
    _require(abs(_dot(x, y)) < 1e-10 and math.dist(cross, z) < 1e-10)
    return o, x, y, z


def _tool(node, op, kind, origin, axes, length, width, height):
    _require(min(length, width, height) > 0)
    x, y, z = axes
    center = _offset(origin, z, height/2)
    return dict(id=node["id"], op=op, kind=kind, center=_vec(center),
                x=_vec(x), y=_vec(y), z=_vec(z), length=length, width=width,
                height=height, amplitude=0., corner=0., rim=0., blend=0.,
                bevel=0., chamfer=0., edge="both", spans=[], combine=None)


def _resolve(history):
    nodes = history["nodes"]
    _require(isinstance(nodes, list) and nodes)
    by_id = {}
    for node in nodes:
        name = node["id"]
        _require(isinstance(name, str) and name and name not in by_id)
        by_id[name] = node

    # Follow the selected result backwards so rollback and unused tools never
    # leak later operations into an earlier stage.
    head = by_id[history.get("result", nodes[-1]["id"])]
    pending = []
    while head["cmd"] in ("union", "difference", "fillet"):
        _require(len(pending) < len(nodes))
        pending.append(head)
        head = by_id[head["s"] if head["cmd"] == "fillet" else head["a"]]
    _require(head["cmd"] == "extrude" and set(head) <= {"id", "cmd", "height", "sketch"})
    sketch = by_id[head["sketch"]]
    _require(sketch["cmd"] == "sketch" and set(sketch) <= {"id", "cmd", "loops", "frame"})
    ring, = sketch["loops"]
    pts = [_vector(p, 2) for p in ring]
    _require(len(pts) == 4 and len(set(pts)) == 4)
    xs, ys = (sorted(set(coord)) for coord in zip(*pts))
    _require(len(xs) == len(ys) == 2)
    _require(all(a[0] == b[0] or a[1] == b[1] for a, b in zip(pts, pts[1:]+pts[:1])))

    o, x, y, z = _frame(sketch)
    base = _offset(_offset(o, x, sum(xs)/2), y, sum(ys)/2)
    w, d, h = xs[1]-xs[0], ys[1]-ys[0], _number(head["height"])
    tools = [_tool(head, "base", "box", base, (x, y, z), w, d, h)]
    boss = None
    cuts = []
    for node in reversed(pending):
        if node["cmd"] == "fillet":
            _require(boss and not boss["rim"] and set(node) <= {"id", "cmd", "s", "radius", "edges"})
            point, = node["edges"]
            delta = _offset(_vector(point), crown, -1)
            size = _number(node["radius"])
            _require(abs(_dot(delta, z)) <= 1e-7 and abs(math.hypot(*delta)-radius) <= 1e-7)
            _require(0 < size < radius and 2*size < boss["height"])
            for distance, r in cuts:
                _require(distance > radius+r or distance+r < radius-size)
            boss.update(rim=size, edge="top")
            continue

        _require(set(node) <= {"cmd", "id", "a", "b"})
        cylinder = by_id[node["b"]]
        _require(cylinder["cmd"] == "cylinder" and
                 set(cylinder) <= {"cmd", "id", "frame", "height", "radius"})
        center, u, v, axis = _frame(cylinder)
        r, length = _number(cylinder["radius"]), _number(cylinder["height"])
        _require(r > 0 and length > 0 and math.dist(axis, z) < 1e-10)
        if node["cmd"] == "union":
            _require(len(tools) == 1)
            delta = _offset(center, base, -1)
            _require(abs(_dot(delta, z)-h) < 1e-9)
            _require(abs(_dot(delta, x))+r < w/2 and abs(_dot(delta, y))+r < d/2)
            # Extend only into occupied material. This removes the internal
            # zero sheet of a flush union and leaves the top circle unchanged.
            overlap = min(h, length)/4
            crown, radius = _offset(center, axis, length), r
            boss = _tool(cylinder, "join", "circle", _offset(center, axis, -overlap),
                         (u, v, axis), 2*r, 2*r, length+overlap)
            tools.append(boss)
        else:
            if boss:
                delta = _offset(center, crown, -1)
                cuts.append((math.hypot(_dot(delta, x), _dot(delta, y)), r))
            tools.append(_tool(cylinder, "cut", "circle", center, (u, v, axis), 2*r, 2*r, length))
    return tools


def analytic(history):
    """Return resolved native-style tools for the selected analytic result."""
    try:
        return _resolve(history)
    except (KeyError, TypeError, IndexError, ValueError, OverflowError):
        return None
