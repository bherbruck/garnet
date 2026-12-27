"""Build a one-piece, eight-way manifold with Garnet's native field history.

All dimensions are in mm. Change the seed to vary outlet directions, shank
lengths, lip proportions and machining allowances. Rebuild either stage with
garnet --refine HISTORY.json OUTPUT.obj. No Python geometry library is required.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import subprocess
from tempfile import TemporaryDirectory


def vector(x=0, y=0, z=0):
    return dict(x=round(x, 7), y=round(y, 7), z=round(z, 7))


def design(seed, pitch):
    rng = random.Random(seed)

    def pick(a, b):
        return round(rng.uniform(a, b), 2)

    features = []

    def add(name, op, kind, **params):
        features.append(dict(id=name, op=op, kind=kind, **params))

    def soften(name, radius):
        # A separate history entry keeps the lip radius editable after boring.
        add(name + "_fillet", "finish", "seam", anchor=name, blend=radius)

    # Set the underside of the foot on the XY plane.
    level = 20
    add("foot", "base", "box", length=50, width=46, height=7,
        at=vector(z=3.5), chamfer=pick(2.5, 3.8))
    add("mantle", "join", "sphere", length=35, at=vector(z=level), blend=2.4)

    # A rolled supply neck with a wide top ferrule.
    add("feed", "join", "circle", anchor="mantle", length=16,
        height=13, at=vector(z=18), blend=1.9)
    add("feed_ferrule", "join", "circle", anchor="feed", face="top",
        at=vector(z=-0.5), length=22, height=6, rim=1.45, blend=0.8)

    # Leave the two forward outlets low, clear of the raised eye bosses.
    arms = []
    phase = pick(-0.45, 0.45)
    for i in range(8):
        stem = f"arm_{i + 1}"
        az = math.radians(-67.5 + i*45 + phase + pick(-0.45, 0.45))
        rise = pick(26, 35) if i in (1, 3, 5) else pick(-1, 9)
        el = math.radians(rise)
        axis = vector(math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el))
        tip = pick(40, 44)
        width = pick(11.7, 12.3)
        barrel_end = tip - 2.7
        add(stem, "join", "circle", anchor="mantle", axis=axis, ref=vector(z=1),
            at=vector(*(v * (barrel_end + 10)/2 for v in axis.values())),
            height=round(barrel_end - 10, 3), length=width, blend=pick(1.45, 2.1))
        # Work in the barrel's end datum so all subsequent features track it.
        datum = dict(anchor=stem, face="top")
        add(stem + "_bead", "join", "circle", **datum, length=round(width+2.7, 2),
            height=3.6, at=vector(z=-8.2), rim=1.15, blend=0.55)
        add(stem + "_ferrule", "join", "circle", **datum, length=round(width+4.2, 2),
            height=6, at=vector(z=-0.3), rim=pick(1.05, 1.45), blend=0.65)
        arms.append((stem, datum, tip))

    for side, x in (("left", -6.7), ("right", 6.7)):
        add(side + "_eye", "join", "sphere", anchor="mantle",
            at=vector(x, -11.9, 11.6), length=10.3, blend=1.2)

    casting = len(features)

    # The drills enter a shared spherical plenum. Their inner ends stop
    # inside it and their outer ends overrun the collars.
    add("plenum", "cut", "sphere", anchor="mantle", length=25)
    add("feed_bore", "cut", "circle", anchor="mantle", length=9.6,
        height=30, at=vector(z=17))
    soften("feed_bore", 1.1)
    for stem, datum, tip in arms:
        add(stem + "_bore", "cut", "circle", **datum, length=pick(5.6, 6.1),
            height=tip, at=vector(z=round(7.7 - tip/2, 3)), blend=0.65)
        # Relative to the barrel end, each ferrule ends at +2.7.
        socket = stem + "_socket"
        add(socket, "cut", "circle", **datum, length=pick(8.0, 8.6),
            height=8, at=vector(z=3.2), rim=0.55, edge="bottom")
        soften(socket, pick(0.65, 1.0))

    for side in ("left", "right"):
        add(side + "_pupil", "cut", "sphere", anchor=side + "_eye",
            length=6.3, at=vector(0, -5.1, 1.45), blend=1.15)
    # The mounting pattern bisects the gaps between neighbouring arms.
    b = 17.5
    for j, (x, y) in enumerate(((-b, -b), (b, -b), (b, b), (-b, b))):
        name = f"mount_{j+1}"
        add(name, "cut", "circle", anchor="foot", length=5.0, height=14, at=vector(x, y))
        soften(name, 0.65)
    return dict(pitch=pitch, features=features), casting


def dump(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def render(exe, stage, out, name, expected_euler):
    history = out / (name + ".json")
    dump(history, stage)
    mesh = out / (name + ".obj")
    with TemporaryDirectory(dir=out) as temp:
        results = {}
        for mode, dest in (("--mesh", Path(temp) / "raw.obj"), ("--refine", mesh)):
            proc = subprocess.run([exe, mode, history, dest], text=True, capture_output=True)
            if proc.returncode:
                raise RuntimeError(f"{name} {mode} failed: {proc.stderr.strip()}")
            # The native audit checks oriented edge pairing, nondegenerate
            # triangles, connected vertex fans and positive signed volume.
            report = re.search(
                r"(\d+) triangles.*volume: ([^,]+), area: ([^,]+), shells: (\d+), euler: (-?\d+)",
                proc.stdout,
            )
            if not report or int(report[4]) != 1 or int(report[5]) != expected_euler:
                raise ValueError(f"{name} topology differs from design: {proc.stdout.strip()}")
            results[mode] = dict(triangles=int(report[1]), volume_mm3=float(report[2]),
                                 area_mm2=float(report[3]), shells=int(report[4]), euler=int(report[5]))
        if results["--mesh"]["triangles"] != results["--refine"]["triangles"]:
            raise ValueError(f"{name} connectivity changed during refinement")
        print(f"{name}: {proc.stdout.strip()}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    history, stop = design(args.seed, pitch=1.0)
    cast = render(args.exe.resolve(), dict(history, stop=stop), out, "casting", 2)
    # The feed and eight sockets share one cavity. This gives eight handles,
    # plus the four mounting holes. A closed oriented shell has Euler 2-2g.
    final = render(args.exe.resolve(), history, out, "kraken", 2 - 2*(8+4))
    if final["--refine"]["volume_mm3"] >= cast["--refine"]["volume_mm3"]:
        raise ValueError("Cuts must reduce the volume of the casting")
    dump(out / "audit.json", dict(seed=args.seed, casting=cast, final=final))
    item = {
        "name": "Kraken manifold",
        "description": (
            "Eight angled hose sockets share one spherical chamber. The top inlet doubles "
            "as a hat. Look between the two low outlets for a pair of dimpled eyes."
        ),
        "parts": [{
            "name": "Ported casting", "obj": "kraken.obj", "color": "#ed873f",
            "explode": [0, 0, 0], "history": "kraken.json",
        }],
        "steps": [
            {"name": "Unbored casting", "obj": "casting.obj"},
            {"name": "Final", "obj": "kraken.obj"},
        ],
    }
    dump(out / "manifest.json", {"items": [item]})


if __name__ == "__main__":
    main()
