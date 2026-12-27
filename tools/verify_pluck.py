"""Check 13 selected STEP contours against the mass of their new extrusions.

Run from the repository root using Python with cadquery-ocp 8.0.1.1.0.
    python -B tools/verify_pluck.py > report.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Message import Message, Message_Warning
from OCP.STEPControl import STEPControl_Reader

import brep
import pluck

CASES = [
    ("s-curve", "top", 0), ("trefoil", "bottom", 0), ("trefoil", "top", 0),
    ("trefoil", "bottom", 1), ("bloom", "top", 0), ("rounded-s", "top", 0),
    ("chain", "1", 0), ("flower", "7", 0), ("flare", "top", 0),
    ("ribbon", "top", 0), ("chain", "4", 0), ("crown", "top", 0), ("trefoil", "top", 1),
]
HEIGHT = 10.
PITCH = 0.85


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(row, args, folder):
    source = args.models / (row["name"] + ".step")
    row["source_sha256"] = digest(source)
    item = pluck.choose(pluck.planes(source), row["selector"])
    _, history, info = pluck.extract(item, row["loop"], HEIGHT, PITCH)
    row.update(info)
    src = folder / "input.json"
    src.write_bytes(pluck.encode(history).encode())
    row["input_sha256"] = digest(src)
    cli = ["wsl.exe", "--exec"] if os.name == "nt" else []
    for command, dest in (("--mesh", folder/"mesh.obj"), ("--resolve", folder/"plan.json")):
        p = subprocess.run([*cli, args.exe, command, src.as_posix(), dest.as_posix()],
                           capture_output=True, text=True, timeout=60)
        pluck.require(p.returncode == 0 and dest.stat().st_size > 0,
                      f"{command} exit {p.returncode}: {p.stdout} {p.stderr}")
        row[command[2:]] = dict(sha256=digest(dest), log=(p.stdout + p.stderr).strip())
    solid = brep.build(json.loads((folder / "plan.json").read_bytes()))
    step = folder / "roundtrip.step"
    row["export"] = brep.export(solid, step)
    reader = STEPControl_Reader()
    pluck.require(reader.ReadFile(str(step)) == IFSelect_RetDone and reader.TransferRoots() == 1,
                  "STEP reread failed")
    props = GProp_GProps()
    # Ordinary OCCT volume integration can miss several parts per million on
    # these curved caps. Retain its result alongside the Gauss-Kronrod value.
    err = BRepGProp.VolumePropertiesGK_s(reader.OneShape(), props, 1e-10, True, True)
    expected = HEIGHT * info["loop_area_mm2"]
    row["reference_mm3"] = expected
    row["ordinary_relative_error"] = abs(row["export"]["step"]["volume_mm3"]/expected - 1)
    row["gk_mm3"] = props.Mass()
    row["gk_estimated_relative_error"] = err
    row["gk_relative_error"] = abs(props.Mass()/expected - 1)
    pluck.require(0 <= err <= 1e-6 and row["gk_relative_error"] <= 1e-6,
                  "volume differs from the source loop area times height or integration failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", default="./bin/garnet-linux-x86_64")
    parser.add_argument("--models", type=Path, default=Path("examples/models"))
    args = parser.parse_args()
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Warning)
    rows = []
    cache = Path(".blood")
    cache.mkdir(exist_ok=True)
    for name, selector, loop in CASES:
        row = dict(name=name, selector=selector, loop=loop)
        with tempfile.TemporaryDirectory(dir=cache.resolve()) as tmp:
            try:
                check(row, args, Path(tmp).relative_to(Path.cwd()))
                row["passed"] = True
            except Exception as exc:
                row.update(passed=False, error=str(exc))
        rows.append(row)
    passed = sum(item["passed"] for item in rows)
    print(pluck.encode(dict(exe_sha256=digest(Path(args.exe)), height_mm=HEIGHT, pitch_mm=PITCH,
                            passed=passed, results=rows)), end="")
    return int(passed != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())

