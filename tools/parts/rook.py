"""A canted intake, built in order with reusable construction planes."""
import argparse
import json
import math
import random
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def v(x=0, y=0, z=0):
    return dict(x=x, y=y, z=z)


def design(seed, pitch=.82):
    rng = random.Random(seed)
    h, d = rng.randint(24, 27), rng.randint(15, 17)
    neck, rise = rng.randint(7, 11), rng.randint(17, 23)
    angle = rng.uniform(-.32, .32)
    profile = rng.choice(["ellipse", "spline", "rounded", "box"])
    outlet = dict(kind=profile, length=rng.randint(27, 33), width=rng.randint(18, 21))
    if profile == "rounded":
        outlet.update(radius=4)
    if profile == "spline":
        outlet.update(amplitude=rng.choice([-6, 6]), radius=3)
    features, frames = [], []

    def add(op, name, **params):
        features.append(dict(id=name, op=op, **params))

    def frame(label, holes=0):
        frames.append((label, len(features), 2 - 2 * holes))

    def finish(owner, kind, amount, **kw):
        field = "blend" if kind == "seam" else kind
        add("finish", owner+"-"+kind, anchor=owner, kind=kind, **{field: amount}, **kw)

    add("sketch", "footprint", kind="box", length=72, width=52)
    add("extrude", "plinth", sketch="footprint", height=h)
    frame("Extrude base")
    finish("plinth", "rim", 4, edge="bottom")
    frame("Round lower rim")
    finish("plinth", "chamfer", d)
    frame("Cut the incline")
    add("sketch", "socket", anchor="plinth", face="chamfer", kind="circle", length=17)
    add("extrude", "neck", sketch="socket", height=neck, back=4)
    finish("neck", "seam", 2)
    frame("Grow angled socket")
    add("sketch", "throat", anchor="neck", face="top", profile="socket", profile_scale=.84)
    add("sketch", "mouth", anchor="throat", at=v(z=rise), section=outlet,
        ref=v(math.cos(angle), math.sin(angle)))
    add("loft", "flare", sketch="throat", to="mouth")
    frame("Loft to rotated mouth")
    add("sketch", "lip-outline", anchor="flare", face="top", profile="flare", profile_scale=1.16)
    add("extrude", "lip", sketch="lip-outline", height=3.5, back=1)
    finish("lip", "rim", 1.4)
    frame("Reuse outlet for lip")

    # Only the small module is hollowed. A long local cutter passes through
    # the parent volume without drilling it. The combined socket has a floor.
    add("begin", "cartridge")
    add("sketch", "pedestal", anchor="plinth", face="top", at=v(-10),
        section=dict(kind="rounded", length=29, width=28, radius=7))
    add("extrude", "pad", sketch="pedestal", height=5, back=4)
    finish("pad", "rim", 1.8, edge="top")
    add("sketch", "ring", anchor="pad", face="top", kind="circle", length=21)
    add("extrude", "tower", sketch="ring", height=rng.randint(9, 13), back=3)
    finish("tower", "rim", 2, edge="top")
    finish("tower", "bevel", 1.6)
    add("sketch", "seat", anchor="tower", face="top", kind="circle", length=12)
    add("extrude", "recess", mode="cut", sketch="seat", back=60, height=4)
    finish("recess", "seam", 1.5)
    add("combine", "weld", mode="join")
    frame("Join pre-bored tower")
    finish("weld", rng.choice(["seam", "bevel"]), 2.5)
    frame("Finish joint")
    add("sketch", "inlet", anchor="lip", face="top", kind="circle", length=8)
    add("extrude", "airway", mode="cut", sketch="inlet", back=90, height=4)
    finish("airway", "seam", 1.7)
    frame("Through-drill intake", 1)
    positions = [(x, y) for x in [-27, 11] for y in [-18, 18]]
    rng.shuffle(positions)
    for i, (x, y) in enumerate(positions):
        name = f"bolt-{i+1}"
        add("sketch", name+"-center", anchor="plinth", face="top", at=v(x, y),
            **(dict(profile="bolt-1-center") if i else dict(kind="circle", length=rng.choice([6, 7]))))
        add("extrude", name, mode="cut", sketch=name+"-center", back=h+5, height=5)
    frame("Drill four mounts", 5)
    for i in range(4):
        finish(f"bolt-{i+1}", "seam" if i % 2 == 0 else "bevel", 1.6)
    frame("Fillet and bevel holes", 5)

    # Probe the material independently of surface extraction. The planes of
    # the axial bore meet z=0 at x=36-h regardless of chamfer depth.
    air = [v(36-h+z, 0, z) for z in range(0, h+int((neck+rise+3.5)/math.sqrt(2)-d/2)+1)]
    air += [v(x, y, z) for x, y in positions for z in range(h+1)]
    air += [v(-10, 0, h+4)]
    stock = [v(-10, 0, h-4), v(-2, 0, h+8), v(36-h+9, 6, 9)]
    stock += [v(x+5, y, h/2) for x, y in positions]
    return dict(pitch=pitch, features=features, probes=air+stock), frames, len(air)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2)+"\n", encoding="utf8")


def run(exe, mode, src, target):
    p = subprocess.run([exe, mode, src, target], text=True, capture_output=True)
    if p.returncode:
        raise ValueError(f"{src.name} {mode} {p.stderr.strip()}")
    return p.stdout


def check(exe, history, frames, n_air, out, snapshots=True):
    src = out / "rook.json"
    dump(src, history)
    run(exe, "--probe", src, out / "field.json")
    values = json.loads((out / "field.json").read_text())
    if len(values) != len(history["probes"]) or min(values[:n_air]) <= 0 or max(values[n_air:]) >= 0:
        raise ValueError("Missing passage, mounting wall or floor below the local recess")
    steps, volumes = [], []
    for label, stop, euler in (frames if snapshots else frames[-1:]):
        final = stop == len(history["features"])
        name = "rook" if final else f"step-{stop:02d}"
        source = out / (name+".json")
        if not final:
            dump(source, dict(history, stop=stop, probes=[]))
        result = run(exe, "--refine" if snapshots else "--mesh", source, out / (name+".obj"))
        metrics = re.search(r"volume: ([^,]+), area: ([^,]+), shells: (\d+), euler: (-?\d+)", result)
        if not metrics or int(metrics[3]) != 1 or int(metrics[4]) != euler:
            raise ValueError(f"{label}, expected Euler {euler}, got {result}")
        volumes.append(float(metrics[1]))
        steps.append(dict(name=label, obj=name+".obj", history=source.name))
    if snapshots:
        for i, sign in enumerate([-1, -1, 1, 1, 1, 1, 1, -1, -1, -1]):
            if (volumes[i+1]-volumes[i])*sign <= 0:
                raise ValueError(f"Material change at {frames[i+1][0]}: {volumes}")
    dump(out/"checks.json", dict(empty=n_air, solid=len(values)-n_air, volumes_mm3=volumes))
    return steps


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--stress", type=int, default=0, help="Test N consecutive seeds instead of producing snapshots")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.stress:
        for seed in range(args.seed, args.seed+args.stress):
            with TemporaryDirectory(dir=args.out) as tmp:
                try:
                    check(args.exe, *design(seed), Path(tmp), False)
                except ValueError as error:
                    raise ValueError(f"seed {seed}: {error}") from error
        print(f"Checked {args.stress} intake histories")
        return
    steps = check(args.exe, *design(args.seed), args.out)
    item = dict(name="Rook intake", camera=[-48, 34],
                description="A loft grows from the sloped face. A pre-bored tower joins the base before the five through holes are drilled and finished.",
                parts=[dict(name="Intake block", obj="rook.obj", history="rook.json", color="#cc4355")], steps=steps)
    dump(args.out/"manifest.json", dict(items=[item]))


if __name__ == "__main__":
    main()
