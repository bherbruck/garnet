"""Validate every accepted orthogonal STEP transfer independently with OCCT.

Run after readbench.py. Requires cadquery-ocp==8.0.1.1.0. Writes readbench.occt.csv.
"""
import argparse
import csv
import hashlib
import itertools
import math
from pathlib import Path

import OCP
from OCP.BRep import BRep_Tool
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_IN, TopAbs_OUT, TopAbs_SHELL, TopAbs_SOLID, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt


def check(value, reason):
    if not value:
        raise ValueError(reason)


def members(shape, kind):
    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def read(path):
    reader = STEPControl_Reader()
    check(reader.ReadFile(str(path)) == IFSelect_RetDone, "read")
    reader.SetSystemLengthUnit(1.)
    check(reader.TransferRoots() == 1, "transfer count")
    body = reader.OneShape()
    check(len(list(members(body, TopAbs_SOLID))) == 1, "solid count")
    check(len(list(members(body, TopAbs_SHELL))) == 1, "shell count")
    check(BRepCheck_Analyzer(body).IsValid(), "BRepCheck")
    mass, area = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(body, mass, 1e-9)
    BRepGProp.SurfaceProperties_s(body, area, 1e-9)
    check(mass.Mass() > 0 and area.Mass() > 0, "nonpositive mass properties")
    levels = [set(), set(), set()]
    for vertex in members(body, TopAbs_VERTEX):
        point = BRep_Tool.Pnt_s(TopoDS.Vertex(vertex))
        for axis, value in zip(levels, point.Coord()):
            micron = round(1000*value)
            check(abs(value - micron/1000) <= 1.01e-7, "off-grid vertex")
            axis.add(micron)
    return body, mass.Mass(), area.Mass(), levels


def compare(folder, row):
    idx = row["id"]
    source = folder / f"{idx}-input.step"
    target = folder / f"{idx}-output.step"
    check(hashlib.sha256(source.read_bytes()).hexdigest() == row["sha256"], "wrong input")
    a, va, aa, low = read(source)
    b, vb, ab, high = read(target)
    for key, x, y in (("volume_mm3", va, vb), ("area_mm2", aa, ab)):
        for value in (x,y):
            check(math.isclose(value, float(row[key]), rel_tol=1e-7, abs_tol=1e-6), key)
    # Orthogonal models occupy whole cells of their joint coordinate partition.
    # Midpoint tests also catch displaced material with unchanged area and volume.
    axes = []
    for left, right in zip(low, high):
        check(min(left) == min(right) and max(left) == max(right), "bounds")
        levels = sorted(left | right)
        axes.append([(x+y)/2000 for x,y in zip(levels,levels[1:])])
    probes = math.prod(map(len, axes))
    check(0 < probes <= 1000000, "unexpected grid size")
    ca, cb = BRepClass3d_SolidClassifier(a), BRepClass3d_SolidClassifier(b)
    for xyz in itertools.product(*axes):
        p = gp_Pnt(*xyz)
        ca.Perform(p, 1e-7)
        cb.Perform(p, 1e-7)
        check(ca.State() in (TopAbs_IN, TopAbs_OUT) and ca.State() == cb.State(),
              f"cell disagreement at {xyz}")
    return dict(probes=probes, source_mm3=va, result_mm3=vb, source_mm2=aa, result_mm2=ab,
                output_sha256=hashlib.sha256(target.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    columns = "id ocp passed probes source_mm3 result_mm3 source_mm2 result_mm2 output_sha256 error".split()
    with (folder/"readbench.csv").open(encoding="utf-8",newline="") as src, \
            (folder/"readbench.occt.csv").open("x",encoding="utf-8",newline="") as dest:
        writer = csv.DictWriter(dest,fieldnames=columns)
        writer.writeheader()
        attempts = failures = probes = 0
        for row in csv.DictReader(src):
            if row["transfer"] != "ok":
                continue
            attempts += 1
            result = dict(id=row["id"], ocp=OCP.__version__)
            try:
                result.update(compare(folder,row))
                result["passed"] = True
                probes += result["probes"]
            except Exception as exc:
                failures += 1
                result.update(passed=False, error=str(exc))
                print(row["path"], str(exc), flush=True)
            writer.writerow(result)
            dest.flush()
    print(attempts, "transfers,", failures, "failures,", probes, "matching cells")
    return int(failures != 0 or attempts == 0)


if __name__ == "__main__":
    raise SystemExit(main())

