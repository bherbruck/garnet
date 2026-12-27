"""Independent post-run checks on a Garnet survey STEP and optional tumble STL.

Run on Linux with a built BRep Bench harness/mass executable. The benchmark
runner has no dependency on this verifier, Python or Open Cascade.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def occt_check(path):
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone or reader.TransferRoots() != 1:
        raise RuntimeError("OCCT could not read one root")
    body = reader.OneShape()
    result = {"valid": BRepCheck_Analyzer(body).IsValid()}
    for name, kind in (("solids", TopAbs_SOLID), ("faces", TopAbs_FACE)):
        scan = TopExp_Explorer(body, kind)
        result[name] = 0
        while scan.More():
            result[name] += 1
            scan.Next()
    for name, measure in (("volume", BRepGProp.VolumeProperties_s),
                          ("area", BRepGProp.SurfaceProperties_s)):
        g = GProp_GProps()
        measure(body, g, 1e-8)
        result[name] = g.Mass()
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("upstream", type=Path)
    ap.add_argument("ship", type=Path)
    ap.add_argument("--tumble", type=Path)
    ap.add_argument("--mass", type=Path, help="optional path to a separately built harness/mass")
    ap.add_argument("--occt", action="store_true", help="also check via the OCP Python package")
    args = ap.parse_args()
    upstream = args.upstream.resolve(strict=True)
    sys.path.insert(0, str(upstream / "harness"))
    import run
    import step
    import stl
    import suite

    def case(name):
        return suite.read_case(str(upstream / "cases" / (name + ".md")))

    mass = args.mass or upstream / "harness/mass/target/release/mass"
    measured = json.loads(subprocess.check_output([str(mass), str(args.ship)], timeout=90))
    if "error" in measured:
        raise RuntimeError(measured["error"])
    status, why = run.grade_step(case("integration/benchy"), measured)
    shape = step.read(str(args.ship))
    result = {"ship_sha256": hashlib.sha256(args.ship.read_bytes()).hexdigest(),
              "makeup": shape, "mass": measured, "outcome": status, "reason": why}
    ok = status == "pass" and shape.get("unpaired") == 0 and shape["solids"] == 1
    if args.occt:
        check = occt_check(args.ship)
        result["occt"] = check
        ok = ok and check["valid"] and check["solids"] == 1
    if args.tumble and ok:
        mesh = stl.check(stl.read(str(args.tumble)))
        answer = {"status": "ok", "measured": "mesh"}
        status, why = run.grade(case("swept/tumbling-benchy"), answer, mesh)
        result["tumble"] = {"mesh": mesh, "outcome": status, "reason": why}
        ok = status in ("built", "pass") and mesh["degenerate"] == 0
    print(json.dumps(result, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

