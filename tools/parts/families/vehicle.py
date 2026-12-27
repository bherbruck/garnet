"""Editable motorsport components. Run with a Garnet binary to audit the set."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def v(x=0, y=0, z=0):
    return dict(x=round(x, 7), y=round(y, 7), z=round(z, 7))


def radial(angle, radius=1, z=0):
    return v(math.cos(angle)*radius, math.sin(angle)*radius, z)


def row(count, span):
    return [span*(i/(count-1)-0.5) for i in range(count)] if count > 1 else [0.]


def outline(points):
    return [dict(points=[dict(x=a, y=b), dict(x=c, y=d)])
            for (a, b), (c, d) in zip(points, points[1:]+points[:1])]


class Build:
    def __init__(self, family, name, color, camera, pitch):
        self.family = family
        self.name = name
        self.color = color
        self.camera = camera
        self.pitch = pitch
        self.features = []

    def add(self, name, op, kind, height, at, **kw):
        self.features.append(dict(id=name, op=op, kind=kind, at=at, height=height, **kw))

    def tube(self, name, op, diameter, height, at, **kw):
        self.add(name, op, "circle", height, at, length=diameter, **kw)

    def block(self, name, op, width, depth, height, at, **kw):
        self.add(name, op, "box", height, at, length=width, width=depth, **kw)

    def profile(self, name, op, points, height, at, **kw):
        self.add(name, op, "custom", height, at, spans=outline(points), **kw)

    def emit(self, genus, description):
        return dict(family=self.family, name=self.name, description=description,
                    color=self.color, camera=self.camera, genus=genus,
                    history=dict(pitch=self.pitch, features=self.features))


def wheel(i, j):
    spokes = i+5
    lugs = (4, 5, 6, 5, 4)[j]
    shape = ("Forward rake", "Bow", "Straight", "Flare", "Reverse rake")[j]
    b = Build("Alloy wheels", f"{shape} wheel with {spokes} spokes",
              ("#738799", "#be8a47", "#809aa9", "#8a91ac", "#bd7343")[j], [-42, 53], 1.82 if j in (1, 3) else 1.78)
    depth = 17+2*j
    b.tube("barrel", "base", 94, depth, v(), rim=1.65)
    b.tube("drum_space", "cut", 78, depth+10, v(), bevel=0.8)
    for side, s in (("front", 1), ("back", -1)):
        b.tube(side+"_lip", "cut", 85, 7, v(z=s*depth/2), rim=1.0, blend=0.65)
    b.tube("hub", "join", 37, 18, v(z=1), rim=1.8)
    # Local X runs outwards along the spoke. Radius and sweep change
    # independently so the bolt circle stays fixed on the hub.
    sweep = (-6, -2.5, 0, 3, 6)[j]
    bow = (0, 4, 0, -2, 0)[j]
    root = (5.2, 5, 4.7, 4.3, 5.2)[j]
    foot = (4.4, 5, 4.7, 8.2, 4.4)[j]
    mid = 6.35 if j in (1, 3) else (root+foot)/2-0.6
    blade = [(-14, -root), (0, sweep/2+bow-mid), (14, sweep-foot),
             (14, sweep+foot), (0, sweep/2+bow+mid), (-14, root)]
    for k in range(spokes):
        a = math.tau*k/spokes
        b.profile(f"spoke_{k+1}", "join", blade, 8+0.45*j, radial(a, 28, 0.3),
                  ref=radial(a), rim=1.3, blend=1.15)
    eyes = spokes if j in (1, 3) else 0
    for k in range(eyes):
        b.tube(f"spoke_eye_{k+1}", "cut", 5.6, 24,
               v(y=sweep/2+bow), anchor=f"spoke_{k+1}", bevel=0.7)
    b.tube("pilot", "cut", 11, 30, v(), bevel=1)
    for k in range(lugs):
        a = (2*k+1)*math.pi/lugs
        b.tube(f"lug_{k+1}", "cut", 5.4, 30, radial(a, 12.2), bevel=0.65)
        b.tube(f"seat_{k+1}", "cut", 8, 8, radial(a, 12.2, 11), blend=0.5)
    style = "drilled" if eyes else "solid"
    return b.emit(spokes+lugs+eyes+1,
                  f"{spokes} {style} spokes meet a {depth} mm barrel. "
                  f"The hub has {lugs} recessed lug seats and an 11 mm pilot bore.")


def pedal(i, j):
    rows = (2, 3, 3, 4, 4)[i]
    cols = (3, 2, 3, 2, 3)[i]
    count = (1, 2, 3, 2, 1)[j]
    reach = (-6, -3, 0, 3, 6)[j]
    name = ("Heel", "Touring", "Sprint", "Rally", "Toe")[j]
    b = Build("Pedal levers", f"{name} pedal, {rows} by {cols} grip",
              ("#467f98", "#aa6046", "#78909e", "#a07b3f", "#6274ad")[i], [-58, 51], 1.28)
    arm = [(-47, -7), (-24, -9), (9, reach-10), (29, reach-14),
           (29, reach+14), (9, reach+10), (-24, 9), (-47, 7)]
    b.profile("pedal_lever", "base", arm, 9, v(), rim=1.8)
    b.tube("pivot", "join", 19, 28+2*j, v(-45), axis=v(y=1), rim=1.6, blend=1.5)
    b.tube("pivot_pin", "cut", 9, 48, v(-45), axis=v(y=1), bevel=0.95)
    for k, x in enumerate(row(count, 28)):
        x -= 12
        y = reach*max(0, (x+24)/33)
        b.tube(f"web_eye_{k+1}", "cut", (10, 8, 7, 8, 10)[j], 20, v(x, y), blend=0.95)
    w = 16+0.65*j
    toe = [(-17, -w+4), (-12, -w), (12, -w), (17, -w+5),
           (17, w-5), (12, w), (-12, w), (-17, w-4)]
    b.profile("toe_plate", "join", toe, 12, v(31, reach, 1), rim=2, blend=1.5)
    if cols == 2:
        b.block("traction_rib", "join", 26, 6, 6, v(31, reach, 6.8),
                rim=1.4, blend=1)
    if rows == 2:
        for side, x in (("heel", 25.5), ("toe", 36.5)):
            b.block(side+"_groove", "cut", 4, 25, 6, v(x, reach, 7.4),
                    rim=1.2, bevel=0.55)
    for a, x in enumerate(row(rows, 22)):
        for c, y in enumerate(row(cols, 19+0.7*j)):
            b.tube(f"grip_{a+1}_{c+1}", "cut", 4.6 if rows==4 else 5.8, 24,
                   v(31+x, reach+y), bevel=0.7)
    holes = rows*cols
    offset = "centered" if reach == 0 else f"offset {abs(reach)} mm to the " + ("left" if reach > 0 else "right")
    tread = "raised center rib" if cols == 2 else "pair of grip grooves" if rows == 2 else "rounded perimeter"
    return b.emit(1+count+holes,
                  f"The toe plate is {offset} relative to the pivot center. "
                  f"It has {holes} chamfered holes and a {tread}.")


def caliper(i, j):
    pairs = (2, 2, 3, 3, 4)[i]
    spans = (2, 3, 2, 4, 3)[i]
    vents = (0, spans, 2, 1, spans)[j]
    style = ("Solid", "Vented", "Twin port", "Single port", "Wide bridge")[j]
    b = Build("Brake calipers", f"{style} caliper, {2*pairs} pots and {spans} bridges",
              ("#bd453e", "#d2792d", "#477cad", "#ab415b", "#597c70")[j], [-65, 32], 1.64)
    wall = 14+j*0.7
    gap = 13+i*0.8
    side = (wall+gap)/2
    dia = (25, 23, 21, 20, 16)[i]
    # The side castings carry blind piston pockets. Their common opening
    # below the bridges follows the plane of the disc.
    for label, sign in (("outer", -1), ("inner", 1)):
        b.block(label+"_rail", "base" if sign == -1 else "join",
                82, wall, 24, v(0, sign*side), rim=2.4)
        for k, x in enumerate(row(pairs, 45 if pairs==2 else 60)):
            tag = f"{label}_piston_{k+1}"
            b.tube(tag, "join", dia, 10, v(x, sign*(side+wall/2)), axis=v(y=1),
                   rim=1.4, blend=1.3)
            b.tube(tag+"_recess", "cut", dia-7, 10,
                   v(x, sign*(side+wall/2+5)), axis=v(y=1), rim=1, bevel=0.8)
    for k, x in enumerate(row(spans, 56+j*1.2)):
        b.block(f"bridge_{k+1}", "join", 12+j, 2*side+7, 10+i*0.6,
                v(x, 0, 12), rim=2, blend=1.55)
    for k in range(vents):
        index = round(k*(spans-1)/(vents-1)) if vents>1 else spans//2
        x = row(spans, 56+j*1.2)[index]
        b.tube(f"vent_{k+1}", "cut", 6.4+0.5*j, 22, v(x, 0, 12), bevel=0.8)
    for k, x in enumerate((-34, 34) if j%2 else (-34,)):
        # A hexagonal bleed fitting with a blind axial recess.
        hexagon = [(5.3*math.cos(a*math.pi/3), 5.3*math.sin(a*math.pi/3)) for a in range(6)]
        b.profile(f"bleeder_{k+1}", "join", hexagon, 14, v(x, -side, 16),
                  rim=0.8, blend=1.1)
        b.tube(f"bleeder_port_{k+1}", "cut", 4.4, 10, v(x, -side, 22), bevel=0.75)
    for k, x in enumerate((-46, 46)):
        b.tube(f"ear_{k+1}", "join", 19, wall, v(x, -side, -4),
               axis=v(y=1), rim=1.45, blend=1.6)
        b.tube(f"pin_{k+1}", "cut", 8, wall+10, v(x, -side, -4), axis=v(y=1), bevel=1)
    fitting = "two bleed fittings" if j%2 else "one bleed fitting"
    return b.emit(spans-1+vents+2,
                  f"Opposed banks of {pairs} blind piston seats straddle a {gap:g} mm disc gap. "
                  f"The outer rail carries two mounting ears and {fitting}.")


def upright(i, j):
    patterns = [
        [(-27, -32), (22, -34), (-12, 41)],
        [(-28, -30), (20, -35), (39, 7), (-10, 42)],
        [(-35, -23), (16, -36), (39, 3), (6, 42)],
        [(-23, -35), (23, -35), (40, 6), (-8, 43), (-39, 8)],
        [(-31, -27), (14, -40), (42, -7), (19, 37), (-28, 34)],
    ]
    arms = patterns[i]
    pattern = ("Tripod", "Side steer", "High steer", "Twin link", "Wide track")[i]
    eye_count = (0, 1, 2, len(arms)-1, len(arms))[j]
    b = Build("Suspension uprights", f"{pattern} upright, {20+2*j} mm bearing",
              ("#6b8099", "#cb8840", "#4a9187", "#a56450", "#6888ae")[j], [-48, 46], 1.56)
    b.tube("bearing_housing", "base", 43, 22+j, v(), rim=2.1)
    forks = (0, 1, 0, 1, 2)[j]
    for k, (x, y) in enumerate(arms):
        a = math.atan2(y, x)+0.026*(j-2)
        distance = math.hypot(x, y)
        half = (distance-15)/2
        width = 7+j*0.35
        web = [(-half, -11), (half, -width), (half, width), (-half, 11)]
        b.profile(f"web_{k+1}", "join", web, 11+j*0.65,
                  radial(a, distance-half), ref=radial(a), rim=1.6, blend=1.5)
        boss_h = 17+(k%2)*3+0.5*j
        b.tube(f"lug_{k+1}", "join", 18.5, boss_h, radial(a, distance), rim=1.6, blend=1.2)
        b.tube(f"joint_{k+1}", "cut", 8+0.45*j, 34, radial(a, distance), bevel=0.95)
        # A fork divides the pin bore into two independently drilled ears.
        if k < forks:
            b.block(f"clevis_{k+1}", "cut", 23, 24, 6,
                    radial(a, distance+3.5), ref=radial(a), rim=1.0, bevel=0.6)
        if k < eye_count:
            b.tube(f"relief_{k+1}", "cut", 6.3, 34, radial(a, 27), blend=0.85)
    b.tube("bearing", "cut", 20+2*j, 40, v(), bevel=1.1)
    b.tube("bearing_seat", "cut", 26+2*j, 9, v(z=11+0.5*j), blend=0.85)
    joints = ("Unsplit bosses carry each pin.", "One clevis has a 6 mm fork gap.",
              "Two split clevises have 6 mm fork gaps.")[forks]
    return b.emit(1+len(arms)+eye_count+forks,
                  f"{len(arms)} tapered webs radiate from a stepped {20+2*j} mm through bore. {joints}")


def saddle(i, j):
    ports = i+1
    bolts = (1, 2, 1, 2, 2)[j]
    width = (26, 30, 34, 38, 42)[j]
    bore = 18+2*j
    r = bore/2+13
    z = r-4.5
    b = Build("Anti-roll bar mounts", f"{bore} mm saddle with {ports} crown "+("port" if ports==1 else "ports"),
              ("#428385", "#6389b5", "#ba7349", "#718698", "#ad8844")[i], [-73, 23], 1.56 if j>=3 else 1.49)
    half = r+21
    d = width/2
    corners = [(-half, 5-d), (5-half, -d), (half-5, -d), (half, 5-d),
               (half, d-5), (half-5, d), (5-half, d), (-half, d-5)]
    b.profile("foot", "base", corners, 9, v(z=-1.5), rim=1.65)
    b.block("pedestal", "join", 2*r-5, width-6, z+3, v(z=z/2), rim=1.8, blend=2.0)
    b.tube("arch", "join", 2*r, width-4, v(z=z), axis=v(y=1), rim=1.8, blend=1.6)
    for k, s in enumerate((-1, 1)):
        b.tube(f"collar_{k+1}", "join", bore+7, 7, v(0, s*(d-1), z),
               axis=v(y=1), rim=1.15, blend=0.85)
        if bolts == 2:
            # Each gusset sits between its pair of anchor bolts.
            b.block(f"gusset_{k+1}", "join", 15, 7, z-1, v(s*(r-2.5), 0, z/2),
                    ref=v(s), chamfer=9, blend=1.4)
        for m, y in enumerate(row(bolts, width-15)):
            x = s*(r+10)
            b.tube(f"bolt_{k+1}_{m+1}", "cut", 7.5, 22, v(x, y), bevel=0.85)
            b.tube(f"seat_{k+1}_{m+1}", "cut", 11.2, 7, v(x, y, 4), blend=0.5)
    b.tube("bushing", "cut", bore, width+16, v(z=z), axis=v(y=1), bevel=1.1)
    for k, a in enumerate(row(ports, 2.45)):
        rr = r-5.25
        b.tube(f"crown_{k+1}", "cut", 5.3, width+15,
               v(rr*math.sin(a), 0, z+rr*math.cos(a)), axis=v(y=1), bevel=0.7)
    foot = "gusseted" if bolts == 2 else "flat"
    return b.emit(1+2*bolts+ports,
                  f"Twin collars locate the {bore} mm bushing. The {width} mm wide {foot} "
                  f"mounting foot carries {2*bolts} recessed bolt seats.")


def designs():
    for family in (wheel, pedal, caliper, upright, saddle):
        for i in range(5):
            for j in range(5):
                yield family(i, j)


def check(exe):
    models = list(designs())
    assert len(models) == len({m["name"] for m in models}) == 125
    histories = {json.dumps(m["history"]["features"], sort_keys=True) for m in models}
    assert len(histories) == len(models)
    failures = 0
    with tempfile.TemporaryDirectory() as temp:
        src, dst = Path(temp)/"body.json", Path(temp)/"body.obj"
        for n, model in enumerate(models):
            src.write_text(json.dumps(model["history"], allow_nan=False))
            start = time.perf_counter()
            run = subprocess.run([exe, "--mesh", src, dst], text=True, capture_output=True)
            elapsed = time.perf_counter()-start
            dst.unlink(missing_ok=True)
            stats = re.search(r"(\d+) triangles .*shells: (\d+), euler: (-?\d+)", run.stdout)
            good = run.returncode == 0 and stats and int(stats[2]) == 1 and int(stats[3]) == 2-2*model["genus"]
            if not good:
                failures += 1
            print(n, model["name"], int(elapsed*1000), stats[1] if stats else 0,
                  "ok" if good else f"expected {2-2*model['genus']} {run.stdout} {run.stderr}", flush=True)
    return failures


if __name__ == "__main__":
    sys.exit(check(sys.argv[1]))
