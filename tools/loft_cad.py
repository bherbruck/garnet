"""Transfer the resolved Garnet transition patches directly to a closed STEP B-rep.

Usage: python loft_cad.py plan.json output.step
Uniform degree 2 through 20 in the angular direction and degree 5 axially.
Requires brep.py and cadquery-ocp 8.0.1.1.0. All lengths in millimetres.
"""
import argparse
import json
from pathlib import Path

from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_MakeWire, BRepBuilderAPI_Sewing,
)
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepLib import BRepLib
from OCP.Geom import Geom_BSplineSurface
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_OUT, TopAbs_SHELL, TopAbs_VERTEX
from OCP.TopoDS import TopoDS
from OCP.collections import Array1_double, Array1_int, Array2_double, Array2_gp_Pnt
from OCP.gp import gp_Pnt, gp_Vec

import brep

TOL = 1e-7
NV = 6


def pair(array, a, b):
    result = array(1, 2)
    result.SetValue(1, a)
    result.SetValue(2, b)
    return result


def surface(patch):
    """Transpose JSON [v][u] into OCCT (u,v). Poles are Cartesian."""
    rows = patch["rows"]
    brep.require(len(rows) == NV, "expected six axial rows")
    nu = len(rows[0])
    brep.require(3 <= nu <= 21 and all(len(row) == nu for row in rows),
                 "expected 3 to 21 angular controls per row, all rows the same length")
    poles = Array2_gp_Pnt(1, nu, 1, NV)
    weights = Array2_double(1, nu, 1, NV)
    for j, row in enumerate(rows, 1):
        for i, control in enumerate(row, 1):
            x, y, z, w = (brep.number(control[k]) for k in "xyzw")
            brep.require(w > 0, "pole weights must be positive")
            poles.SetValue(i, j, gp_Pnt(x, y, z))
            weights.SetValue(i, j, w)
    knots = pair(Array1_double, 0., 1.)
    return Geom_BSplineSurface(
        poles, weights, knots, knots,
        pair(Array1_int, nu, nu), pair(Array1_int, NV, NV), nu-1, NV-1,
    )


def cap(ring, top):
    """Use exact V-isoparametric curves to bound a planar end face."""
    wire = BRepBuilderAPI_MakeWire()
    for patch in ring:
        edge = BRepBuilderAPI_MakeEdge(patch.VIso(float(top)))
        brep.require(edge.IsDone(), "end boundary edge failed")
        wire.Add(edge.Edge())
        brep.require(wire.IsDone(), "disconnected end boundary")
    brep.require(BRep_Tool.IsClosed_s(wire.Wire()), "open end boundary")
    face = BRepBuilderAPI_MakeFace(wire.Wire(), True)
    brep.require(face.IsDone(), "nonplanar end boundary")
    return face.Face() if top else face.Face().Reversed()


def jet(patch, u, v, axial):
    """Return the second fundamental form in an orthonormal seam frame."""
    point = gp_Pnt()
    du, dv, duu, dvv, duv = (gp_Vec() for _ in range(5))
    patch.D2(u, v, point, du, dv, duu, dvv, duv)
    normal = du.Crossed(dv).Normalized()
    # The first axis follows the seam. Remove tangential shear from the
    # transverse derivative before measuring curvature in world units.
    if not axial:
        du, dv, duu, dvv = dv, du.Reversed(), dvv, duu
        duv.Reverse()
    uu = du.SquareMagnitude()
    shear = du.Dot(dv) / uu
    vv = dv.Subtracted(du.Multiplied(shear)).SquareMagnitude()
    a, b, c = (normal.Dot(d) for d in (duu, duv, dvv))
    return point, normal, (a/uu, (b - shear*a)/(uu*vv)**0.5,
                           (c - 2*shear*b + shear*shear*a)/vv)


def compare_seams(sides, n):
    report = {}
    for axial, label in [(True, "axial"), (False, "angular")]:
        gap = turn = bend = 0.
        for i in range(2*n if axial else 3*n):
            j = i+n if axial else (i//n)*n + (i+1)%n
            for k in range(17):
                t = k / 16.
                p, normal, h = jet(sides[i], t if axial else 1., 1. if axial else t, axial)
                q, other, g = jet(sides[j], t if axial else 0., 0. if axial else t, axial)
                gap = max(gap, p.Distance(q))
                turn = max(turn, normal.Angle(other))
                bend = max(bend, max(abs(a-b) for a, b in zip(h, g)))
        report[label] = dict(gap_mm=gap, angle_rad=turn, curvature_jump_per_mm=bend)
    return report


def surfaces(plan):
    patches = plan["patches"]
    n, remainder = divmod(len(patches), 3)
    brep.require(n >= 2 and remainder == 0, "expected three intervals with N >= 2 spans each")
    sides = []
    for index, patch in enumerate(patches):
        try:
            side = surface(patch)
            brep.require(not sides or side.UDegree() == sides[0].UDegree(),
                         "all patches must share one angular degree")
            sides.append(side)
        except Exception as exc:
            raise ValueError(f"patch {index+1}: {exc}") from exc
    return sides, n


def seam_report(plan):
    """Numerical diagnostics at 17 points per side seam, excluding planar caps."""
    return compare_seams(*surfaces(plan))


def build(plan):
    """Sew a single solid. Allow sharp longitudinal edges on the profile."""
    sides, n = surfaces(plan)
    report = compare_seams(sides, n)
    a = report["axial"]
    brep.require(max(a["gap_mm"], report["angular"]["gap_mm"]) <= TOL,
                 f"separated patch boundaries {report}")
    brep.require(a["angle_rad"] <= 1e-7 and a["curvature_jump_per_mm"] <= 1e-7,
                 f"failed axial G2 sample check {a}")
    sewing = BRepBuilderAPI_Sewing(TOL)
    for index, patch in enumerate(sides):
        face = BRepBuilderAPI_MakeFace(patch, 0., 1., 0., 1., TOL)
        brep.require(face.IsDone(), f"patch {index+1}: face construction failed")
        sewing.Add(face.Face())
    sewing.Add(cap(sides[:n], False))
    sewing.Add(cap(sides[-n:], True))
    sewing.Perform()
    brep.require(not (sewing.NbFreeEdges() or sewing.NbMultipleEdges() or
                      sewing.NbDeletedFaces() or sewing.NbDegeneratedShapes()),
                 "sewing produced a gap, non-manifold seam, missing face or degeneration")
    shell = sewing.SewedShape()
    brep.require(not shell.IsNull() and shell.ShapeType() == TopAbs_SHELL,
                 "expected one sewn shell")
    brep.require(BRep_Tool.IsClosed_s(shell), "shell has free boundaries")
    # Each of four stations has n vertices and n arcs. Three intervals add 3n rails.
    for kind, count in [(TopAbs_VERTEX, 4*n), (TopAbs_EDGE, 7*n), (TopAbs_FACE, 3*n+2)]:
        brep.require(len(brep.parts(shell, kind)) == count, f"expected {count} {kind} entities")
    builder = BRepBuilderAPI_MakeSolid(TopoDS.Shell(shell))
    brep.require(builder.IsDone(), "could not construct solid from sewn shell")
    solid = builder.Solid()
    brep.require(BRepLib.OrientClosedSolid_s(solid), "inconsistent shell orientation")
    classifier = BRepClass3d_SolidClassifier(solid)
    classifier.PerformInfinitePoint(TOL)
    brep.require(classifier.State() == TopAbs_OUT, "solid is inside out")
    return brep.checked(solid, "transition")


if __name__ == "__main__":
    from OCP.Message import Message, Message_Warning
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Warning)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        brep.require(args.output.resolve() != args.plan.resolve(), "input and output must differ")
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        shape = build(plan)
        print(json.dumps(dict(brep.export(shape, args.output), seams=seam_report(plan))))
    except Exception as error:
        parser.exit(1, f"loft_cad: {error}\n")

