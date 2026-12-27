"""Replay the pinned CADFS and NIST selections through Garnet. Run on Linux or WSL.

For Windows OCP use --verify-only from Windows after the WSL phase.
"""
import argparse
import math
from pathlib import Path
import re
import subprocess

# ID -> (reachable faces, expected volume, expected area) or diagnostic substring.
# See docs/cadfs.md for authors, CC BY 4.0 attribution and reference values.
targets = {
    "00569562": (6, 294967.152, 98709.48),
    "00562457": (6, 35000, 19060),
    "00569698": (6, 346500, 37200),
    "00565554": (14, 2280, 2174),
    "00568947": (11, 802966.136, 60645.04),
    "00565798": (6, "outside"),
    "00567694": (6, "off micrometre grid"),
    "00560320": (7, "off micrometre grid"),
    "00565234": (8, "CYLINDRICAL_SURFACE"),
    "00563641": (334, "off micrometre grid"),
    "nist_ftc_07_asme1_rd": (269, "conversion unit"),
    "nist_ftc_07_asme1_ap242-e2": (304, "conversion unit"),
    "nist_stc_07_asme1_ap242-e3": (304, "conversion unit"),
}

def validate(condition, message):
    if not condition:
        raise RuntimeError(message)

def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)

def transfer(exe, source, output, expected):
    info = run(exe, "--inspect", source)
    validate(info.returncode == 0 and f"faces: {expected[0]}," in info.stdout, info.stderr or info.stdout)
    validate(not output.exists(), f"Use a new output folder to avoid stale results: {output}")
    result = run(exe, source, output)
    if len(expected) == 2:
        validate(result.returncode == 1 and expected[1] in result.stderr and not output.exists(),
                 f"Unexpected rejection behavior: {result}")
        print(source.stem, "topology OK, outside transfer scope:", result.stderr.strip())
        return
    validate(result.returncode == 0 and output.exists(), result.stderr)
    values = re.search(r"volume (\S+) mm\^3\s+\|\s+area (\S+) mm\^2", result.stdout)
    validate(values and tuple(map(float, values.groups())) == expected[1:], result.stdout)
    copy = output.with_suffix(".stp")
    validate(not copy.exists(), f"Already exists: {copy}")
    back = run(exe, output, copy)
    validate(back.returncode == 0 and copy.read_bytes() == output.read_bytes(), "unstable STEP readback")
    print(source.stem, "topology and transfer OK,", result.stdout.splitlines()[0])

def verify(source, output, expected):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    def read(path):
        reader = STEPControl_Reader()
        validate(reader.ReadFile(str(path)) == IFSelect_RetDone and reader.TransferRoots() == 1, str(path))
        shape = reader.OneShape()
        validate(BRepCheck_Analyzer(shape).IsValid(), "Invalid solid")
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, props, 1e-9)
        validate(math.isclose(props.Mass(), expected[1], abs_tol=1e-6, rel_tol=0), "Wrong volume")
        BRepGProp.SurfaceProperties_s(shape, props, 1e-9)
        validate(math.isclose(props.Mass(), expected[2], abs_tol=1e-6, rel_tol=0), "Wrong area")
        return shape
    a, b = read(source), read(output)
    for left, right in ((a,b), (b,a)):
        cut = BRepAlgoAPI_Cut(left, right)
        validate(cut.IsDone(), "OCCT cut failure")
        validate(not TopExp_Explorer(cut.Shape(), TopAbs_SOLID).More(), "Residual solid after subtraction")
    print(source.stem, "valid, both directional differences have no solids")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cadfs", type=Path)
    parser.add_argument("nist", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if not args.verify_only:
        args.output.mkdir(parents=True, exist_ok=True)
    for key, reference in targets.items():
        src = args.nist / (key + ".stp") if key.startswith("nist") else args.cadfs / (key + ".step")
        dest = args.output / (key + ".step")
        if args.verify_only:
            if len(reference) == 3:
                verify(src, dest, reference)
        else:
            transfer(args.exe.resolve(), src, dest, reference)
