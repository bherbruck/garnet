"""Exercise every ordered pair of fixed loft profiles. Run from the Garnet root.

    python -B tools/matrix.py
    python -B tools/matrix.py --case custom rounded-s > one.json

Windows uses one WSL worker for the Blood CLI. STEP construction and readback
run serially in the host Python process with cadquery-ocp 8.0.1.1.0.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
EXE = "./bin/garnet-linux-x86_64"
INPUT = dict(neck=12, height=54, collar=12, id="adapter", kind="loft", op="base")
PITCH = 1.0


def custom():
    # A closed asymmetric loop with one span of each degree from 1 to 5.
    a, b, c, d, e = (-14, -11), (9, -15), (22, 3), (4, 17), (-20, 6)
    runs = [
        [a, (-10, -14, 0.95), (-5, -15, 1.1), (1, -16, 1.05), (5, -16, 0.9), b],
        [b, (17, -14, 1.15), (23, -6, 0.8), c],
        [c, (20, 13, 0.85), d],
        [d, (-2, 18, 1.2), (-10, 17, 0.95), (-17, 12, 0.85), e],
        [e, a],
    ]
    def point(x, y, w=1.0):
        return dict(x=x, y=y, w=w)
    return dict(kind="custom", spans=[dict(points=[point(*p) for p in run]) for run in runs])


PROFILES = {
    "circle": dict(kind="circle", radius=18),
    "ellipse": dict(kind="ellipse", length=46, width=30),
    "box": dict(kind="box", length=44, width=30),
    "rounded": dict(kind="rounded", length=48, width=32, radius=6),
    "spline": dict(kind="spline", length=52, width=25, amplitude=16),
    "organic": dict(kind="organic", length=45, width=37, lobes=0.11, skew=0.04, square=-0.03),
    "custom": custom(),
    "rounded-s": dict(kind="spline", length=52, width=25, amplitude=16, radius=3),
}


def section(label, upper):
    profile = dict(PROFILES[label], seam=0)
    if upper:
        profile.update(dx=4, dy=-3)
        for key in ("radius", "width", "length", "amplitude"):
            if key in profile:
                profile[key] *= 0.8
        if "spans" in profile:
            profile["spans"] = [
                dict(points=[dict(p, x=p["x"]*0.8, y=p["y"]*0.8) for p in span["points"]])
                for span in profile["spans"]
            ]
    return profile


def history(a, b):
    return dict(pitch=PITCH, features=[dict(INPUT, lower=section(a, False), upper=section(b, True))])


def encoded(doc):
    return (json.dumps(doc, indent=2, allow_nan=False) + "\n").encode()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pairs():
    return itertools.product(PROFILES, repeat=2)


def run_cli(folder):
    # No OCP import in this worker. Use paths relative to the checkout on both OSes.
    for a, b in pairs():
        case = folder / f"{a}_{b}"
        src = case / "input.json"
        phases = {}
        for phase, dest in (("mesh", "mesh.obj"), ("resolve", "plan.json")):
            started = time.perf_counter()
            try:
                result = subprocess.run([EXE, "--" + phase, src, case / dest],
                                        capture_output=True, text=True, timeout=60)
                status = dict(exit=result.returncode)
                if result.stderr.strip():
                    status["stderr"] = result.stderr.strip()
                if result.stdout.strip():
                    status["stdout"] = result.stdout.strip()
            except (OSError, subprocess.TimeoutExpired) as exc:
                status = dict(exit=None, error=str(exc))
            status["seconds"] = round(time.perf_counter() - started, 6)
            phases[phase] = status
        (case / "cli.json").write_bytes(encoded(phases))


def mesh_info(path):
    """Audit the OBJ independently of the Blood mesh diagnostics."""
    points = []
    edges = set()
    faces = 0
    volume6 = 0.
    for line in path.read_text(encoding="ascii").splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "v" and len(parts) == 4:
            xyz = tuple(map(float, parts[1:]))
            if not all(map(math.isfinite, xyz)):
                raise ValueError("nonfinite vertex")
            points.append(xyz)
            continue
        if parts[0] != "f" or len(parts) != 4:
            raise ValueError("expected indexed triangles")
        a, b, c = [int(x)-1 for x in parts[1:]]
        if len({a,b,c}) != 3 or min(a,b,c) < 0 or max(a,b,c) >= len(points):
            raise ValueError("degenerate or invalid face indices")
        for edge in ((a,b),(b,c),(c,a)):
            if edge in edges:
                raise ValueError("duplicate directed edge")
            edges.add(edge)
        x,y,z = points[a]
        u,v,w = points[b]
        r,s,t = points[c]
        volume6 += x*(v*t-w*s) + y*(w*r-u*t) + z*(u*s-v*r)
        faces += 1
    if not all((v,u) in edges for u,v in edges):
        raise ValueError("open mesh")
    chi = len(points) - len(edges)//2 + faces
    if chi != 2 or not math.isfinite(volume6) or volume6 <= 0:
        raise ValueError(f"Euler characteristic {chi}, signed volume {volume6/6}")
    return dict(vertices=len(points), triangles=faces, euler=chi, volume_mm3=volume6/6)


def measure(result, name, action):
    start = time.perf_counter()
    try:
        result[name] = dict(passed=True, **action())
    except Exception as exc:
        result[name] = dict(passed=False, error=f"{type(exc).__name__}: {exc}")
    result[name]["seconds"] = round(time.perf_counter() - start, 6)


def inspect(case, a, b):
    import loft_cad
    import brep
    cli = json.loads((case / "cli.json").read_bytes())
    row = dict(lower=a, upper=b, input_sha256=digest(case / "input.json"), cli=cli)
    obj = case / "mesh.obj"
    src = case / "plan.json"
    for name, path in (("mesh","mesh.obj"), ("resolve","plan.json")):
        if cli[name]["exit"] != 0 or not (case / path).is_file():
            row[name] = dict(passed=False, error=cli[name].get("stderr") or
                             cli[name].get("error") or f"exit {cli[name]['exit']}, check output")
    if "mesh" not in row:
        measure(row, "mesh", lambda: dict(sha256=digest(obj), **mesh_info(obj)))
    if "resolve" not in row:
        def resolve():
            nonlocal plan
            plan = json.loads(src.read_bytes())
            patches = plan["patches"]
            if not patches or len(patches) % 3:
                raise ValueError("incorrect patch count")
            return dict(sha256=digest(src), spans=len(patches)//3,
                        degree_u=len(patches[0]["rows"][0])-1)
        plan = None
        measure(row, "resolve", resolve)
    if row["resolve"]["passed"]:
        def construct():
            nonlocal solid
            solid = loft_cad.build(plan)
            return dict(seams=loft_cad.seam_report(plan))
        solid = None
        measure(row, "build", construct)
        if row["build"]["passed"]:
            measure(row, "step", lambda: brep.export(solid, case / "solid.step"))
    if row.get("step", {}).get("passed") and row["mesh"]["passed"]:
        row["mesh_volume_relative_error"] = abs(
            row["mesh"]["volume_mm3"] / row["step"]["step"]["volume_mm3"] - 1.0)
    row["passed"] = all(row.get(key, {}).get("passed") for key in ("mesh", "resolve", "build", "step"))
    return row

def markdown(report):
    rows = report["results"]
    by_pair = {(r["lower"], r["upper"]): r for r in rows}
    core = [r for r in rows if "rounded-s" not in (r["lower"], r["upper"])]
    stages = ("mesh", "resolve", "build", "step")
    passed = lambda group: sum(r["passed"] for r in group)
    lines = [
        "# Loft profile pair matrix",
        "",
        f"**{passed(core)}/49 ordered pairs** passed for the seven profile kinds. "
        f"With the filleted S variant included, **{passed(rows)}/64** passed.",
        "",
        "Rows give the lower section and columns give the upper section. A number means the pair passed "
        "all four checks and shows the number of matched spans in one ring. Text names the first failed check.",
        "",
        "| Lower / upper | " + " | ".join(PROFILES) + " |",
        "| ---- |" + " ---: |"*len(PROFILES),
    ]
    for a in PROFILES:
        cells = []
        for b in PROFILES:
            row = by_pair[a,b]
            cells.append(str(row["resolve"]["spans"]) if row["passed"] else
                         next(k for k in stages if not row.get(k, {}).get("passed")))
        lines.append(f"| {a} | " + " | ".join(cells) + " |")
    lines += ["", "## Checks", "", "| Stage | Attempted | Passed |", "| --- | ---: | ---: |"]
    for key in stages:
        runs = [r[key] for r in rows if key in r]
        lines.append(f"| {key} | {len(runs)} | {sum(r['passed'] for r in runs)} |")
    lines += [
        "",
        "Each input was sent separately to Blood’s `--mesh` and `--resolve` commands. A Python check "
        "on the OBJ requires finite vertices, valid indices, one opposite mate per directed edge, "
        "Euler characteristic two and positive signed volume. The resolved plan supplies the rational "
        "patches to `loft_cad.build`. Open CASCADE samples 17 points per side seam, checks closure, "
        "sews the patches with planar caps and validates the solid. A new STEP reader in the same library "
        "checks the exported body. Area and volume must each agree with the original within relative "
        "tolerance 1e-6 or absolute tolerance 1e-7 in squared or cubed millimetres.",
        "",
    ]
    if passed(rows):
        complete = [r for r in rows if r["passed"]]
        worst = max(complete, key=lambda r: r["mesh_volume_relative_error"])
        lines += [
            f"The largest preview-to-STEP volume difference among passing pairs was "
            f"**{worst['mesh_volume_relative_error']:.4%}** for {worst['lower']} to {worst['upper']}. "
            "The preview is tessellated. This difference is diagnostic and has no pass threshold.",
            "",
            "| Maximum across passing pairs | Value |",
            "| --- | ---: |",
        ]
        for field, label in (("gap_mm", "Axial gap (mm)"), ("angle_rad", "Axial normal angle (rad)"),
                             ("curvature_jump_per_mm", "Axial curvature component jump (1/mm)")):
            maximum = max(r["build"]["seams"]["axial"][field] for r in complete)
            lines.append(f"| {label} | {maximum:.4g} |")
        for prop, label in (("volume_mm3", "volume"), ("area_mm2", "area")):
            maximum = max(abs(r["step"]["step"][prop]/r["step"]["built"][prop]-1) for r in complete)
            lines.append(f"| Relative STEP {label} change | {maximum:.4g} |")
        lines.append("")
    if passed(rows) < len(rows):
        lines += ["## Failures", ""]
        for r in rows:
            for key in stages:
                if key in r and not r[key]["passed"]:
                    reason = " ".join(r[key]["error"].split())
                    lines.append(f"- {r['lower']} to {r['upper']} failed at {key}. {reason}")
        lines.append("")
    lines += [
        "## Scope and reproduction",
        "",
        "Each family has one fixed outline. The upper section scales it by 0.8 and translates it "
        "by (4, −3) mm. All seams start at span zero. The inlet and outlet each measure 12 mm, "
        "the blend measures 54 mm and the preview pitch is 1 mm. The custom loop uses five spans "
        "of degrees 5, 3, 2, 4 and 1 with unequal rational weights. The rounded S adds 3 mm tangent "
        "fillets to the lower S outline. The upper version scales those radii as well.",
        "",
        "The checks permit sharp angular seams and cap edges. Sampling can miss intersections or "
        "singularities between samples. The matrix covers these specific dimensions and seam choices. "
        "STEP readback uses the same Open CASCADE installation that wrote the file.",
        "",
        "From the project root, use Python with `cadquery-ocp==8.0.1.1.0` and the Linux Garnet binary. "
        "Windows also requires WSL with Python 3. The first command rewrites this page and the "
        "[per-pair report](checks/pairs.json). The second prints one editable input.",
        "",
        "```sh",
        "python -B tools/matrix.py",
        "python -B tools/matrix.py --case custom rounded-s",
        "```",
        "",
        "The report includes source and executable fingerprints, profile parameters, SHA-256 digests of "
        "each input, mesh and plan, measured seam errors, STEP readback properties and diagnostics. "
        "Timings include file access and are single observations. The two CLI times are in each "
        "`cli` object. The separate mesh and resolve times measure Python output checks.",
        "",
    ]
    return "\n".join(lines)


def exercise():
    import OCP
    from OCP.Message import Message, Message_Warning
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Warning)
    rows = []
    files = [EXE, "tools/matrix.py", "tools/loft_cad.py", "tools/brep.py"]
    report = dict(python=platform.python_version(), os=platform.system(), ocp=OCP.__version__,
                  sha256={name: digest(Path(name)) for name in files},
                  pitch=PITCH, feature=INPUT, lower={k: section(k, False) for k in PROFILES},
                  upper={k: section(k, True) for k in PROFILES}, results=rows)
    cache = ROOT / ".blood"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        folder = Path(tmp).relative_to(ROOT)
        for a, b in pairs():
            case = folder / f"{a}_{b}"
            case.mkdir()
            (case / "input.json").write_bytes(encoded(history(a,b)))
        print("Running mesh and resolve for every pair", flush=True)
        if os.name == "nt":
            subprocess.run(["wsl.exe", "--exec", "python3", "-B", "tools/matrix.py",
                            "--worker", folder.as_posix()], check=True)
        else:
            run_cli(folder)
        for a,b in pairs():
            row = inspect(folder / f"{a}_{b}", a, b)
            print(a, b, "pass" if row["passed"] else "FAIL", flush=True)
            rows.append(row)
    if report["sha256"] != {name: digest(Path(name)) for name in files}:
        raise RuntimeError("Tool or executable changed during the run")
    report["passes"] = sum(r["passed"] for r in rows)
    Path("docs/checks").mkdir(parents=True, exist_ok=True)
    Path("docs/checks/pairs.json").write_bytes(encoded(report))
    Path("docs/matrix.md").write_bytes(markdown(report).encode())
    print(f"{report['passes']}/{len(rows)} passed")
    return int(report["passes"] != len(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--case", nargs=2, choices=PROFILES, help="print one input and exit")
    options.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.case:
        sys.stdout.buffer.write(encoded(history(*args.case)))
        return 0
    if args.worker:
        if args.worker.resolve().parent != ROOT / ".blood":
            parser.error("worker folder must be a direct child of .blood")
        run_cli(args.worker)
        return 0
    return exercise()


if __name__ == "__main__":
    sys.exit(main())

