"""Recover a planar STEP boundary as rational Bezier spans for Garnet.

    python -B tools/pluck.py part.step --list
    python -B tools/pluck.py part.step top cap.json --history prism.json --height 12
    python -B tools/pluck.py part.step 3 hole.json --loop 1

Plane indices are one-based in OCCT traversal order. Loop zero is the outer
wire. Other loops are individually selectable, never silently incorporated.
The optional history starts on the source plane and grows along its oriented
normal. All coordinates are in mm. Requires cadquery-ocp 8.0.1.1.0.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import OCP
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.BRepGProp import BRepGProp
from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
from OCP.GProp import GProp_GProps
from OCP.Geom import Geom_TrimmedCurve
from OCP.GeomAbs import (GeomAbs_BezierCurve, GeomAbs_BSplineCurve, GeomAbs_Circle,
                         GeomAbs_Ellipse, GeomAbs_Line, GeomAbs_Plane)
from OCP.GeomConvert import GeomConvert, GeomConvert_BSplineCurveToBezierCurve
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_FORWARD, TopAbs_REVERSED, TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax3, gp_Dir, gp_Pln, gp_Vec


TOL = 1e-7
ALLOWED = (GeomAbs_Line, GeomAbs_Circle, GeomAbs_Ellipse, GeomAbs_BezierCurve, GeomAbs_BSplineCurve)


def require(test, reason):
    if not test:
        raise ValueError(reason)


def xyz(point):
    return dict(x=point.X(), y=point.Y(), z=point.Z())


def explore(shape, kind):
    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def properties(face):
    m = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, m, 1e-9)
    return m


def planes(path):
    reader = STEPControl_Reader()
    require(reader.ReadFile(str(path)) == IFSelect_RetDone, "STEP read failed")
    reader.SetSystemLengthUnit(1.)
    roots = reader.NbRootsForTransfer()
    require(roots and reader.TransferRoots() == roots, "incomplete STEP root transfer")
    result = []
    for raw in explore(reader.OneShape(), TopAbs_FACE):
        face = TopoDS.Face(raw)
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() != GeomAbs_Plane:
            continue
        plane = surface.Plane()
        normal = plane.Axis().Direction()
        if face.Orientation() == TopAbs_REVERSED:
            normal.Reverse()
        outer = BRepTools.OuterWire_s(face)
        require(not outer.IsNull(), "planar face lacks an outer wire")
        wires = [outer] + [TopoDS.Wire(w) for w in explore(face, TopAbs_WIRE) if not w.IsSame(outer)]
        props = properties(face)
        desc = dict(plane=len(result)+1, center=xyz(props.CentreOfMass()), normal=xyz(normal),
                    area_mm2=props.Mass(), loops=len(wires))
        result.append((desc, face, wires, gp_Pln(plane.Location(), normal)))
    return result


def choose(items, selector):
    if selector in ("top", "bottom"):
        sign = 1 if selector == "top" else -1
        horizontal = [item for item in items if abs(item[0]["normal"]["z"]) >= 1-1e-12]
        require(horizontal, "no horizontal plane, use --list and select a plane number")
        # Largest area breaks ties on the same extreme plane.
        level = max(sign*item[0]["center"]["z"] for item in horizontal)
        return max((item for item in horizontal if level-sign*item[0]["center"]["z"] <= TOL),
                   key=lambda item: item[0]["area_mm2"])
    index = int(selector)
    require(1 <= index <= len(items), f"plane index must be in 1..{len(items)}")
    return items[index-1]


def pieces(edge):
    curve = BRepAdaptor_Curve(edge)
    require(curve.GetType() in ALLOWED, f"unsupported edge geometry {curve.GetType()}")
    require(edge.Orientation() in (TopAbs_FORWARD, TopAbs_REVERSED), "unsupported edge orientation")
    require(not BRep_Tool.Degenerated_s(edge), "degenerate edge")
    # Use the location-aware curve copy. Edge parameters delimit the actual
    # trim, including arcs cut from a longer underlying spline.
    geometry = BRep_Tool.Curve_s(edge, 0., 0.)
    require(geometry is not None, "edge has no 3D geometry")
    trimmed = Geom_TrimmedCurve(geometry, curve.FirstParameter(), curve.LastParameter())
    spline = GeomConvert.CurveToBSplineCurve_s(trimmed)
    convert = GeomConvert_BSplineCurveToBezierCurve(spline)
    arcs = [convert.Arc(i+1) for i in range(convert.NbArcs())]
    if edge.Orientation() == TopAbs_REVERSED:
        arcs.reverse()
        for arc in arcs:
            arc.Reverse()
    return arcs


def extract(item, loop, height=10., pitch=1.):
    desc, face, wires, plane = item
    require(0 <= loop < len(wires), f"loop index must be in 0..{len(wires)-1}")
    require(math.isfinite(height) and 0 < height <= 10000, "height must be in (0, 10000] mm")
    require(0.01 <= pitch <= 100, "pitch must be in [0.01, 100] mm")
    wire = wires[loop]
    require(BRep_Tool.IsClosed_s(wire), "selected wire is open")
    # Signed area on the oriented plane handles inside and outside loops.
    builder = BRepBuilderAPI_MakeFace(plane, wire, False)
    require(builder.IsDone(), "could not isolate wire")
    region = properties(builder.Face())
    signed_area = region.Mass()
    require(math.isfinite(signed_area) and abs(signed_area) > 0, "zero or invalid loop area")
    normal = plane.Axis().Direction()
    ref = gp_Dir(1,0,0) if abs(normal.X()) < 0.9 else gp_Dir(0,1,0)
    origin = region.CentreOfMass()
    offset = gp_Vec(plane.Location(), origin).Dot(gp_Vec(normal))
    origin.Translate(gp_Vec(normal).Multiplied(-offset))
    axes = gp_Ax3(origin, normal, ref)
    x, y, z = map(gp_Vec, (axes.XDirection(), axes.YDirection(), normal))

    ordered = BRepTools_WireExplorer(wire, face)
    arcs = []
    edges = 0
    while ordered.More():
        arcs.extend(pieces(ordered.Current()))
        edges += 1
        ordered.Next()
    require(edges == sum(1 for _ in explore(wire, TopAbs_EDGE)), "wire traversal omitted edges")
    require(1 <= len(arcs) <= 64, f"Garnet accepts 1..64 spans, found {len(arcs)}")
    if signed_area < 0:
        arcs.reverse()
        for arc in arcs:
            arc.Reverse()

    residual = gap = 0.
    spans = []
    for arc in arcs:
        require(1 <= arc.Degree() <= 20, f"degree {arc.Degree()} exceeds Garnet's 1..20 range")
        points = []
        for i in range(1, arc.NbPoles()+1):
            v = gp_Vec(origin, arc.Pole(i))
            w = arc.Weight(i)
            require(math.isfinite(w) and w > 0, "nonpositive or nonfinite rational weight")
            residual = max(residual, abs(v.Dot(z)))
            points.append(dict(x=v.Dot(x), y=v.Dot(y), w=w))
        spans.append(dict(points=points))
    require(residual <= TOL, f"control poles leave the plane by {residual} mm")
    for i, span in enumerate(spans):
        a, b = spans[i-1]["points"][-1], span["points"][0]
        # Share Cartesian endpoint coordinates only. The two homogeneous
        # representations may legitimately have different endpoint weights.
        gap = max(gap, math.hypot(a["x"]-b["x"], a["y"]-b["y"]))
        require(gap <= TOL, f"open wire, endpoint gap {gap} mm")
        b.update(x=a["x"], y=a["y"])

    profile = dict(kind="custom", spans=spans)
    at = xyz(origin.Translated(z.Multiplied(height/2)))
    history = dict(pitch=pitch, features=[
        dict(id="recovered", op="base", kind="custom", section=profile,
             at=at, axis=xyz(normal), ref=xyz(x), height=height)
    ])
    info = dict(face=desc, loop=loop, omitted_loops=[i for i in range(len(wires)) if i != loop],
                origin=xyz(origin), ref=xyz(x), loop_area_mm2=abs(signed_area),
                edge_count=edges, degrees=[arc.Degree() for arc in arcs],
                max_plane_projection_mm=residual, max_endpoint_adjustment_mm=gap,
                tolerance_mm=TOL, reversed_to_ccw=signed_area < 0)
    if max(info["degrees"]) > 10:
        info["loft_note"] = "A loft needs each pair of corresponding degrees to sum to at most 20."
    return profile, history, info


def encode(obj):
    return json.dumps(obj, indent=2, allow_nan=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("selector", nargs="?", help="top, bottom or one-based plane number")
    parser.add_argument("profile", nargs="?", type=Path, help="new profile JSON file")
    parser.add_argument("--list", action="store_true", help="list planar faces and loop counts")
    parser.add_argument("--loop", type=int, default=0, help="0 for outer, 1 and above for inner wires")
    parser.add_argument("--history", type=Path, help="also create an editable extrusion history")
    parser.add_argument("--height", type=float, default=10.)
    parser.add_argument("--pitch", type=float, default=1.)
    args = parser.parse_args()
    try:
        if args.list:
            require(not (args.selector or args.profile or args.history), "use --list with source only")
            print(encode([item[0] for item in planes(args.source)]), end="")
            return
        require(args.selector and args.profile, "provide a selector and profile path, or use --list")
        targets = [args.profile] + ([args.history] if args.history else [])
        require(len({p.resolve() for p in targets}) == len(targets), "output paths must differ")
        for p in targets:
            require(not p.exists() and p.parent.is_dir(), f"choose a new path in an existing directory: {p}")
        profile, history, info = extract(choose(planes(args.source), args.selector),
                                         args.loop, args.height, args.pitch)
        info.update(source=args.source.name, source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),
                    ocp=OCP.__version__)
        outputs = list(map(encode, [profile, history, info]))
        for target, content in zip(targets, outputs):
            with target.open("x", encoding="utf-8") as out:
                out.write(content)
        print(outputs[-1], end="")
    except Exception as exc:
        parser.exit(1, f"pluck: {exc}\n")


if __name__ == "__main__":
    main()

