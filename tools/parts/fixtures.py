"""Four single-body Parts Studio examples built with native Garnet histories.

Dimensions in mm. Seeded choices change fin heights, port sizes and spoke widths.
Use --exe /path/to/garnet --out previews/fixtures --seed 42 to rebuild.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import subprocess
from tempfile import TemporaryDirectory


def v(x=0, y=0, z=0):
    return dict(x=round(x, 7), y=round(y, 7), z=round(z, 7))


def radial(angle, radius=1, z=0):
    return v(radius*math.cos(angle), radius*math.sin(angle), z)


class Body:
    def __init__(self, name, label, color, camera, pitch, genus, description):
        self.name, self.label, self.color = name, label, color
        self.camera, self.pitch, self.genus = camera, pitch, genus
        self.description = description
        self.features, self.air, self.stock = [], [], []

    def add(self, name, operation, **params):
        self.features.append(dict(id=name, op=operation, **params))

    def cylinder(self, name, operation, diameter, depth, at, **params):
        self.add(name, operation, kind="circle", length=diameter, height=depth, at=at, **params)

    def box(self, name, operation, length, width, depth, at, **params):
        self.add(name, operation, kind="box", length=length, width=width, height=depth, at=at, **params)

    def join(self, name, **params):
        self.add(name, "combine", mode="join", **params)

    def round_lip(self, name, radius):
        self.add(name+"_round", "finish", kind="seam", anchor=name, blend=radius)

    def face_underside(self):
        # Remove the machining allowance and any weld protruding below it.
        self.box("face_underside", "cut", 100, 85, 10, v(z=-5), bevel=0.75)
        self.air.extend(v(x, y, -0.1) for x in (-21, 21) for y in (-4, 4))

    def history(self):
        return dict(pitch=self.pitch, features=self.features, probes=self.air+self.stock)


def flange(rng):
    p = Body("flange", "Four-lug hose flange", "#d79b44", [-48, 38], 1.10, 5,
             "Four mounting ears carry recessed bolt seats. Short gussets stiffen "
             "the neck below two rounded hose beads.")
    p.cylinder("flange_plate", "base", 42, 10.6, v(z=3.7), rim=1.4)
    bolt = rng.choice([5.5, 6, 6.5])
    for i in range(4):
        a = math.tau*i/4
        ear = f"lug_{i+1}"
        p.add(ear+"_module", "begin")
        p.cylinder(ear, "base", 17, 12.6, radial(a, 25.5, 4.7), rim=1.35)
        p.cylinder(ear+"_hole", "cut", bolt, 16, v(), anchor=ear, bevel=0.75)
        p.join(ear+"_root", blend=1.7)
        # Spotface after the weld so the shoulder stays flat at the plate.
        p.cylinder(ear+"_seat", "cut", 11.5, 6, v(z=0.5),
                   anchor=ear, face="top", rim=0.4, edge="bottom", bevel=0.65)
        p.air.append(radial(a, 21, 9.3))
        p.air.extend(radial(a, 25.5, z) for z in range(12))
        p.stock.append(radial(a, 31.5, 5))
    p.face_underside()
    p.cylinder("shoulder", "join", 30, 6, v(z=10), rim=1.15, blend=1.15)
    p.cylinder("neck", "join", 22, 30, v(z=22), rim=1.1, blend=1.35)
    for i in range(4):
        a = math.tau*(i+0.5)/4
        p.box(f"gusset_{i+1}", "join", 11, 5.6, 13, radial(a, 14.2, 14),
              ref=radial(a), chamfer=9, blend=1.3)
    bead = rng.choice([25, 26])
    for i, z in enumerate((25, 33)):
        p.cylinder(f"hose_bead_{i+1}", "join", bead, 4.2, v(z=z), rim=1.65, blend=0.8)
    p.cylinder("passage", "cut", 15, 44, v(z=18))
    p.round_lip("passage", 1.1)
    p.air.extend(v(z=z) for z in range(38))
    p.stock.extend(v(x=9.3, z=z) for z in (5, 20, 28, 34))
    return p


def cooler(rng):
    p = Body("cooler", "Twin-channel heat sink", "#338ecc", [-49, 27], 1.49, 20,
             "Seven drilled fins let air cross the channels. Two straight coolant "
             "passages run between raised end collars, clear of all four bolt holes.")
    p.box("cold_plate", "base", 64, 38, 15, v(z=7.5), rim=1.7)
    port = rng.choice([7, 7.5, 8])
    # Keep the lowest point of each 16 mm collar clear of the mating face.
    line = 8.5
    for x, side in [(-11, "left"), (11, "right")]:
        for sign, end in [(-1, "inlet"), (1, "outlet")]:
            pipe = f"{side}_{end}"
            p.add(pipe+"_module", "begin")
            p.cylinder(pipe, "base", 13.5, 11, v(x, sign*21, line),
                       axis=v(y=sign), rim=1.15)
            p.cylinder(pipe+"_collar", "join", 16, 4, v(z=3.4), anchor=pipe, rim=1.3, blend=0.6)
            p.join(pipe+"_weld", bevel=1.3)
        p.cylinder(side+"_coolant", "cut", port, 62, v(x, 0, line), axis=v(y=1))
        p.round_lip(side+"_coolant", 1.1)
        p.air.extend(v(x, y, line) for y in range(-27, 28))
        p.stock.extend([v(x, 0, 1.8), v(x, 0, 13.6)])
    crest = rng.choice([21, 22, 23])
    for i in range(-3, 4):
        height = crest - abs(i)*2.8
        p.box(f"fin_{i+4}", "join", 34, 4, height, v(i*6.75, 0, 14+height/2),
              ref=v(y=-1), edge="bottom", chamfer=4.5, rim=0.8, blend=0.85)
        p.stock.append(v(x=i*6.75, z=20))
        if i < 3:
            p.air.append(v(x=(i+0.5)*6.75, z=20))
    # Drill all seven fins at once, keeping the holes above the water jacket.
    for name, y in (("front", -6), ("rear", 6)):
        p.cylinder(name+"_crossflow", "cut", 6.25, 52, v(y=y, z=21.2), axis=v(x=1), ref=v(z=1),
                   bevel=0.45)
        p.air.extend(v(x, y, 21.2) for x in range(-24, 25))
    for i, (x, y) in enumerate([(-27, -13), (27, -13), (27, 13), (-27, 13)]):
        p.cylinder(f"mount_{i+1}", "cut", 5.5, 22, v(x, y, 7.5), bevel=0.9)
        p.air.extend(v(x, y, z) for z in (0, 4, 8, 12, 15))
    return p


def bearing(rng):
    p = Body("bearing", "Pedestal bearing housing", "#289985", [-62, 21], 1.17, 4,
             "Two shouldered bearing seats share a horizontal bore. A top oil "
             "port opens into the bore between the seats. Sloping ribs brace both feet.")
    axis = v(y=-1)
    p.box("sole", "base", 57, 26, 9.6, v(z=3.2), rim=1.65)
    p.box("web", "join", 31, 15, 19, v(z=15), rim=1.5, blend=2.3)
    p.add("barrel_module", "begin")
    p.cylinder("barrel", "base", 37, 23, v(z=28), axis=axis, rim=1.9)
    for j in (-1, 1):
        p.cylinder("front_register" if j<0 else "rear_register", "join",
                   31, 7, v(y=j*12.5, z=28), axis=axis, rim=1.1, blend=1.0)
    p.cylinder("oil_boss", "join", 12, 8, v(z=48), rim=1.0, blend=1.2)
    p.join("barrel_weld", blend=2.1)
    for sign, side in [(-1, "left"), (1, "right")]:
        p.add(side+"_module", "begin")
        p.cylinder(side+"_foot", "base", 18, 12.6, v(x=sign*29, z=4.7), rim=1.3)
        p.box(side+"_rib", "join", 14, 8, 21, v(x=sign*15.5, z=15.5),
              ref=v(x=sign), chamfer=13, blend=1.5)
        p.join(side+"_weld", blend=1.45)
        p.cylinder(side+"_mount", "cut", 7.5, 20, v(x=sign*29, z=6), bevel=1.05)
        p.air.extend(v(x=sign*29, z=z) for z in range(12))
        p.stock.append(v(x=sign*16, z=11))
    p.face_underside()
    p.cylinder("bore", "cut", 19, 42, v(z=28), axis=axis, bevel=0.75)
    seat = rng.choice([24, 25])
    for sign, end in [(-1, "front"), (1, "rear")]:
        p.cylinder(end+"_seat", "cut", seat, 10, v(y=sign*15, z=28), axis=axis, bevel=1.0)
    p.cylinder("oil_feed", "cut", rng.choice([4.8, 5.2]), 27, v(z=43))
    p.round_lip("oil_feed", 0.95)
    p.air.extend(v(y=y, z=28) for y in range(-16, 17))
    p.air.extend(v(z=z) for z in range(28, 53))
    p.stock.extend([v(z=15), v(x=11, z=28), v(x=4.5, z=49)])
    return p


def wheel(rng):
    p = Body("handwheel", "Scalloped handwheel", "#ca425e", [-78, 58], 1.29, 8,
             "A keyed hub drives three pierced spokes. Rounded pads outline the "
             "grip. A raised pad on the rim accepts a crank pin.")
    p.cylinder("grip", "base", 80, 12, v(z=14), rim=5.5)
    p.cylinder("inside", "cut", 56, 26, v(z=14), blend=5.5)
    for i in range(12):
        p.add(f"pad_{i+1}", "join", kind="sphere", length=11.5,
              at=radial(math.tau*i/12, 38.3, 14), blend=1.2)
    p.cylinder("hub", "join", 22, 23, v(z=11.5), rim=1.55)
    p.cylinder("collar", "join", 26, 6, v(z=19), rim=1.7, blend=0.8)
    width = rng.choice([12, 12.5])
    for i in range(3):
        a = math.tau*i/3
        arm = f"spoke_{i+1}"
        p.add(arm+"_module", "begin")
        p.box(arm, "base", 27, width, 7.5, radial(a, 20.5, 12), ref=radial(a), rim=2.5)
        p.box(arm+"_slot", "cut", 7, 4.8, 14, v(), anchor=arm, bevel=0.5)
        for dx, tag in [(-3.5, "inner"), (3.5, "outer")]:
            p.cylinder(arm+"_"+tag, "cut", 4.8, 14, v(x=dx), anchor=arm, bevel=0.5)
        p.join(arm+"_fillet", blend=2.0)
        p.air.extend(radial(a, 19, z) for z in range(7, 18))
        p.stock.append(radial(a, 12, 12))
    p.cylinder("handle_pad", "join", 16, 16, v(34, 0, 14.5), rim=1.7, blend=1.15)
    p.cylinder("crank_pin", "cut", 6, 22, v(34, 0, 14), bevel=1.15)
    p.cylinder("drive", "cut", 10, 32, v(z=12))
    p.round_lip("drive", 1)
    p.box("keyway", "cut", 5, 4.5, 32, v(5.5, 0, 12), bevel=0.7)
    for x in (0, 7, 34):
        p.air.extend(v(x=x, z=z) for z in range(24))
    p.stock.extend(radial(math.tau*i/12, 34, 14) for i in range(1, 12))
    return p


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf8")


def build(body, exe, folder):
    source = folder/(body.name+".json")
    target = source.with_suffix(".obj")
    dump(source, body.history())

    def run(mode, destination):
        result = subprocess.run([exe, mode, source, destination], text=True, capture_output=True)
        if result.returncode:
            raise ValueError(f"{body.name} {mode} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    with TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp)/"samples.json"
        run("--probe", path)
        distances = json.loads(path.read_text(encoding="utf8"))
        n = len(body.air)
        if len(distances) != n + len(body.stock) or not (min(distances[:n]) > 0 > max(distances[n:])):
            raise ValueError(f"{body.name} has an obstructed passage or missing stock")
    result = run("--refine", target)
    report = re.search(r"shells: (\d+), euler: (-?\d+)", result)
    if not report or int(report[1]) != 1 or int(report[2]) != 2-2*body.genus:
        raise ValueError(f"{body.name} shell or handle count changed: {result}")
    print(body.name, result)
    part = dict(name=body.label, obj=target.name, history=source.name, color=body.color, explode=[0, 0, 0])
    return dict(name=body.label, description=body.description, camera=body.camera, parts=[part])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--seed", default=42, type=int)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    items = [build(design(rng), args.exe.resolve(), args.out)
             for design in (flange, cooler, bearing, wheel)]
    dump(args.out/"manifest.json", dict(seed=args.seed, items=items))


if __name__ == "__main__":
    main()
