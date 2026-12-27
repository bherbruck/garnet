"""Build a seven-claw impeller from individually machined tilted blades.

Change the seed to vary rake, sweep, drill diameters and edge finishing.
The blades share a single curve and the same machining settings to preserve
rotational symmetry before keying. All lengths in mm. Rebuild either stage
with garnet --refine HISTORY.json OUTPUT.obj.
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

    def add(name, op, kind=None, **params):
        if kind:
            params["kind"] = kind
        features.append(dict(id=name, op=op, **params))

    add("hub", "base", "circle", length=35, height=14, at=vector(z=11), rim=1.5)
    add("seat", "join", "circle", length=24, height=6, at=vector(z=3), rim=1, bevel=1)
    add("crown", "join", "circle", length=23, height=7, at=vector(z=20), rim=1.35, blend=1)

    rake = math.radians(pick(13, 19))
    hook = pick(15, 18)
    radius = pick(1.0, 1.4)
    eye = pick(4.8, 5.4)
    vent = pick(4.5, 5.1)
    weld = pick(1.15, 1.65)
    # Draw in radial and tangential coordinates about the wheel axis,
    # then move to the blade datum at radius 26.
    def span(*points):
        return {"points": [dict(x=x-26, y=y) for x, y in points]}

    outline = [
        span((10, -4), (21, -7), (33, -7), (39, -2)),
        span((39, -2), (45, 3), (43, 12), (36, hook)),
        span((36, hook), (35, hook+0.5), (34.9, hook-1)),
        span((34.9, hook-1), (34, 4), (30, 3), (20, 4)),
        span((20, 4), (10, 4)),
        span((10, 4), (10, -4)),
    ]
    blades = []
    for i in range(7):
        a = i*math.tau/7
        c, s = math.cos(a), math.sin(a)
        blade = f"claw_{i+1}"
        plane = blade + "_outline"
        profile = dict(profile="claw_1_outline") if i else dict(kind="custom", spans=outline)
        add(plane, "sketch", **profile, at=vector(26*c, 26*s, 11), ref=vector(c, s),
            axis=vector(s*math.sin(rake), -c*math.sin(rake), math.cos(rake)))
        add(blade + "_module", "begin")
        add(blade, "extrude", mode="base", sketch=plane, height=4, back=4, rim=radius)
        # The notch crosses the hub wall, but cuts only this module.
        add(blade + "_relief", "cut", "circle", anchor=blade, at=vector(-9.7, -6),
            length=7, height=20, blend=0.65)
        add(blade + "_boss", "join", "circle", anchor=blade, at=vector(10, 4, 4.7),
            length=10.8, height=4, rim=1.1, blend=0.8)
        add(blade + "_eye", "cut", "circle", anchor=blade, at=vector(10, 4, 1),
            length=eye, height=19, bevel=0.85)
        add(blade + "_weld", "combine", mode="join", blend=weld)
        blades.append(blade)

    blank = len(features)
    add("shaft", "cut", "circle", anchor="hub", length=11.2, height=36)
    add("shaft_round", "finish", "seam", anchor="shaft", blend=1.1)
    add("key", "cut", "box", anchor="hub", length=6, width=4, height=36,
        at=vector(5, 0), bevel=0.6)
    lip = pick(0.8, 1.1)
    for blade in blades:
        hole = blade + "_vent"
        add(hole, "cut", "circle", anchor=blade, at=vector(-2.5, -1), length=vent, height=20)
        add(hole + "_lip", "finish", "seam", anchor=hole, blend=lip)
    return dict(pitch=pitch, features=features), blank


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
    history, stop = design(args.seed, pitch=0.75)
    steps = []
    for name, label, count in [("crown", "Turn hub", 0), ("claw_1_weld", "Weld first blade", 1),
                                ("claw_4_weld", "Attach three more blades", 4)]:
        end = next(i+1 for i, feature in enumerate(history["features"]) if feature["id"] == name)
        render(args.exe.resolve(), dict(history, stop=end), out, name, 2 - 2*count)
        steps.append(dict(name=label, obj=name+".obj", history=name+".json"))
    # Seven open eyelets, followed by seven vents and one keyed bore.
    blank = render(args.exe.resolve(), dict(history, stop=stop), out, "blank", 2 - 2*7)
    final = render(args.exe.resolve(), history, out, "impeller", 2 - 2*15)
    if final["--refine"]["volume_mm3"] >= blank["--refine"]["volume_mm3"]:
        raise ValueError("Cuts must reduce the volume of the blank")
    dump(out / "audit.json", dict(seed=args.seed, blank=blank, final=final))
    item = {
        "name": "Riptide impeller",
        "description": (
            "Seven hooked blades tilt like the teeth of a saw. Each gets a root notch "
            "and a raised eyelet before welding. A keyed bore and seven round-lipped "
            "vents pierce the finished wheel."
        ),
        "parts": [{
            "name": "Star wheel", "obj": "impeller.obj", "color": "#12acaa",
            "explode": [0, 0, 0], "history": "impeller.json",
        }],
        "steps": steps + [
            {"name": "Fused blank", "obj": "blank.obj"},
            {"name": "Final", "obj": "impeller.obj"},
        ],
    }
    dump(out / "manifest.json", {"items": [item]})


if __name__ == "__main__":
    main()
