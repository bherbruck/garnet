"""Make Quacklight, an articulated lamp study, from native Garnet histories.

Run with --exe bin/garnet-linux-x86_64 --out /tmp/lamp --seed 42.
Try --pose 8 -14 10 for another joint configuration. Dimensions are in mm,
angles in degrees. Each model is exported in its assembled world frame.
The head trim, lenses, glints and diffuser represent bonded inserts.
This study omits wiring, fastener preload and friction.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import subprocess

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
DARK, AQUA, GOLD, BILL = "#193445", "#129797", "#ffc43a", "#ff672b"
PALE, CREAM = "#f2f8fa", "#fff1b5"


def shift(p, axis, amount):
    return tuple(x + amount * a for x, a in zip(p, axis))


def heading(degrees):
    a = math.radians(degrees)
    return math.cos(a), 0, math.sin(a)


def vec(v):
    return dict(zip("xyz", v))


def feature(name, op, kind, at, length, height=0, axis=Z, ref=X, **params):
    return dict(id=name, op=op, kind=kind, at=vec(at), length=length,
                height=height, axis=vec(axis), ref=vec(ref), **params)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def design(seed, pose=(0, 0, 0)):
    """The three offsets are relative joint rotations starting at the foot."""
    rng = random.Random(seed)
    lower, upper = rng.randint(69, 78), rng.randint(78, 88)
    a = rng.randint(116, 124) + pose[0]
    b = rng.randint(18, 25) + sum(pose[:2])
    tilt = rng.randint(14, 23) + sum(pose)
    r = rng.randint(25, 28)
    depth, line = 8.6, 4.8  # link thickness and distance to assembly plane
    bore, pin = 4.8, 4.1
    head, span = 7.8, line + depth / 2 + 0.55
    foot = (-14, 0, 34)
    knee = shift(foot, heading(a), lower)
    wrist = shift(knee, heading(b), upper)
    fwd, up = heading(tilt), heading(tilt + 90)
    origin = shift(shift(wrist, fwd, r + 20), up, -10)
    bodies = []

    def body(name, color, pull, pitch, features, holes=0):
        bodies.append((name, color, pull, dict(pitch=pitch, features=features), holes))

    def ring(p, y, tag):
        return feature(tag, "join", "circle", shift(p, Y, y), 23, depth, Y, rim=1.4)

    def drill(p, y, tag):
        return feature(tag, "cut", "circle", shift(p, Y, y), 2*bore, depth+7, Y)

    def soften(tag):
        return dict(id=tag+"-lip", op="finish", kind="seam", anchor=tag, blend=0.85)

    # A weighted dish and lug share one shell. The switch plunger sits in a
    # blind socket, with an annular shoulder on the top of the dish.
    switch = (21, -16, 14)
    base = [
        feature("weight", "base", "circle", (0, 0, 7), 98, 14, rim=4.8),
        feature("pedestal", "join", "box", (-14, line, 22), 24, depth, Y, Z, width=23, rim=1.4),
        dict(id="pedestal-root", op="finish", kind="seam", anchor="pedestal", blend=2.6),
        ring(foot, line, "foot-eye"),
        drill(foot, line, "foot-bore"), soften("foot-bore"),
        feature("button-well", "cut", "circle", switch, 14, 15, blend=0.9),
    ]
    body("keel", AQUA, (0, 0, -32), 2.12, base, 1)
    body("switch", BILL, (0, 0, 18), 1.1, [
        feature("plunger", "base", "circle", (21, -16, 11.5), 11.5, 6),
        feature("button", "join", "circle", (21, -16, 17), 19, 6, rim=2.6),
    ])

    # Two slotted links. The slot is a through cut with rounded ends.
    def link(name, color, start, end, angle, length, y, pull):
        center = shift(shift(start, heading(angle), length/2), Y, y)
        features = [
            feature("strap", "base", "box", center, length, depth, Y, heading(angle), width=17, rim=1.5),
            ring(start, y, "proximal"), ring(end, y, "distal"),
            drill(start, y, "proximal-bore"), soften("proximal-bore"),
            drill(end, y, "distal-bore"), soften("distal-bore"),
            feature("window", "cut", "box", center, length-36, 18, Y, heading(angle), width=7),
        ]
        for sign, tag in ((-1, "start"), (1, "end")):
            p = shift(center, heading(angle), sign * (length/2-18))
            features.append(feature("slot-"+tag, "cut", "circle", p, 7, 18, Y))
        body(name, color, pull, 1.49, features, 3)

    link("shin", DARK, foot, knee, a, lower, -line, (0, -28, 0))
    link("wing", AQUA, knee, wrist, b, upper, line, (0, 28, 0))

    # Spun rivets capture the two cheeks with free running clearance. A
    # slotted head indicates the pivot axis from the front of the assembly.
    pivots = []
    for index, (name, hub, cheeks) in enumerate((
            ("ankle", foot, ("keel", "shin")),
            ("elbow", knee, ("shin", "wing")),
            ("neck", wrist, ("wing", "hood")))):
        cap = shift(hub, Y, -span-1.85)
        rivet = [
            feature("shank", "base", "circle", hub, 2*pin, 2*span+4, Y),
            feature("coin", "join", "circle", cap, 2*head, 3.7, Y, rim=1.3),
            feature("upset", "join", "circle", shift(hub, Y, span+1.7), 13, 3.4, Y, rim=1.45),
            feature("drive", "cut", "box", shift(cap, Y, -2.1), 10, 3.3, Y,
                    heading(30 + index*45), width=2.35),
        ]
        body(name, GOLD if index < 2 else DARK, (0, -62, 0), 0.95, rivet)
        pivots.append(dict(name=name, at=hub, axis=Y, cheeks=cheeks))

    def local(x=0, y=0, z=0):
        return shift(shift(shift(origin, fwd, x), Y, y), up, z)

    # The shade is an open hemisphere on a single offset ear. Cut the
    # reflector after the ear joins so no bracket reaches inside the lamp.
    hood = [
        feature("dome", "base", "sphere", origin, 2*r),
        feature("trim", "cut", "circle", local(z=-r), 2*r+12, 2*r, up, fwd),
        feature("ear", "join", "box", shift(shift(wrist, fwd, 15), Y, -line),
                30, depth, Y, fwd, width=15, rim=1.6, blend=1.5),
        ring(wrist, -line, "hinge"), drill(wrist, -line, "hinge-bore"), soften("hinge-bore"),
        feature("reflector", "cut", "sphere", origin, 2*(r-5)),
        feature("bulb-socket", "cut", "circle", local(z=r-6), 12, 7, up, fwd),
    ]
    # Leave a 0.10 mm adhesive layer at each bonded joint. The adhesive
    # itself is not meshed. Each glint moves with its lens, then seats on
    # its own bond line in the smaller recess.
    bond = 0.10
    for side, name in ((-1, "port"), (1, "starboard")):
        gaze = tuple(0.48*x + side*0.8*y + 0.36*z for x, y, z in zip(fwd, Y, up))
        seat = shift(origin, gaze, r)
        hood.append(feature(name+"-seat", "cut", "circle", seat, 13.55, 5.4, gaze, up))
        # Each eye is a convex dark lens, with a recessed, pale glint.
        dot = shift(shift(seat, gaze, 1.85 + bond), up, 1.8)
        body(name+"-eye", DARK, shift((0, 0, 0), gaze, 20), 0.77, [
            feature("lens", "base", "circle", shift(seat, gaze, 0.4 + bond), 12.55, 6.2, gaze, up, rim=2.8),
            feature("catchlight-seat", "cut", "circle", dot, 4.2, 5, gaze, up),
        ])
        body(name+"-glint", PALE, shift((0, 0, 0), gaze, 30), 0.45, [
            feature("glint", "base", "circle", shift(dot, gaze, bond - 0.1), 3.68, 4.8, gaze, up, rim=1.35),
        ])
    body("hood", GOLD, (25, 0, 22), 1.05, hood, 1)
    # The visor and lip form a single part bonded to the reflector flange.
    lip_z = -2.6 - bond
    body("bill", BILL, (32, 0, 0), 1.56, [
        feature("lip", "base", "circle", local(z=lip_z), 2*(r+2), 5.2, up, fwd, rim=1.6),
        feature("visor", "join", "circle", local(x=r-4, z=lip_z), 37, 5.2, up, fwd, rim=2.2),
        feature("aperture", "cut", "circle", local(z=lip_z), 2*(r-6), 13, up, fwd, blend=0.85),
    ], 1)
    body("bulb", CREAM, (40, 0, -22), 1.36, [
        feature("diffuser", "base", "sphere", local(z=-4 - bond), 29),
        feature("stem", "join", "circle", local(z=(r+3)/2 - bond), 11.2, r-8, up, fwd, rim=1.6, blend=1.5),
    ])
    return bodies, dict(seed=seed, offsets=pose, angles=[a, b, tilt], lengths=[lower, upper],
                        shadeRadius=r, adhesiveThickness=bond, pivots=pivots)



def local_mesh(path, center):
    """Read indexed triangle meshes in a frame translated to the joint."""
    vertices = []
    with path.open() as lines:
        for line in lines:
            if line.startswith("v "):
                _, x, y, z = line.split()
                vertices.append((float(x)-center[0], float(y)-center[1], float(z)-center[2]))
            elif line.startswith("f "):
                yield tuple(vertices[int(i)-1] for i in line.split()[1:])


def inside_radius(t):
    """Minimum XZ distance to a closed triangle, including edge interiors."""
    best = math.inf
    determinants = []
    for (x, _, z), (u, _, w) in zip(t, (t[1], t[2], t[0])):
        determinants.append(x*w-u*z)
        dx, dz = u-x, w-z
        denom = dx*dx + dz*dz
        q = min(1, max(0, -(x*dx + z*dz)/denom)) if denom else 0
        best = min(best, math.hypot(x+q*dx, z+q*dz))
    if min(determinants) > 0 or max(determinants) < 0:
        return 0.0
    return best


def shank_radius(tris, lo, hi):
    """Maximum radial extent in the axial slab enclosing a cheek.

    A convex distance function on each clipped triangle takes its maximum
    at one of the original vertices or at a cut through a triangle edge.
    """
    best = 0.0
    for t in tris:
        for (x, y, z), (u, v, w) in zip(t, (t[1], t[2], t[0])):
            if lo <= y <= hi:
                best = max(best, math.hypot(x, z))
            if y != v:
                for cap in (lo, hi):
                    q = (cap-y)/(v-y)
                    if 0 < q < 1:
                        best = max(best, math.hypot(x+q*(u-x), z+q*(w-z)))
    return best


def check_pivots(out, bodies, pivots):
    """Check analytic mate coordinates and conservative mesh clearances.

    At each pivot the actual rivet is inside the hole throughout each
    cheek's axial interval. These bounds persist under rotation about +Y.
    They do not test remote parts against one another through full travel.
    """
    models = {name: model["features"] for name, _, _, model, _ in bodies}
    for joint in pivots:
        name = joint["name"]
        hub = joint["at"]
        pin = list(local_mesh(out / (name+".obj"), hub))
        radius = max(math.hypot(x, z) for t in pin for x, _, z in t)
        shaft, front, back = models[name][:3]
        require(shaft["axis"] == vec(Y) and shaft["at"] == vec(hub), name+" misplaced pin")
        spans = []
        fits = []
        for part in joint["cheeks"]:
            holes = [f for f in models[part] if f["op"] == "cut" and f["id"].endswith("-bore")
                     and f["axis"] == vec(Y) and f["at"]["x"] == hub[0] and f["at"]["z"] == hub[2]]
            require(len(holes) == 1, name+" missing coaxial bore on "+part)
            gap = (holes[0]["length"]-shaft["length"])/2
            require(gap > 0 and min(front["length"], back["length"]) > holes[0]["length"],
                    name+" lost pin retention")
            lo, hi, bore = math.inf, -math.inf, math.inf
            for t in local_mesh(out / (part+".obj"), hub):
                # Reject triangles outside the pin's projected bounding box.
                a, b, c = t
                if (min(a[0], b[0], c[0]) > radius or max(a[0], b[0], c[0]) < -radius or
                        min(a[2], b[2], c[2]) > radius or max(a[2], b[2], c[2]) < -radius):
                    continue
                lo = min(lo, a[1], b[1], c[1])
                hi = max(hi, a[1], b[1], c[1])
                bore = min(bore, inside_radius(t))
            extent = shank_radius(pin, lo, hi)
            require(hi > lo and 0 < extent < bore < radius, name+" interferes with "+part)
            spans.append((lo, hi))
            fits.append(dict(part=part, radialGap=gap, meshRadialLowerBound=bore-extent,
                             meshAxialInterval=[lo, hi]))
        spans.sort()
        joint["fits"] = fits
        joint["localCheekGap"] = spans[1][0]-spans[0][1]
        require(joint["localCheekGap"] > 0, name+" cheek contact")


def build(exe, out, seed, pose):
    out.mkdir(exist_ok=True, parents=True)
    bodies, info = design(seed, pose)
    parts = []
    triangles = 0
    for name, color, explode, model, holes in bodies:
        hist, mesh = out / (name+".json"), out / (name+".obj")
        hist.write_text(json.dumps(model, indent=2)+"\n")
        result = subprocess.run([str(exe.resolve()), "--mesh", str(hist), str(mesh)],
                                capture_output=True, text=True, check=True)
        report = result.stdout + result.stderr
        print(name, report.strip())
        m = re.search(r"(\d+) triangles .*volume: ([^,]+), .*shells: (\d+), euler: (-?\d+)", report)
        require(m and float(m[2]) > 0 and int(m[3]) == 1 and int(m[4]) == 2-2*holes,
                name+" unexpected mesh report: "+report)
        triangles += int(m[1])
        parts.append(dict(name=name, color=color, explode=explode, obj=mesh.name, history=hist.name))

    check_pivots(out, bodies, info["pivots"])
    print(f"{len(parts)} bodies, {triangles} triangles")
    item = dict(name="Quacklight", parts=parts, description=(
        "A duckling desk lamp on three riveted pivots. The orange bill shades the diffuser. "
        "Each link has a milled slot, radiused bosses and rounded bore lips."))
    (out / "manifest.json").write_text(json.dumps(dict(items=[item]), indent=2)+"\n")
    (out / "mates.json").write_text(json.dumps(info, indent=2)+"\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--pose", type=float, nargs=3, default=(0, 0, 0), metavar=("ANKLE", "ELBOW", "NECK"),
                     help="Relative joint offsets in degrees. Only local pivot fits are checked.")
    args = cli.parse_args()
    build(args.exe, args.out, args.seed, args.pose)
