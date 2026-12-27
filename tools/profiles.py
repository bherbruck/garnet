"""Generate paired cuts and radial joins, then time reproducible Garnet CLI runs.

    python3 profiles.py examples --generate-only
    python3 profiles.py runs --exe ./garnet --seed 0 --count 8 --repeat 2 --resolve
    python3 profiles.py sweep --exe ./garnet --only radial --prefixes --repeat 2

All dimensions are in mm. The same seed produces identical tools for both cut
stocks. Prefixes preserve the full feature list and set stop to the number used.
Use a new or empty output folder. Batch mode records every attempt and retains
all artifacts. Exact byte agreement measures repeatability, not shape validity.
"""
import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import time
from pathlib import Path


def xyz(x=0, y=0, z=0):
    return dict(x=round(x, 9), y=round(y, 9), z=round(z, 9))


def feature(name, kind, op, length, width, height, *, at=None, axis=None, ref=None,
            amplitude=0, rim=0, blend=0, edge="both"):
    return dict(id=name, kind=kind, op=op, at=at or xyz(), axis=axis or xyz(z=1),
                ref=ref or xyz(x=1), length=length, width=width, height=height,
                amplitude=amplitude, rim=rim, blend=blend, chamfer=0,
                edge=edge, anchor="", face="center", profile="")


def frame(yaw, tilt, roll):
    """Orthogonal extrusion axis and longitudinal direction, angles in radians."""
    c, s = math.cos(yaw), math.sin(yaw)
    t, u = math.cos(tilt), math.sin(tilt)
    a, b = math.cos(roll), math.sin(roll)
    return xyz(-a*u*c - b*s, -a*u*s + b*c, a*t), xyz(t*c, t*s, u)


def cutters(seed, count):
    rng = random.Random(seed)
    phase = rng.uniform(-0.45, 0.45)
    tools = []
    for i in range(count):
        name = f"tool{i+1}"
        if i == 2:
            # An inclined through-bore connects the crossing lateral channels.
            tools.append(feature(name, "circle", "cut", 16, 16, 132,
                                 axis=xyz(0.21, -0.14, 1), blend=1.5))
            continue
        yaw = phase + i * 1.22 + rng.uniform(-0.14, 0.14)
        tilt = (1 if i % 2 == 0 else -1) * rng.uniform(0.19, 0.53)
        axis, ref = frame(yaw, tilt, rng.uniform(-0.7, 0.7))
        curved = i % 2 == 0
        tools.append(feature(name, "spline" if curved else "box", "cut",
                             138, rng.randint(9, 13), rng.randint(12, 17),
                             at=xyz(z=rng.randint(-4, 4)), axis=axis, ref=ref,
                             amplitude=rng.randint(27, 52) if curved else 0,
                             rim=1.4, blend=round(min(2.4, 0.8 + 0.35*i), 3)))
    return tools


def radial(seed, count):
    rng = random.Random(seed)
    phase = rng.uniform(-0.55, 0.55)
    parts = [feature("stock", "circle", "base", 47, 47, 11, rim=2)]
    for i in range(count):
        angle = phase + (i + rng.uniform(-0.13, 0.13)) * math.pi / count
        c, s = math.cos(angle), math.sin(angle)
        axis, ref = frame(angle, rng.uniform(-0.095, 0.095), rng.uniform(-0.13, 0.13))
        curved = i % 2 == 0
        offset = rng.uniform(-2, 2)
        t = i / max(1, count - 1)
        parts.append(feature(f"rib{i+1}", "spline" if curved else "box", "join",
                             rng.randint(69, 77), rng.randint(10, 14), rng.randint(11, 16),
                             at=xyz(offset*c, offset*s, 1 + 4*t), axis=axis, ref=ref,
                             amplitude=rng.choice([-1, 1])*rng.randint(13, 27) if curved else 0,
                             rim=round(0.8 + 1.6*t, 3), blend=round(0.8 + 2.2*t, 3)))
    parts.append(feature("boss", "circle", "join", 20, 20, 17, at=xyz(z=11),
                         rim=2, edge="top", blend=3.2))
    return parts


def scenes(seed, pitch=1.25, profiles=4):
    tools = cutters(seed, profiles)
    stocks = {"sphere": feature("stock", "sphere", "base", 76, 76, 76),
              "box": feature("stock", "box", "base", 72, 65, 55, rim=4)}
    for key, stock in stocks.items():
        yield key, dict(pitch=pitch, stop=0, features=[stock, *tools])
    # Reuse the exact cutters, in order, without any sphere or block.
    inverted = [dict(t, op="base" if i == 0 else "join", blend=0 if i == 0 else t["blend"])
                for i,t in enumerate(tools)]
    yield "inverse", dict(pitch=pitch, stop=0, features=inverted)
    yield "radial", dict(pitch=pitch, stop=0, features=radial(seed, profiles))


def save(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(obj, file, indent=2, allow_nan=False)
        file.write("\n")


def check_output(path, phase):
    digest = hashlib.sha256()
    vertices = faces = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            digest.update(chunk)
        f.seek(0)
        if phase == "mesh":
            for line in f:
                if line.startswith(b"v "):
                    vertices += 1
                elif line.startswith(b"f "):
                    faces += 1
            if not vertices or not faces:
                raise ValueError("empty OBJ geometry")
        elif not isinstance(json.load(f), (dict, list)):
            raise ValueError("expected a JSON object or array")
    return digest.hexdigest(), vertices, faces


def invoke(args, phase, src, dest):
    started = time.perf_counter()
    status, code, info = "ok", "", ""
    try:
        result = subprocess.run([args.exe, "--" + phase, src, dest],
                                capture_output=True, timeout=args.timeout)
        code = result.returncode
        if code:
            status = "process_error"
        info = (result.stdout + b"\n" + result.stderr).decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        info = ((exc.stdout or b"") + b"\n" + (exc.stderr or b"")).decode("utf-8", "replace").strip()
    except OSError as exc:
        status, info = "launch_error", str(exc)
    elapsed = time.perf_counter() - started
    digest = vertices = faces = ""
    if status == "ok":
        try:
            digest, vertices, faces = check_output(dest, phase)
        except (OSError, ValueError) as exc:
            status, info = "output_error", f"{info} {exc}".strip()
    return dict(status=status, exit_code=code, seconds=f"{elapsed:.6f}",
                sha256=digest, vertices=vertices, faces=faces, diagnostics=info)


def run(args):
    attempts = failures = 0
    phases = ["resolve", "mesh"] if args.resolve else ["mesh"]
    columns = "seed case pitch stop features phase repeat status exit_code seconds stable sha256 vertices faces input output diagnostics"
    with (args.folder / "runs.csv").open("x", encoding="utf-8", newline="") as log:
        writer = csv.DictWriter(log, fieldnames=columns.split())
        writer.writeheader()
        for seed in range(args.seed, args.seed + args.count):
            root = args.folder / f"seed-{seed}"
            root.mkdir()
            for name, scene in scenes(seed, args.pitch, args.profiles):
                if args.only and name not in args.only:
                    continue
                n = len(scene["features"])
                stops = [*range(1, n), 0] if args.prefixes else [0]
                for stop in stops:
                    stem = f"{name}-{stop or n:02d}"
                    src = root / (stem + ".json")
                    save(src, dict(scene, stop=stop))
                    for phase in phases:
                        first = None
                        suffix = "obj" if phase == "mesh" else "json"
                        for rep in range(1, args.repeat + 1):
                            dest = root / f"{stem}-{phase}-{rep}.{suffix}"
                            result = invoke(args, phase, src, dest)
                            ok = result["status"] == "ok"
                            stable = "unmeasured"
                            if rep == 1 and ok:
                                first = result["sha256"]
                            elif first and ok:
                                stable = "yes" if result["sha256"] == first else "no"
                            writer.writerow(dict(seed=seed, case=name, pitch=args.pitch, stop=stop,
                                                 features=stop or n, phase=phase, repeat=rep,
                                                 stable=stable, input=src.relative_to(args.folder),
                                                 output=dest.relative_to(args.folder), **result))
                            log.flush()
                            attempts += 1
                            failures += int(not ok or stable == "no")
                            print(f"{seed} {stem} {phase} #{rep} {result['status']} "
                                  f"{result['seconds']}s stable={stable} {result['diagnostics']}", flush=True)
    print(f"{attempts} attempts, {failures} errors or mismatches. See {args.folder / 'runs.csv'}")
    return int(failures > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("./garnet"))
    parser.add_argument("--generate-only", action="store_true", help="write four demos for the starting seed")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=1, help="consecutive seeds")
    parser.add_argument("--pitch", type=float, default=1.25)
    parser.add_argument("--profiles", type=int, default=4, help="number of cutters and radial ribs")
    parser.add_argument("--repeat", type=int, default=2, help="planned runs per case and phase")
    parser.add_argument("--timeout", type=float, default=90, help="seconds per CLI process")
    parser.add_argument("--resolve", action="store_true", help="also time --resolve independently")
    parser.add_argument("--only", nargs="+", choices=["sphere", "box", "radial", "inverse"])
    parser.add_argument("--prefixes", action="store_true", help="evaluate every feature prefix before the full scene")
    args = parser.parse_args()
    if args.count < 1 or args.repeat < 1 or args.profiles < 1 or args.seed < 0:
        parser.error("use positive counts and a nonnegative seed")
    if not all(math.isfinite(x) and x > 0 for x in (args.timeout, args.pitch)):
        parser.error("timeout and pitch must be finite and positive")
    if args.generate_only and (args.count != 1 or args.only or args.prefixes or args.resolve):
        parser.error("--generate-only produces four demos for one seed. Omit batch options")
    args.exe = args.exe.resolve()
    if not args.generate_only and not args.exe.is_file():
        parser.error(f"missing CLI {args.exe}")
    args.folder.mkdir(parents=True, exist_ok=True)
    if any(args.folder.iterdir()):
        parser.error("choose a new or empty output folder")
    if args.generate_only:
        for name, scene in scenes(args.seed, args.pitch, args.profiles):
            path = args.folder / (name + ".json")
            save(path, scene)
            print(f"{path} seed={args.seed} features={len(scene['features'])}")
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())


