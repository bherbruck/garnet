"""Industrial fluid-handling examples in millimetres. No external dependencies.

Run this file with --exe PATH to mesh and audit all 125 histories sequentially.
Temporary mesh data is discarded after each check.
"""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def point(xyz):
    return {k: round(v, 7) for k, v in zip("xyz", xyz)}


def step(p, axis, length):
    return tuple(x+t*length for x, t in zip(p, axis))


def direction(a, b):
    distance = math.dist(a, b)
    return tuple((x-y)/distance for x, y in zip(b, a))


def polar(degrees, rise=0):
    a, b = math.radians(degrees), math.radians(rise)
    return math.cos(a)*math.cos(b), math.sin(a)*math.cos(b), math.sin(b)


class Casting:
    """Turn stock first, then run all the drills through the accumulated metal."""
    def __init__(self):
        self.stock, self.cuts = [], []

    def tool(self, name, kind, at, size, cut=False, **params):
        target = self.cuts if cut else self.stock
        op = "cut" if cut else ("join" if self.stock else "base")
        target.append(dict(id=name, op=op, kind=kind, at=point(at), length=size, **params))

    def cylinder(self, name, root, axis, start, end, diameter, **params):
        reference = X if abs(axis[0]) < 0.88 else Z
        self.tool(name, "circle", step(root, axis, (start+end)/2), diameter,
                  axis=point(axis), ref=point(reference), height=end-start, **params)

    def pipe(self, name, root, axis, reach, diameter, bore, lip, band=5, start=4):
        """A turned branch, an end ferrule and a through drill in one frame."""
        self.cylinder(name, root, axis, start, reach-1, diameter, blend=1.45)
        self.cylinder(name+"_ferrule", root, axis, reach-band, reach, lip, rim=1.2, bevel=0.75)
        self.cylinder(name+"_bore", root, axis, -1, reach+4, bore, cut=True, blend=0.85)

    def design(self, family, name, description, color, camera, pitch, genus):
        return dict(name=name, family=family, description=description, color=color, camera=camera,
                    history=dict(pitch=round(pitch, 3), features=self.stock+self.cuts), genus=genus)


def distributor(n, variant):
    p = Casting()
    title = ["Equator", "Upswept", "Canted", "Twin feed", "Cascade"][variant]
    details = ["Level outlets ring the chamber below a stepped inlet.",
               "The upper row rises 34 degrees toward the supply neck.",
               "A low row angles down to clear overhead hardware.",
               "Opposing axial connections let the supply continue to the next unit.",
               "Alternating long and short necks lift hoses into two distinct tiers."][variant]
    center = (0, 0, [18, 18, 27, 33, 22][variant])
    p.tool("globe", "sphere", center, 36)
    p.pipe("feed", center, Z, 33, 20, 12, 25, band=7)
    p.cylinder("feed_bead", center, Z, 20, 24, 23.5, rim=1.55, blend=0.65)
    p.tool("plenum", "sphere", center, 21, cut=True)
    if variant == 3:
        p.pipe("return", center, (0, 0, -1), 33, 20, 12, 25, band=7)
    for i in range(n):
        rise = [0, 34, -27, 0, -15 if i%2 else 25][variant]
        axis = polar(360*i/n-84, rise)
        reach = [34, 37, 39, 35, 42 if i%2 else 32][variant]
        name = f"outlet_{i+1}"
        p.pipe(name, center, axis, reach, 13, 6.4, 17, band=6)
        if variant in (1, 2):
            p.cylinder(name+"_bead", center, axis, reach-12, reach-8, 15.8,
                       rim=1.55, blend=0.6)
    # One connected chamber with k open mouths gives k-1 handles.
    return p.design("Radial distributors", f"{title} distributor · {n} outlets", details,
                    ["#ca5947", "#258e9d", "#c9903f", "#5274b6", "#b75c84"][variant],
                    [-57, 33 if variant != 2 else 24], 1.10+0.082*n+0.09*(variant==3),
                    n+int(variant==3))


def header(n, variant):
    p = Casting()
    title = ["Upright", "Forward", "Alternating", "Opposed", "V-bank"][variant]
    center = (0, 0, 13)
    spacing = [19, 19, 17, 19, 18.75][variant]
    span = (n-1)*spacing
    reach = span/2+18
    p.cylinder("rail", center, X, 4-reach, reach-4, 24, rim=1.4)
    for sign, side in ((-1, "left"), (1, "right")):
        p.cylinder(side+"_socket", center, (sign, 0, 0), reach-9, reach, 26,
                   rim=1.75, bevel=0.95)
        p.cylinder(side+"_register", center, (sign, 0, 0), reach-4, reach+3, 17,
                   cut=True, rim=0.65, edge="bottom", bevel=0.7)
    p.cylinder("run", center, X, -reach-3, reach+3, 12.5, cut=True, blend=0.6)
    total = 0
    for i in range(n):
        root = (i*spacing-span/2, 0, center[2])
        angles = [(90,), (46,), (0 if i%2 else 180,), (0, 180), (43, 137)][variant]
        for a in angles:
            total += 1
            axis = (0, -math.cos(math.radians(a)), math.sin(math.radians(a)))
            p.pipe(f"takeoff_{total}", root, axis, 24 if variant < 3 else 25, 14, 5.9, 16)
    return p.design("Tubular headers", f"{title} header · {n} stations",
                    f"{total} takeoffs on {spacing} mm centers tap a common 12.5 mm bore. "
                    "Both ends have stepped seats for pipe connections.",
                    ["#3e8dba", "#c66c36", "#2b9882", "#bd526f", "#8072be"][variant],
                    [-55, [32, 19, 44, 53, 27][variant]], 1.12+0.095*n+0.17*(variant>=3), total+1)


def valve(n, variant):
    p = Casting()
    title, angles = [
        ("Right-angle", (-90, 0)),
        ("120°", (-120, 0)),
        ("Inline", (0, 180)),
        ("Wye", (-90, 30, 150)),
        ("Cross", (0, 90, 180, 270)),
    ][variant]
    center = (0, 0, 18)
    p.tool("chest", "sphere", center, 36)
    lift = [24, 29, 26, 33, 38][n-2]
    p.cylinder("throat", center, Z, 9, lift+4, 25, blend=2.2)
    p.cylinder("neck_band", center, Z, lift-9, lift-5, 29, rim=1.35, bevel=0.7)
    if n == 4:
        p.tool("bonnet_flange", "box", step(center, Z, lift+4), 39, width=39, height=8,
               ref=point(polar(45)), rim=1.4, blend=1.55)
    else:
        p.cylinder("bonnet_flange", center, Z, lift, lift+8, 50, rim=1.45, blend=1.65)
    p.cylinder("pilot", center, Z, lift+6, lift+11, 28, rim=0.9, bevel=0.85)
    p.tool("chamber", "sphere", center, 23, cut=True)
    p.cylinder("access", center, Z, 0, lift+16, 16, cut=True, blend=1.05)
    p.cylinder("seat", center, Z, lift+5, lift+14, 21, cut=True, rim=0.65, edge="bottom", bevel=1)
    for i, angle in enumerate(angles):
        axis = polar(angle)
        stem = f"union_{i+1}"
        p.pipe(stem, center, axis, 38, 17.5, 10, 23, band=8)
        p.cylinder(stem+"_register", center, axis, 33, 41, 14, cut=True,
                   bevel=0.85, rim=0.45, edge="bottom")
    for i in range(n):
        at = step(center, polar(360*i/n-90), 19)
        p.cylinder(f"bonnet_hole_{i+1}", at, Z, lift-4, lift+13, 6, cut=True, bevel=0.8)
        if n in (2, 3, 5):
            at = step(center, polar(360*(i+0.5)/n-90), 31)
            p.cylinder(f"bonnet_scallop_{i+1}", at, Z, lift-3, lift+12,
                       {2:28, 3:25, 5:19}[n], cut=True, blend=0.95)
    return p.design("Bonnet valve bodies", f"{title} valve body · {n} bonnet bolts",
                    f"A stepped bonnet seat opens into a 23 mm chamber with {len(angles)} "
                    f"union ports. The {n} cover holes lie on a 38 mm bolt circle.",
                    ["#458e94", "#ab6740", "#cc973c", "#657cc2", "#b74755"][variant],
                    [-56, 32], 1.41+0.122*(len(angles)-2)+0.014*(lift-26), n+len(angles))


def crossover(n, variant):
    p = Casting()
    title, route = [
        ("Quarter turn", [(-35, 0, 22), (0, 0, 22), (0, 0, 57)]),
        ("Return", [(-27, 0, 0), (-27, 0, 35), (27, 0, 35), (27, 0, 0)]),
        ("Offset", [(-24, 0, 0), (-24, 0, 32), (24, 0, 32), (24, 0, 64)]),
        ("Bridge", [(-38, 0, 0), (-38, 0, 30), (-18, 0, 50),
                    (18, 0, 50), (38, 0, 30), (38, 0, 0)]),
        ("Dogleg", [(-42, -15, 22), (-10, -15, 22), (-10, 15, 44),
                    (23, 15, 44), (23, 15, 79)]),
    ][variant]
    # Taller installations need longer risers. The two mounting pads
    # on a return must stay separate even at the smallest spacing.
    stretch = [0.92, 1.00, 1.09, 1.18, 1.28][n-2]
    route = [(x*stretch, y, z*stretch) for x, y, z in route]
    # Matching outer and inner balls keep a wall through each bend.
    for i, (a, b) in enumerate(zip(route, route[1:])):
        end = math.dist(a, b)
        axis = direction(a, b)
        # Set each leg back into the flange to keep the sealing face planar.
        first, last = i == 0, i == len(route)-2
        p.cylinder(f"leg_{i+1}", a, axis, 3 if first else 0, end-3 if last else end,
                   20, **({"blend": 1.5} if i else {}))
        p.cylinder(f"line_{i+1}", a, axis, -3 if first else 0,
                   end+3 if last else end, 11, cut=True, blend=0.8)
        if i:
            p.tool(f"elbow_{i}", "sphere", a, 20, blend=0.6)
            p.tool(f"throat_{i}", "sphere", a, 11, cut=True, blend=0.45)
    for side, end, adjacent in (("in", route[0], route[1]), ("out", route[-1], route[-2])):
        axis = direction(end, adjacent)
        # Restrict flange milling to this blank. On a short return the
        # relief cutter can otherwise reach the opposite mounting hole.
        blank = Casting()
        if n == 4:
            u = (0, 1, 1) if axis[0] else (1, 1, 0)
            blank.tool(side+"_flange", "box", step(end, axis, 4.25), 37,
                       axis=point(axis), ref=point(u), width=37, height=8.5, rim=1.4)
        else:
            blank.cylinder(side+"_flange", end, axis, 0, 8.5, 46, rim=1.3)
        blank.cylinder(side+"_root", end, axis, 6, 13, 24, rim=1.1, bevel=0.95)
        for j in range(n):
            angle = 360*j/n
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            offset = (0, c, s) if axis[0] else (c, s, 0)
            blank.cylinder(f"{side}_bolt_{j+1}", step(end, offset, 16.8), axis,
                           -4, 12, 6, cut=True, bevel=0.75)
            if n <= 3:
                a = math.radians(angle+180/n)
                u = (0, math.cos(a), math.sin(a)) if axis[0] else polar(angle+180/n)
                blank.cylinder(f"{side}_relief_{j+1}", step(end, u, 27), axis,
                               -3, 12, 25 if n==2 else 22, cut=True, blend=0.95)
        p.stock.append(dict(id=side+"_blank", op="begin"))
        p.stock.extend(blank.stock+blank.cuts)
        p.stock.append(dict(id=side+"_weld", op="combine", mode="join", blend=1.35))
    return p.design("Flanged pipe runs", f"{title} pipe · {n}-bolt ends",
                    f"An 11 mm passage runs through {len(route)-1} straight legs. "
                    f"Each end has a reinforced neck and a {n}-hole mounting flange.",
                    ["#6282a2", "#318f83", "#bd6651", "#4978ba", "#a976b0"][variant],
                    [-57, 31], [1.35, 1.58, 1.56, 1.74, 1.68][variant]+0.18*(stretch-1), 2*n+1)


def block(n, variant):
    p = Casting()
    title = ["Paired", "Staggered", "Alternating", "Side service", "Splayed"][variant]
    stations = [(i-(n-1)/2)*17 for i in range(n)]
    end = stations[-1]+16
    p.tool("billet", "box", (0, 0, 10), 2*end, width=52, height=20, rim=1.75)
    p.tool("isolation_groove", "box", (0, 0, 21), 2*end-12, width=5.6, height=10,
           cut=True, rim=1.65, edge="bottom", bevel=0.7)
    total = 0
    for sign, side in ((-1, "front"), (1, "rear")):
        root = (0, sign*9.5, 10)
        p.cylinder(side+"_run", root, X, -end-12, end+12, 9.4, cut=True, blend=0.95)
        for s, label in ((-1, "in"), (1, "out")):
            p.cylinder(f"{side}_{label}", root, (s, 0, 0), end-2, end+6, 15.5,
                       rim=1.35, bevel=1.0)
            p.cylinder(f"{side}_mount_{label}", (s*(end-6), sign*20, 10),
                       Z, -16, 16, 6.5, cut=True, bevel=0.95)
        row = stations
        if variant == 1 and sign > 0:
            row = [x+8.5 for x in stations[:-1]]
        if variant == 2:
            row = stations[(sign+1)//2::2]
        tilt = 90 if variant==3 and sign<0 else (45 if variant==4 else 0)
        axis = (0, sign*math.sin(math.radians(tilt)), math.cos(math.radians(tilt)))
        for i, x in enumerate(row):
            total += 1
            origin = (x, root[1], root[2])
            p.pipe(f"{side}_tap_{i+1}", origin, axis, 19 if not tilt else 25, 13.5, 5.5, 14.5)
    return p.design("Twin-circuit blocks", f"{title} block · {n} stations",
                    f"Two independent galleries supply {total} ports. A milled groove "
                    "separates the rows and four drilled corners secure the block.",
                    ["#a95a76", "#477eb0", "#478b7b", "#c57b42", "#7777af"][variant],
                    [-60, 35], 1.33+0.119*n+0.055*(variant>=3), total+6)


def designs():
    for family, first in ((distributor, 3), (header, 2), (valve, 2), (crossover, 2), (block, 2)):
        for variant in range(5):
            for n in range(first, first+5):
                yield family(n, variant)


def check_passages(exe, source, history):
    """Check sampled centerlines after every weld and machining operation."""
    locations = []
    for f in history["features"]:
        if f["op"] != "cut" or f["kind"] != "circle":
            continue
        if "scallop" in f["id"] or "relief" in f["id"]:
            continue
        center = tuple(f["at"][k] for k in "xyz")
        axis = tuple(f["axis"][k] for k in "xyz")
        for i in range(-8, 9):
            locations.append(point(step(center, axis, i*f["height"]/18)))
    source.write_text(json.dumps(dict(history, probes=locations)), encoding="utf8")
    values = source.with_name("probes.json")
    subprocess.run([exe, "--probe", source, values], check=True)
    distances = json.loads(values.read_bytes())
    if len(distances) != len(locations) or not all(d > 0 for d in distances):
        raise ValueError("Obstructed bore")
    return len(locations)


def test_all(exe):
    names, shapes = set(), set()
    samples = 0
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
        source = Path(tmp)/"input.json"
        mesh = Path(tmp)/"mesh.obj"
        for item in designs():
            history = item["history"]
            shape = json.dumps(history["features"], sort_keys=True)
            name = item["name"]
            if name in names or shape in shapes:
                raise ValueError("Duplicate name or history: "+name)
            names.add(name)
            shapes.add(shape)
            source.write_text(json.dumps(history), encoding="utf8")
            start = time.perf_counter()
            result = subprocess.run([exe, "--mesh", source, mesh], capture_output=True, text=True)
            elapsed = (time.perf_counter()-start)*1000
            mesh.unlink(missing_ok=True)
            match = re.search(r"(\d+) triangles.*shells: (\d+), euler: (-?\d+)", result.stdout)
            if (result.returncode or not match or int(match[2])!=1 or
                    int(match[3])!=2-2*item["genus"]):
                raise ValueError(f"{name}: {result.stdout} {result.stderr}")
            samples += check_passages(exe, source, history)
            print(f"{name}: {match[1]} triangles, {elapsed:.1f} ms")
    if len(names)!=125:
        raise ValueError("Expected 125 designs")
    print(f"{len(names)} designs, {samples} centerline samples clear")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    test_all(cli.parse_args().exe.resolve())
