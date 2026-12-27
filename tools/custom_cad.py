"""Build one exact rational Bezier extrusion from a resolved Garnet contour.

The caller supplies an orthonormal brep.Frame and a single CCW loop in
local millimetres. Coordinates are Cartesian with separate positive weights.
"""
import math

from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire,
)
from OCP.BRepCheck import BRepCheck_Analyzer, BRepCheck_NoError, BRepCheck_Wire
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.GProp import GProp_GProps
from OCP.Geom import Geom_BezierCurve
from OCP.TopoDS import TopoDS_Edge
from OCP.collections import Array1_double, Array1_gp_Pnt
from OCP.gp import gp_Ax3, gp_Pln


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected finite custom profile coordinate or weight")
    return float(value)


def custom_wire(frame, spans, z):
    """Keep the exact Cartesian poles and weights from the Blood plan."""
    if not 1 <= len(spans) <= 64:
        raise ValueError("expected one closed profile of 1 to 64 spans")
    z = _number(z)
    wire = BRepBuilderAPI_MakeWire()
    previous = None
    for i, span in enumerate(spans, 1):
        points = span["points"]
        n = len(points)
        if not 2 <= n <= 21:
            raise ValueError(f"span {i} requires 2 to 21 poles")
        poles = Array1_gp_Pnt(1, n)
        weights = Array1_double(1, n)
        for j, p in enumerate(points, 1):
            xy = _number(p["x"]), _number(p["y"])
            w = _number(p.get("w", 1.0))
            if w <= 0.0 or not all(math.isfinite(v*w) for v in xy):
                raise ValueError(f"span {i} requires finite homogeneous poles and positive weights")
            if j == 1:
                if previous is not None and previous != xy:
                    raise ValueError(f"span {i} does not meet the previous span")
                if i == 1:
                    first = xy
            poles.SetValue(j, frame.point(*xy, z))
            weights.SetValue(j, w)
        previous = xy
        if i == len(spans) and previous != first:
            raise ValueError("custom profile must close exactly")
        # Preserve linear geometry as a line so the generated side is planar.
        if n == 2:
            edge = BRepBuilderAPI_MakeEdge(poles.Value(1), poles.Value(2))
        else:
            edge = BRepBuilderAPI_MakeEdge(Geom_BezierCurve(poles, weights))
        if not edge.IsDone():
            raise ValueError(f"custom edge {i} could not be constructed")
        wire.Add(edge.Edge())
        if not wire.IsDone():
            raise ValueError(f"custom edge {i} disconnected the wire")
    if not BRep_Tool.IsClosed_s(wire.Wire()):
        raise ValueError("custom wire is open")
    return wire.Wire()


def custom_prism(frame, spans, height):
    """Extrude along local +Z about the feature center. No polygon fitting."""
    height = _number(height)
    if height <= 0:
        raise ValueError("custom extrusion requires positive height")
    z = -height / 2
    wire = custom_wire(frame, spans, z)
    plane = gp_Pln(gp_Ax3(frame.axes(frame.point(0, 0, z))))
    # Keep the resolved winding. A negative area here means the incoming
    # loop was clockwise in the local frame, contrary to the plan contract.
    builder = BRepBuilderAPI_MakeFace(plane, wire, False)
    if not builder.IsDone():
        raise ValueError("failed to construct custom profile face")
    face = builder.Face()
    status = BRepCheck_Wire(wire).SelfIntersect(face, TopoDS_Edge(), TopoDS_Edge())
    if status != BRepCheck_NoError:
        raise ValueError(f"custom profile must be a single simple loop ({status})")
    area = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, area, 1e-9)
    if not (math.isfinite(area.Mass()) and area.Mass() > 0):
        raise ValueError("custom profile requires a nondegenerate counterclockwise loop")
    if not BRepCheck_Analyzer(face).IsValid():
        raise ValueError("invalid custom profile face")
    prism = BRepPrimAPI_MakePrism(face, frame.z.Multiplied(height))
    if not prism.IsDone():
        raise ValueError("custom profile extrusion failed")
    return prism.Shape()
