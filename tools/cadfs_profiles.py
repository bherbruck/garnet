"""Extract one simple contour from each eligible first CADFS sketch.

Reuses the verified archive prefix from tools/histories.py. The input is
static data. No FeatureScript, queries, constraints or imports are run.
Data by Pyatov et al., CVPR 2026 (CC BY 4.0). See docs/cadfs-profiles.md.
"""
import argparse
import cmath
import hashlib
import json
import math
from pathlib import Path
import re
import struct
from urllib.request import Request, urlopen
import zlib
from cadfs import URL, REV


SIZE = 4194304
SHA = "28dfd3afd200dd63b7ad6c8eb36b1eec3fa840cf7bf13143808eb538b05e99eb"
SOURCE = URL.replace("step.zip", "featurescript_fp.zip")
TOL = 1e-9  # mm, used only to merge a pair of nearly coincident endpoints


def files(cache):
    if cache:
        with cache.open("rb") as f:
            blob = f.read(SIZE + 1)
    else:
        request = Request(SOURCE, headers={"Range": f"bytes=0-{SIZE-1}", "Accept-Encoding": "identity"})
        with urlopen(request, timeout=60) as r:
            if r.status != 206 or not r.headers.get("Content-Range", "").startswith(f"bytes 0-{SIZE-1}/"):
                raise ValueError("Expected a bounded HTTP range")
            blob = r.read(SIZE + 1)
    if hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError("Unexpected archive prefix. Supply only the first 4 MiB.")
    pos = 0
    while pos + 30 <= len(blob):
        sig, _, flags, method, _, _, crc, size, length, n, extra = struct.unpack_from("<4s5H3I2H", blob, pos)
        if sig != b"PK\x03\x04" or flags:
            raise ValueError("Unsupported ZIP header")
        name = blob[pos+30:pos+30+n].decode()
        start = pos + 30 + n + extra
        pos = start + size
        if pos > len(blob):
            break
        if name.endswith(".txt"):
            if method != 8 or not re.fullmatch(r"featurescript_fp/\d{4}/\d{8}\.txt", name):
                raise ValueError("Unexpected ZIP member")
            source = zlib.decompress(blob[start:pos], -15)
            if zlib.crc32(source) != crc or len(source) != length:
                raise ValueError(name)
            yield Path(name).stem, source


NUM = r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
POINT = rf"v\(({NUM}),\s*({NUM})\)\s*\*\s*mm"
CALL = re.compile(r'sk(\w+)\(sketch, "[^"]+", \{(.*)\}\);')


def sketch(source):
    _, start, tail = source.decode().partition('var sketch = newSketch(context,')
    head, end, _ = tail.partition("skSolve(sketch);")
    if not (start and end) or not head.splitlines()[0].endswith("});"):
        raise ValueError("missing_first_sketch")
    edges = []
    for s in head.splitlines()[1:]:
        if not s.strip():
            continue
        call = CALL.fullmatch(s.strip())
        if not call:
            raise ValueError("unsupported_statement")
        kind, data = call.groups()
        if kind == 'Point' or data.endswith(', "construction": true'):
            continue
        data = data.removesuffix(', "construction": false')
        if kind == "Circle":
            radius = re.fullmatch(rf'"center": {POINT}, "radius": ({NUM}) \* mm', data)
            if not radius:
                raise ValueError("unsupported_circle")
            x, y, r = map(float, radius.groups())
            if r <= TOL:
                raise ValueError("tiny_radius")
            center = complex(x, y)
            k = math.sqrt(.5) * r
            corners = [complex(-k, -k), complex(k, -k), complex(k, k), complex(-k, k)]
            for i in range(4):
                edges.append([center + corners[i], center - 1j*(1j**i)*r, center + corners[(i+1)%4]])
            continue
        fields = {"LineSegment": ["start", "end"], "Arc": ["start", "mid", "end"]}.get(kind)
        if fields is None:
            raise ValueError("unsupported_curve")
        match = re.fullmatch(', '.join(f'"{field}": {POINT}' for field in fields), data)
        if not match:
            raise ValueError("unsupported_parameters")
        coords = list(map(float, match.groups()))
        edges.append([complex(x, y) for x, y in zip(coords[::2], coords[1::2])])
    if not 2 <= len(edges) <= 64:
        raise ValueError("edge_count")
    return edges


def make_loop(edges):
    # A chain with exactly one mate per endpoint. Every edge must be used.
    vertices, hits = [], []
    worst = 0.0
    for i, e in enumerate(edges):
        for j in (0, -1):
            close = [k for k, p in enumerate(vertices) if abs(p-e[j]) <= TOL]
            if len(close) > 1:
                raise ValueError("ambiguous_vertex")
            if not close:
                vertices.append(e[j])
                hits.append([])
            k = close[0] if close else len(vertices)-1
            hits[k].append(i)
            worst = max(worst, abs(vertices[k]-e[j]))
            e[j] = vertices[k]
        if e[0] == e[-1]:
            raise ValueError("zero_edge")
    if any(len(pair) != 2 for pair in hits):
        raise ValueError("open_or_branched")
    pending = edges.copy()
    loop = [pending.pop(0)]
    while pending:
        p = loop[-1][-1]
        for i, e in enumerate(pending):
            if p in (e[0], e[-1]):
                loop.append(e if e[0] == p else e[::-1])
                pending.pop(i)
                break
        else:
            raise ValueError("multiple_loops")
    if loop[-1][-1] != loop[0][0]:
        raise ValueError("open_loop")
    return loop, worst


def arc(a, m, b):
    # Compute the circumcenter in a frame translated to the first point.
    u, v = m-a, b-a
    d = 2*(u.conjugate()*v).imag
    if abs(d) <= 1e-12 * max(abs(u), abs(v))**2:
        raise ValueError("degenerate_arc")
    c = a - 1j * (v*abs(u)**2 - u*abs(v)**2)/d
    r = abs(a-c)
    sign = math.copysign(1, d)
    angle = sign * ((sign*cmath.phase((b-c)/(a-c))) % math.tau)
    mid = (sign*cmath.phase((m-c)/(a-c))) % math.tau
    if not 0 < mid < abs(angle) or max(abs(abs(z-c)-r) for z in (m,b)) > TOL:
        raise ValueError("unresolved_arc")
    return c, r, angle


def pole(z, w=1.0):
    return {"x": z.real, "y": z.imag, "w": w}


def outline(loop):
    # Signed integral for the source profile. Translate first to avoid cancellation.
    origin = loop[0][0]
    area2 = 0.0
    for e in loop:
        area2 += ((e[0]-origin).conjugate()*(e[-1]-origin)).imag
        if len(e) == 3:
            _, r, angle = arc(*e)
            area2 += r*r*(angle-math.sin(angle))
    if abs(area2) <= TOL:
        raise ValueError("zero_area")
    if area2 < 0:
        loop = [e[::-1] for e in loop[::-1]]
    spans = []
    for e in loop:
        a, b = e[0], e[-1]
        if len(e) == 2:
            spans.append({"points": [pole(a), pole(b)]})
            continue
        c, r, angle = arc(*e)
        count = max(1, math.ceil(abs(angle)/(2*math.pi/3)))
        step = angle/count
        w = math.cos(step/2)
        first = a
        for j in range(count):
            middle = c + (a-c)*cmath.exp(1j*(j+.5)*step)/w
            last = b if j+1 == count else c + (a-c)*cmath.exp(1j*(j+1)*step)
            spans.append({"points": [pole(first), pole(middle, w), pole(last)]})
            first = last
    if len(spans) > 64:
        raise ValueError("too_many_spans")
    # Start near the conventional circle seam. The contour stays in sketch coordinates.
    center = sum(e[0] for e in loop) / len(loop)
    def score(i):
        a = spans[i]["points"][0]
        return abs(cmath.phase((complex(a["x"], a["y"])-center) * complex(-1,1)))
    seam = min(range(len(spans)), key=score)
    return dict(kind="custom", spans=spans[seam:]+spans[:seam]), abs(area2)/2


def collect(cache):
    profiles, metadata, exclusions = {}, {}, {}
    for name, raw in files(cache):
        try:
            loop, gap = make_loop(sketch(raw))
            profile, area = outline(loop)
        except ValueError as exc:
            error = str(exc)
            exclusions[error] = exclusions.get(error, 0) + 1
            continue
        profiles[name] = profile
        metadata[name] = dict(source_sha256=hashlib.sha256(raw).hexdigest(),
                              edges=len(loop), arcs=sum(len(e)==3 for e in loop),
                              spans=len(profile["spans"]), max_merge_mm=gap, signed_area_magnitude_mm2=area)
    return profiles, dict(dataset="VladPyatov/CADFS", revision=REV, archive_prefix_sha256=SHA,
                          credit="CADFS, Pyatov et al., CVPR 2026. CC BY 4.0. See docs/cadfs-profiles.md.",
                          profiles=metadata, excluded=exclusions)


def loft(profiles, a, b):
    return dict(pitch=1.0, features=[dict(id=f"cadfs-{a}-{b}", op="base", kind="loft",
        lower=profiles[a], upper=profiles[b], neck=9, height=58, collar=9)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prefix", type=Path, help="existing pinned 4 MiB prefix, no network")
    parser.add_argument("--pair", nargs=2, metavar=("LOWER", "UPPER"), default=["00850212","00854970"])
    args = parser.parse_args()
    profiles, report = collect(args.prefix)
    for key in args.pair:
        if key not in profiles:
            parser.error(f"{key} is absent or outside the supported subset")
    args.output.mkdir(exist_ok=True, parents=True)
    for name, content in [("index",report), ("profiles",profiles), ("cadfs-loft",loft(profiles,*args.pair))]:
        with (args.output / (name+".json")).open("x", encoding="utf-8") as target:
            json.dump(content, target, indent=2, allow_nan=False)
            target.write("\n")
    print(len(profiles), "candidate loops from", len(profiles)+sum(report["excluded"].values()), "histories")


if __name__ == "__main__":
    main()


