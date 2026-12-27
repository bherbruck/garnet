"""Three desk objects with editable Garnet histories, in millimetres.

Run with --exe bin/garnet-linux-x86_64 --out /tmp/desk --seed 42.
Garnet generates and refines all meshes in assembled world coordinates.
Explode vectors only affect the viewer. These are concept parts, with
clearance for inserts and plain bearings, no threads or adhesive geometry.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import subprocess
from tempfile import TemporaryDirectory

X = (1, 0, 0)
Y = (0, 1, 0)
Z = (0, 0, 1)


def xyz(coords):
    return dict(zip("xyz", coords))


def shift(pt, axis, amount):
    return tuple(x + a*amount for x, a in zip(pt, axis))


def tool(name, op, kind, at, size, height, axis=Z, ref=X, **details):
    return dict(id=name, op=op, kind=kind, at=xyz(at), length=size, height=height,
                axis=xyz(axis), ref=xyz(ref), **details)


def disk(name, op, at, diameter, height, axis=Z, **finish):
    return tool(name, op, "circle", at, diameter, height, axis, **finish)


def block(name, op, at, x, y, h, axis=Z, ref=X, **finish):
    return tool(name, op, "box", at, x, h, axis, ref, width=y, **finish)


def oval(name, op, at, x, y, height, radius, axis=Z, **finish):
    """An extruded rounded rectangle, independent plan and cap radii."""
    sketch = name+"-outline"
    return [
        dict(id=sketch, op="sketch", at=xyz(at), axis=xyz(axis),
             section=dict(kind="rounded", length=x, width=y, radius=radius)),
        dict(id=name, op="extrude", mode=op, sketch=sketch,
             height=height/2, back=height/2, **finish),
    ]


def seam(name, radius):
    return dict(id=name+"-fillet", op="finish", kind="seam", anchor=name, blend=radius)


class Collection:
    def __init__(self, exe, out):
        self.exe = exe.resolve()
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.items = []

    def item(self, title, description, angle):
        self.parts = []
        self.items.append(dict(name=title, description=description,
                               camera=angle, parts=self.parts))
        print(title)

    def part(self, key, label, color, pull, pitch, features, holes=0, air=(), stock=()):
        src = self.out / (key+".json")
        obj = self.out / (key+".obj")
        model = dict(features=features, pitch=pitch)
        if air or stock:
            model["probes"] = [xyz(p) for p in (*air, *stock)]
        src.write_text(json.dumps(model, indent=2)+"\n")
        # Check passages and wall samples on the native field independently
        # of the triangle mesh or the assembled interference test.
        if air or stock:
            with TemporaryDirectory(dir=self.out) as tmp:
                dst = Path(tmp) / "field-values.json"
                subprocess.run([self.exe, "--probe", src, dst], check=True)
                values = json.loads(dst.read_text())
            expected = [1]*len(air) + [-1]*len(stock)
            if not all(v*s > 0 for v, s in zip(values, expected, strict=True)):
                raise ValueError(f"{key} failed passage or wall check")
        run = subprocess.run([self.exe, "--refine", src, obj], capture_output=True, text=True)
        report = run.stdout + run.stderr
        print(" ", label, report.strip())
        if run.returncode:
            raise RuntimeError(f"native build failed for {key}")
        m = re.search(r"(\d+) triangles .*volume: ([^,]+), .*shells: (\d+), euler: (-?\d+)", report)
        if not m or float(m[2]) <= 0 or int(m[3]) != 1 or int(m[4]) != 2 - 2*holes:
            raise ValueError(f"{key} should have one closed shell and {holes} handles")
        self.parts.append(dict(name=label, obj=obj.name, history=src.name, color=color, explode=pull))


def loop(c, rng):
    """A rear cheek carries an overhung reel and leaves the roll accessible."""
    c.item("Loop tape dispenser",
           "A three-hole hub carries an 18 mm roll. Remove the rear collar and slide out the slotted axle "
           "to change rolls. A separate serrated insert sits in the nose.",
           [-63, 21])
    x, z = -25, 47
    outer = rng.randint(56, 60)
    blade_x = rng.randint(43, 46)
    # Axis along Y. From front to back: retainer, hub, rear cheek, pin end.
    casing = [
        *oval("sole", "base", (0, 0, 6), 122, 48, 12, 19, rim=3.5),
        block("cheek", "join", (x, 16, 27), 30, 40, 10, Y, rim=2.4, blend=3),
        disk("bearing", "join", (x, 16, z), 30, 10, Y, rim=2.4),
        disk("axle-bore", "cut", (x, 16, z), 9.8, 23, Y, bevel=0.8),
        *oval("tower", "join", (blade_x, 0, 29), 24, 38, 44, 8, rim=2.5, blend=3),
        disk("finger-scoop", "cut", (blade_x-20, 0, 32), 33, 58, Y),
        seam("finger-scoop", 1.9),
        block("blade-mortise", "cut", (blade_x, 0, 52), 8.6, 31, 16, bevel=0.8),
    ]
    c.part("loop-casing", "Cantilever frame", "#f05b38", (0, 12, -12), 2.22, casing, 1,
           air=[(x, y, z) for y in range(11, 22)] + [(blade_x, 0, 47)],
           stock=[(x+10, 16, z), (blade_x, 0, 41)])
    c.part("loop-roll", "18 mm roll", "#ffdda0", (0, -20, 0), 1.99, [
        disk("stock", "base", (x, 0, z), outer, 18, Y, rim=1.1),
        disk("core", "cut", (x, 0, z), 32, 26, Y, bevel=0.65),
    ], 1)
    hub = [
        disk("drum", "base", (x, 0, z), 30.4, 19.6, Y, rim=1.6),
        disk("pilot", "cut", (x, 0, z), 9.8, 30, Y, bevel=0.85),
    ]
    for k in range(3):
        a = math.tau*k/3 + math.pi/2
        hub.append(disk(f"window-{k+1}", "cut", (x+10*math.cos(a), 0, z+10*math.sin(a)),
                        6, 30, Y, blend=0.65))
    c.part("loop-spool", "Windowed spool", "#263949", (0, -45, 0), 1.44, hub, 4)
    c.part("loop-pin", "Slotted axle", "#efaa3d", (0, -81, 0), 1.20, [
        disk("axle", "base", (x, 7, z), 8.3, 38, Y, rim=0.8),
        disk("head", "join", (x, -12.55, z), 14.4, 4.5, Y, rim=1.55),
        block("driver", "cut", (x, -14.9, z), 10.5, 2.8, 4, Y, (1, 0, 1)),
    ])
    c.part("loop-collar", "Rear hex collar", "#efaa3d", (0, 38, 0), 1.02, [
        dict(id="nut", op="base", kind="custom", spans=hexagon(15), axis=xyz(Y),
             at=xyz((x, 23.8, z)), height=4.4, rim=0.9),
        disk("through", "cut", (x, 23.8, z), 9.6, 13, Y, bevel=0.5),
    ], 1)
    # Stock enters the mortise by 5.3 mm. Seven V-cuts form the serrations.
    teeth = [block("stock", "base", (blade_x, 0, 51.2), 6, 28, 11,
                   chamfer=2.2)]
    for i in range(7):
        teeth.append(block(f"notch-{i+1}", "cut", (blade_x, 4*i-12, 57.1),
                           3.1, 3.1, 12, X, (0, 1, 1)))
    c.part("loop-cutter", "Tear bar", "#97b8c1", (0, 0, 24), 0.84, teeth)


def hexagon(width):
    """Hex stock specified by distance across flats."""
    r = width/math.sqrt(3)
    p = [dict(x=r*math.cos(i*math.pi/3), y=r*math.sin(i*math.pi/3)) for i in range(6)]
    return [dict(points=[p[i], p[(i+1) % 6]]) for i in range(6)]


def bloom(c, rng):
    c.item("Bloom bit carousel",
           "An eight-position turntable for quarter-inch shanks. Four lift-out hex drivers "
           "sit in chamfered wells. Turn the scalloped edge around the brass pivot.",
           [-62, 34])
    n = 8
    angle = math.radians(rng.randint(6, 19))

    def polar(i, radius, z):
        a = angle + i*math.tau/n
        return radius*math.cos(a), radius*math.sin(a), z

    c.part("bloom-base", "Stationary foot", "#2c2844", (0, 0, -16), 1.68, [
        disk("foot", "base", (0, 0, 3.5), 53, 7, rim=2.4),
        disk("pin-seat", "cut", (0, 0, 3.5), 9.6, 15, bevel=0.75),
        disk("counterbore", "cut", (0, 0, 0), 16.8, 7.6, bevel=0.6),
    ], 1)
    rotor = [disk("table", "base", (0, 0, 15.5), 60, 16, rim=2.3)]
    for i in range(n):
        rotor.append(disk(f"grip-{i+1}", "cut", polar(i+0.5, 36, 15), 22, 28, blend=1.15))
    rotor.append(disk("bearing", "cut", (0, 0, 15), 9.9, 26, bevel=0.8))
    for i in range(n):
        rotor.append(disk(f"well-{i+1}", "cut", polar(i, 19, 18.5), 9, 16, bevel=0.85))
    c.part("bloom-rotor", "Scalloped tool wheel", "#b99ae6", (0, 0, 0), 1.45, rotor, 1,
           air=[polar(i, 19, z) for i in range(n) for z in (11, 16, 22)] + [(0, 0, 15)],
           stock=[polar(i, 19, 9) for i in range(n)])
    c.part("bloom-pin", "Pivot stud", "#f4b254", (0, 0, 36), 1.13, [
        disk("stem", "base", (0, 0, 13), 8.5, 25.6, rim=0.7),
        disk("upset", "join", (0, 0, 1.75), 14.6, 2.8, rim=0.8),
        disk("shoulder", "join", (0, 0, 26.9), 18, 5.8, rim=1.6),
        disk("button", "join", (0, 0, 31.5), 13, 6, rim=1.2, bevel=0.7),
        block("slot", "cut", (0, 0, 34.7), 9, 2.6, 4, ref=(1, 1, 0)),
    ])
    for k, tip in enumerate((3, 4, 5, 6)):
        i = 2*k
        pos = polar(i, 19, 21)
        parts = [
            dict(id="shank", op="base", kind="custom", spans=hexagon(6.35),
                 at=xyz(pos), height=19, rim=0.7),
            disk("neck", "join", polar(i, 19, 31.8), 4.9, 6, blend=0.6),
            dict(id="tip", op="join", kind="custom", spans=hexagon(tip),
                 at=xyz(polar(i, 19, 38.2)), height=9, rim=0.45),
        ]
        c.part(f"bloom-bit-{tip}", f"H{tip} driver", "#5e6e80",
               polar(i, 10, 19+2*k), 1.04, parts)


def cove(c, rng):
    c.item("Cove phone valet",
           "A tilted phone stand and pocket tray share one base. The opening between the "
           "two stops feeds a cable channel under the base. Two soft ribs protect the phone.",
           [-65, 35])
    tilt = math.radians(rng.randint(15, 22))
    up = (0, math.sin(tilt), math.cos(tilt))
    front = (0, -math.cos(tilt), math.sin(tilt))

    def local(x=0, rise=0, offset=0):
        return shift(shift((-34+x, -16, 19), up, rise), front, offset)

    # The backrest extends into the base before its root is rounded. The
    # aperture removes material without crossing the pocket to the right.
    frame = [
        *oval("plinth", "base", (0, 0, 9.5), 178, 98, 19, 24, rim=5.2),
        *oval("rest", "join", local(rise=30, offset=-8), 75, 78, 16, 15, front,
              rim=3.6, blend=4.2),
        *oval("rest-window", "cut", local(rise=38, offset=-8), 32, 42, 34, 13, front, bevel=2),
        disk("tray", "cut", (48, 0, 17), 65, 19, rim=4),
        seam("tray", 2.5),
    ]
    for side, x in zip(("left", "right"), (-25, 25)):
        frame.extend(oval(side+"-stop", "join", local(x, 3, 22), 22, 24, 11, 7, front,
                          rim=3.2, blend=2))
        frame.extend(oval(side+"-slot", "cut", local(x, 36, 0), 10, 46, 9, 4, front))
    frame.extend(oval("cable-port", "cut", (-34, -25, 10), 22, 21, 36, 8, bevel=1.8))
    # A horizontal round cutter opens the underside to the rear edge, so
    # the cable can leave the port even when the plinth sits on a desk.
    frame.append(disk("cable-race", "cut", (-34, 16, 1), 13, 82, Y, blend=1.1))
    c.part("cove-stand", "Cradle and dish", "#147979", (0, 0, 0), 2.68, frame, 2,
           air=[(-34, y, 4) for y in range(-25, 51, 2)] +
               [(-34, -25, z) for z in range(4, 25)] + [(48, 0, 11)],
           stock=[(-34, 12, 12), (48, 0, 5), local(25, 36, -9)])
    c.part("cove-cork", "Tray liner", "#edaa64", (0, 0, 31), 2.04, [
        disk("mat", "base", (48, 0, 10), 58, 4.5, rim=1.8),
    ])
    for side, x in zip(("left", "right"), (-25, 25)):
        c.part("cove-"+side, side.title()+" cushion", "#f5cd86", shift((0, 0, 0), front, 21),
               1.36, oval("rib", "base", local(x, 36, -0.5), 8.7, 44, 7.5, 4, front, rim=2.9))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    args = cli.parse_args()
    rng = random.Random(args.seed)
    group = Collection(args.exe, args.out)
    for make in [loop, bloom, cove]:
        make(group, rng)
    (args.out / "manifest.json").write_text(json.dumps(dict(seed=args.seed, items=group.items), indent=2)+"\n")


if __name__ == "__main__":
    main()
