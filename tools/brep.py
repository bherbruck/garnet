"""Build a resolved Garnet feature plan with Open CASCADE and verify the STEP file.

Use cadquery-ocp==8.0.1.1.0. Coordinates, radii and distances are in millimetres.
All dimensions are full spans. The feature origin is the centre of its extrusion.
"""
import argparse
import json
import math
import os
from pathlib import Path
import tempfile
import warnings
from OCP.ChFi3d import ChFi3d_FilletShape

import OCP
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire, BRepBuilderAPI_MakeFace
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, BRepPrimAPI_MakeSphere,
)
from OCP.Geom import Geom_BezierCurve
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_ManifoldSolidBrep, STEPControl_Reader, STEPControl_Writer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp
from OCP.TopoDS import TopoDS
from OCP.collections import Array1_gp_Pnt, IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as ShapeSet
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parts(shape, kind):
    found = ShapeSet()
    TopExp.MapShapes_s(shape, kind, found)
    return found


def properties(shape):
    area, volume = GProp_GProps(), GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, area, 1e-9)
    BRepGProp.VolumeProperties_s(shape, volume, 1e-9)
    return dict(area_mm2=area.Mass(), volume_mm3=volume.Mass())


def checked(shape, stage):
    require(not shape.IsNull(), f"{stage} produced null geometry")
    solids = parts(shape, TopAbs_SOLID)
    require(len(solids) == 1, f"{stage} expected one solid, got {len(solids)}")
    solid = TopoDS.Solid(solids.FindKey(1))
    require(len(parts(solid, TopAbs_FACE)) == len(parts(shape, TopAbs_FACE)),
            f"{stage} left extra faces")
    require(BRepCheck_Analyzer(shape).IsValid(), f"{stage} failed BRepCheck")
    require(all(math.isfinite(v) and v > 0 for v in properties(solid).values()),
            f"{stage} requires finite positive volume and area")
    return solid


def number(value):
    require(type(value) in (float, int) and math.isfinite(value), "expected finite number")
    return float(value)


class Frame:
    def __init__(self, f):
        def vector(key):
            return gp_Vec(*(number(f[key][axis]) for axis in "xyz"))

        self.o = gp_Pnt(vector("center").XYZ())
        self.x, self.y, self.z = map(vector, "xyz")
        require(all(abs(d.Magnitude() - 1) < 2e-6 for d in (self.x, self.y, self.z))
                and abs(self.x.Dot(self.y)) < 2e-6
                and self.x.Crossed(self.y).Subtracted(self.z).Magnitude() < 2e-6,
                "expected right-handed orthonormal frame")
        axis = self.axes(self.o)
        self.x = gp_Vec(axis.XDirection())
        self.y = gp_Vec(axis.YDirection())
        self.z = gp_Vec(axis.Direction())

    def axes(self, point):
        return gp_Ax2(point, gp_Dir(self.z), gp_Dir(self.x))

    def point(self, x, y, z):
        v = self.x.Multiplied(x).Added(self.y.Multiplied(y)).Added(self.z.Multiplied(z))
        return self.o.Translated(v)


def spline_prism(frame, length, width, height, amplitude):
    # The two curves share every derivative and differ by a fixed translation.
    def side(offset):
        poles = Array1_gp_Pnt(1, 4)
        for i, dy in enumerate([0, amplitude, -amplitude, 0]):
            poles.SetValue(i+1, frame.point(length * (2*i-3) / 6, offset + dy, -height/2))
        return BRepBuilderAPI_MakeEdge(Geom_BezierCurve(poles)).Edge()

    def cap(sign):
        a = frame.point(sign*length/2, -sign*width/2, -height/2)
        b = frame.point(sign*length/2, sign*width/2, -height/2)
        return BRepBuilderAPI_MakeEdge(a, b).Edge()

    wire = BRepBuilderAPI_MakeWire()
    for edge in [side(-width/2), cap(1), TopoDS.Edge(side(width/2).Reversed()), cap(-1)]:
        wire.Add(edge)
        require(wire.IsDone(), "disconnected spline profile")
    face = BRepBuilderAPI_MakeFace(wire.Wire(), True)
    require(face.IsDone(), "failed to construct planar spline face")
    return BRepPrimAPI_MakePrism(face.Face(), frame.z.Multiplied(height)).Shape()


def dress(shape, edges, size, label, bevel=False, spline_rim=False, quasi=False, tight=False):
    builder = (BRepFilletAPI_MakeChamfer if bevel else BRepFilletAPI_MakeFillet)(shape)
    if tight:
        builder.SetParams(0.01, 1e-7, 1e-7, 1e-7, 1e-7, 0.0001)
    if quasi:
        builder.SetFilletShape(ChFi3d_FilletShape.ChFi3d_QuasiAngular)
    edges = list(edges)
    for edge in edges:
        if builder.Contour(edge) == 0:
            builder.Add(size, edge)
        require(builder.Contour(edge) > 0, f"{label} could not use selected edge")
    require(builder.NbContours() > 0, f"{label} selected no contours")
    builder.Build()
    require(builder.IsDone(), f"{label} failed at {size} mm on {builder.NbContours()} contours")
    result = builder.Shape()
    # Preserve radius, contour selection and all dimensions. A different
    # parameterization of circular arcs can avoid invalid spline trims.
    if spline_rim and not quasi and not BRepCheck_Analyzer(result).IsValid():
        warnings.warn(f"{size} mm spline rim failed BRepCheck with rational arcs. "
                      "Retrying identical contours with quasi-angular arcs.", stacklevel=2)
        return dress(shape, edges, size, label, spline_rim=True, quasi=True)
    if spline_rim and quasi and not BRepCheck_Analyzer(result).IsValid():
        warnings.warn(f"{size} mm spline rim failed with quasi-angular arcs. "
                      "Retrying rational arcs with tighter approximation tolerances.", stacklevel=2)
        return dress(shape, edges, size, label, tight=True)
    return checked(result, label)


def corner_edges(shape, frame, height):
    """Collect the four full-height longitudinal edges of an unrounded spline prism."""
    result = []
    for raw in parts(shape, TopAbs_EDGE):
        edge = TopoDS.Edge(raw)
        curve = BRepAdaptor_Curve(edge)
        a = curve.Value(curve.FirstParameter())
        b = curve.Value(curve.LastParameter())
        delta = gp_Vec(a, b)
        if abs(abs(delta.Dot(frame.z)) - height) < 1e-7 and delta.Crossed(frame.z).Magnitude() < 1e-7:
            result.append(edge)
    require(len(result) == 4, f"expected four axial spline edges, found {len(result)}")
    return result


def cap_edges(shape, frame, length, height, side, bevel):
    require(side in ("both", "top", "bottom"), f"unknown rim selector {side}")
    for raw in parts(shape, TopAbs_EDGE):
        edge = TopoDS.Edge(raw)
        curve = BRepAdaptor_Curve(edge)
        first, last = curve.FirstParameter(), curve.LastParameter()
        samples = [gp_Vec(frame.o, curve.Value(t)) for t in (first, (first+last)/2, last)]
        top = all(abs(p.Dot(frame.z) - height/2) < 1e-7 for p in samples)
        bottom = all(abs(p.Dot(frame.z) + height/2) < 1e-7 for p in samples)
        if bevel:
            if top and all(abs(p.Dot(frame.x) - length/2) < 1e-7 for p in samples):
                yield edge
        elif (top and side != "bottom") or (bottom and side != "top"):
            yield edge


def primitive(f):
    frame = Frame(f)
    kind = f["kind"]
    length = number(f["length"])
    width, height = number(f.get("width", 0)), number(f.get("height", 0))
    chamfer, rim = number(f.get("chamfer", 0)), number(f.get("rim", 0))
    radius = number(f.get("corner", 0))
    require(radius >= 0 and (not radius or kind == "spline"), "corner requires a nonnegative spline radius")
    require(length > 0 and (kind == "sphere" or height > 0), "expected positive length and height")
    require(kind not in ("box", "spline") or width > 0, "expected positive width")
    require(rim >= 0 and chamfer >= 0 and not (rim and chamfer), "choose one of chamfer and rim")
    require(not chamfer or kind == "box", "chamfer requires a box")
    require(not rim or kind != "sphere", "sphere has no rim")
    if kind == "box":
        corner = frame.point(-length/2, -width/2, -height/2)
        shape = BRepPrimAPI_MakeBox(frame.axes(corner), length, width, height).Shape()
    elif kind == "circle":
        base = frame.point(0, 0, -height/2)
        shape = BRepPrimAPI_MakeCylinder(frame.axes(base), length/2, height).Shape()
    elif kind == "sphere":
        shape = BRepPrimAPI_MakeSphere(frame.axes(frame.o), length/2).Shape()
    elif kind == "transition":
        from transition_cad import transition_solid
        shape = transition_solid(frame,f)
    elif kind == "custom":
        from custom_cad import custom_prism
        shape = custom_prism(frame, f["spans"], height)
    elif kind == "spline":
        shape = spline_prism(frame, length, width, height, number(f["amplitude"]))
    else:
        raise ValueError(f"unknown kind {kind}")
    shape = checked(shape, kind)
    if radius:
        shape = dress(shape, corner_edges(shape, frame, height), radius, "spline corner")
    if rim or chamfer:
        bevel = bool(chamfer)
        edges = cap_edges(shape, frame, length, height, f.get("edge", "both"), bevel)
        shape = dress(shape, edges, rim or chamfer, "chamfer" if bevel else "rim", bevel, spline_rim=kind in ("spline", "custom"))
    return shape


def seam_edges(boolean, stock, tool, result):
    # Track result face ancestry. Unlike a section-only selection, this also
    # finds a boss seated exactly on the supporting face without overlap.
    result_faces = parts(result, TopAbs_FACE)

    def boundary(source):
        edges = ShapeSet()
        for face in parts(source, TopAbs_FACE):
            for patch in [face, *boolean.Modified(face)]:
                if result_faces.Contains(patch):
                    TopExp.MapShapes_s(patch, TopAbs_EDGE, edges)
        return edges

    old, new = boundary(stock), boundary(tool)
    for raw in parts(result, TopAbs_EDGE):
        if old.Contains(raw) and new.Contains(raw):
            edge = TopoDS.Edge(raw)
            if not BRep_Tool.Degenerated_s(edge):
                yield edge


def _combine(stock, tool, op):
    boolean = (BRepAlgoAPI_Fuse if op == "join" else BRepAlgoAPI_Cut)(stock, tool)
    require(boolean.IsDone(), f"{op} failed")
    result = checked(boolean.Shape(), op)
    change = properties(result)["volume_mm3"] - properties(stock)["volume_mm3"]
    require(change > 0 if op == "join" else change < 0, f"{op} did not change volume")
    return result, boolean


def _simultaneous(tools, features):
    """Rebuild one run of like Booleans and solve their surviving junctions together.

    Intersecting blends can require a common corner patch. A seam belongs to
    the later operand of its two generating faces. Refuse ambiguous ownership,
    lost seams, and propagation to unrequested edges.
    """
    stock = tools[0]
    owners = [0] * (1 + len(parts(stock, TopAbs_FACE)))
    for i, tool in enumerate(tools[1:], 1):
        result, op = _combine(stock, tool, features[i]["op"])
        faces = parts(result, TopAbs_FACE)
        next_owners = [None] * (len(faces) + 1)
        for source, new in ((stock, False), (tool, True)):
            for index, face in enumerate(parts(source, TopAbs_FACE), 1):
                owner = i if new else owners[index]
                for patch in [face, *op.Modified(face)]:
                    key = faces.FindIndex(patch)
                    if key:
                        require(next_owners[key] in (None, owner), "ambiguous seam ancestry")
                        next_owners[key] = owner
        require(None not in next_owners[1:], "missing Boolean face ancestry")
        stock, owners = result, next_owners

    edges = parts(stock, TopAbs_EDGE)
    adjacency = [set() for _ in range(len(edges) + 1)]
    for index, face in enumerate(parts(stock, TopAbs_FACE), 1):
        for edge in parts(face, TopAbs_EDGE):
            adjacency[edges.FindIndex(edge)].add(owners[index])
    radii = [number(f.get("blend", 0)) for f in features]
    requested, seen = [], set()
    for key, pair in enumerate(adjacency):
        if len(pair) < 2:
            continue
        require(len(pair) == 2, "nonmanifold junction")
        owner = max(pair)
        edge = TopoDS.Edge(edges.FindKey(key))
        if radii[owner] and not BRep_Tool.Degenerated_s(edge):
            requested.append((edge, radii[owner]))
            seen.add(owner)
    require(seen == {i for i, r in enumerate(radii) if r}, "missing requested junction")
    # A closed tangent chain has no preferred first edge. Shift its seed
    # one quarter of the chain away from the initial topological seam.
    # This changes OCCT's marching order, never the selected set or radius.
    probe = BRepFilletAPI_MakeFillet(stock)
    for edge, radius in requested:
        if not probe.Contour(edge):
            probe.Add(radius, edge)
    seeds = [(probe.Edge(k, 1 + (probe.NbEdges(k)-1)//4), probe.Radius(k))
             for k in range(1, probe.NbContours()+1) if probe.Closed(k)]
    builder = BRepFilletAPI_MakeFillet(stock)
    builder.SetParams(0.01, 1e-7, 1e-7, 1e-7, 1e-7, 0.0001)
    for edge, radius in sorted(seeds + requested, key=lambda pair: -pair[1]):
        if not builder.Contour(edge):
            builder.Add(radius, edge)
        index = builder.Contour(edge)
        require(index > 0, f"unselectable seam at {radius} mm")
        require(builder.IsConstant(index) and builder.Radius(index) == radius,
                "incompatible radii on one tangent contour")
    count = builder.NbContours()
    require(sum(builder.NbEdges(i) for i in range(1, count+1)) == len(requested),
            "contour propagation changed seam coverage")
    builder.Build()
    if not builder.IsDone():
        reasons = [builder.StripeStatus(builder.FaultyContour(i)).name
                   for i in range(1, builder.NbFaultyContours()+1)]
        raise ValueError(f"joint solve failed on {count} contours "
                         f"({builder.NbFaultyVertices()} faulty vertices, {reasons})")
    return checked(builder.Shape(), "simultaneous seam blend")





def build(plan):
    """Execute a resolved feature plan. Reject a failed feature with its ID."""
    stock = None
    tools = []
    for index, feature in enumerate(plan["features"]):
        try:
            op, blend = feature["op"], number(feature.get("blend", 0))
            require(blend >= 0, "negative seam blend")
            require(op in (("base",) if index == 0 else ("join", "cut")), "expected base then joins/cuts")
            tool = primitive(feature)
            tools.append(tool)
            if op == "base":
                require(blend == 0, "base has no junction")
                stock = tool
                continue
            result, boolean = _combine(stock, tool, op)
            if blend:
                try:
                    result = dress(result, seam_edges(boolean, stock, tool, result), blend, "seam blend")
                except Exception as exc:
                    prefix = plan["features"][:index+1]
                    if index < 2 or any(f["op"] != op for f in prefix[1:]):
                        raise
                    warnings.warn(f"{feature['id']}: {exc}. Solving all surviving seams "
                                  "simultaneously at their requested radii.", stacklevel=2)
                    result = _simultaneous(tools, prefix)
            stock = result
        except Exception as exc:
            raise ValueError(f"feature {index+1} ({feature.get('id', '?')}): {exc}") from exc
    require(stock is not None, "empty plan")
    return stock


def export(shape, destination):
    """Publish only after an independent STEP read, solid and mass checks."""
    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder, "part.step")
        writer = STEPControl_Writer()
        require(writer.Transfer(shape, STEPControl_ManifoldSolidBrep) == IFSelect_RetDone, "STEP transfer failed")
        require(writer.Write(str(path)) == IFSelect_RetDone, "STEP write failed")
        reader = STEPControl_Reader()
        require(reader.ReadFile(str(path)) == IFSelect_RetDone and reader.TransferRoots() == 1,
                "STEP reread failed")
        restored = checked(reader.OneShape(), "STEP reread")
        before, after = properties(shape), properties(restored)
        for key, value in before.items():
            require(math.isclose(value, after[key], rel_tol=1e-6, abs_tol=1e-7),
                    f"STEP {key} changed from {value} to {after[key]}")
        os.replace(path, destination)
    return dict(ocp=OCP.__version__, faces=len(parts(restored, TopAbs_FACE)), built=before, step=after)


if __name__ == "__main__":
    # Keep CLI output machine-readable while retaining OCCT warnings and failures.
    from OCP.Message import Message, Message_Warning
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Warning)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        require(args.output.resolve() != args.plan.resolve(), "input and output must differ")
        solid = build(json.loads(args.plan.read_text(encoding="utf-8-sig")))
        print(json.dumps(export(solid, args.output)))
    except Exception as error:
        parser.exit(1, f"brep: {error}\n")

