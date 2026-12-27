"""Edit a Garnet transition with cap-referenced CAD features.

python loft_features.py patch-plan.json part.step [--features edits.json]
python loft_features.py existing.step part.step --features edits.json

The plan's optional secondary array holds ordered operations in mm.
* extend: extrude the selected end face by height, optionally scaling the
  profile uniformly about its original area centroid with scale.
* fillet: round the selected end's outer wire by radius.
* hub: add a cylindrical boss of diameter and height with optional blend
  at its foot and rim at its top.
* bore: remove a diameter to depth (or "through"). Optional count, pitch
  (bolt circle diameter), phase (degrees), counter_diameter and counter_depth.

Select an anchor: "outlet" (default), "inlet", or an earlier feature id.
A named plane stays at its original elevation even after adding a hub, so
bolt patterns can use the surrounding flange. All x/y offsets are in world
XY from that anchor's original centre. These edits affect only the CAD solid.
"""
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeVertex, BRepBuilderAPI_Transform
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_IN, TopAbs_REVERSED, TopAbs_WIRE
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

import brep
from brep import number, parts, require

TOL = 1e-6


@dataclass(frozen=True)
class Datum:
    x: float
    y: float
    z: float
    sign: int

    def point(self, dz=0.):
        return gp_Pnt(self.x, self.y, self.z + self.sign*dz)

    def moved(self, x=0., y=0., height=0.):
        return Datum(self.x+x, self.y+y, self.z+self.sign*height, self.sign)


def planes(shape, sign):
    for raw in parts(shape, brep.TopAbs_FACE):
        face = TopoDS.Face(raw)
        s = BRepAdaptor_Surface(face)
        if s.GetType() != GeomAbs_Plane:
            continue
        plane = s.Plane()
        normal = plane.Axis().Direction()
        nz = -normal.Z() if face.Orientation() == TopAbs_REVERSED else normal.Z()
        if sign*nz > 0 and math.hypot(normal.X(), normal.Y()) < 1e-9:
            yield plane.Location().Z(), face


def face_at(shape, datum):
    # Re-pick from the current solid. Topology handles from previous Boolean
    # operations are invalid, and the order of faces is implementation-defined.
    found = [face for z, face in planes(shape, datum.sign) if abs(z-datum.z) < TOL]
    if len(found) > 1:
        # Coplanar bosses can share an elevation. Test the outer boundary
        # alone so a concentric bore does not erase a boss's identity.
        def contains(face):
            outer = BRepTools.OuterWire_s(face)
            disk = BRepBuilderAPI_MakeFace(outer, True)
            require(disk.IsDone(), "failed to recover cap boundary")
            return BRepClass_FaceClassifier(disk.Face(), datum.point(), TOL).State() == TopAbs_IN
        found = [face for face in found if contains(face)]
    require(len(found) == 1, f"expected one live cap at z={datum.z}, got {len(found)}")
    return found[0]


def end(shape, sign):
    levels = [z for z, _ in planes(shape, sign)]
    require(levels, "no horizontal cap with the requested outward normal")
    z = max(levels) if sign == 1 else min(levels)
    face = face_at(shape, Datum(0, 0, z, sign))
    props = brep.GProp_GProps()
    brep.BRepGProp.SurfaceProperties_s(face, props, 1e-9)
    c = props.CentreOfMass()
    return Datum(c.X(), c.Y(), z, sign)


def dimension(spec, key):
    value = number(spec[key])
    require(value > TOL, f"{key} must be positive")
    return value


def disk_fits(shape, centre, radius):
    face = face_at(shape, centre)
    vertex = BRepBuilderAPI_MakeVertex(centre.point()).Vertex()
    require(BRepClass_FaceClassifier(face, centre.point(), TOL).State() == TopAbs_IN,
            "centre lies outside cap material")
    for wire in parts(face, TopAbs_WIRE):
        distance = BRepExtrema_DistShapeShape(wire, vertex)
        require(distance.IsDone() and distance.Value() > radius+TOL,
                "insufficient clearance to a cap boundary")


def modify(stock, tool, cut=False, blend=0.):
    op = "cut" if cut else "join"
    boolean = (brep.BRepAlgoAPI_Cut if cut else brep.BRepAlgoAPI_Fuse)(stock, tool)
    require(boolean.IsDone(), f"{op} failed")
    result = brep.checked(boolean.Shape(), op)
    delta = brep.properties(result)["volume_mm3"] - brep.properties(stock)["volume_mm3"]
    require(delta < 0 if cut else delta > 0, f"{op} did not change volume")
    if blend:
        seam = brep.seam_edges(boolean, stock, tool, result)
        result = brep.dress(result, seam, blend, "hub foot")
    return result


def fillet(stock, datum, radius):
    face = face_at(stock, datum)
    outer = BRepTools.OuterWire_s(face)
    require(not outer.IsNull(), "missing outer cap wire")
    edges = [TopoDS.Edge(edge) for edge in parts(outer, brep.TopAbs_EDGE)]
    return brep.dress(stock, edges, radius, "cap rim")


def extend(stock, datum, spec):
    height = dimension(spec, "height")
    scale = number(spec.get("scale", 1))
    require(scale > 0, "scale must be positive")
    face = face_at(stock, datum)
    if scale != 1:
        xf = gp_Trsf()
        xf.SetScale(datum.point(), scale)
        face = BRepBuilderAPI_Transform(face, xf, True).Shape()
    prism = brep.BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, datum.sign*height), True)
    require(prism.IsDone(), "cap extrusion failed")
    tool = brep.checked(prism.Shape(), "profile extrusion")
    result = modify(stock, tool)
    target = datum.moved(height=height)
    face_at(result, target)
    return result, target


def cylinder(centre, radius, height, cut):
    sign = -centre.sign if cut else centre.sign
    # Begin a cutter just outside the cap, ending at its exact specified depth.
    overshoot = 0.001 if cut else 0.
    axis = gp_Ax2(centre.point(overshoot), gp_Dir(0, 0, sign))
    return brep.BRepPrimAPI_MakeCylinder(axis, radius, height+overshoot).Shape()


def hub(stock, datum, spec):
    centre = datum.moved(number(spec.get("x", 0)), number(spec.get("y", 0)))
    radius = dimension(spec, "diameter")/2
    height = dimension(spec, "height")
    blend, rim = number(spec.get("blend", 0)), number(spec.get("rim", 0))
    require(blend >= 0 and rim >= 0 and blend + rim < height and rim < radius,
            "hub fillets exceed available space")
    disk_fits(stock, centre, radius+blend)
    boss = cylinder(centre, radius, height, False)
    result = modify(stock, boss, blend=blend)
    target = centre.moved(height=height)
    face_at(result, target)
    if rim:
        result = fillet(result, target, rim)
    return result, target


def bore(stock, datum, spec):
    radius = dimension(spec, "diameter")/2
    count = spec.get("count", 1)
    require(type(count) is int and 1 <= count <= 128, "expected count from 1 to 128")
    offset = datum.moved(number(spec.get("x", 0)), number(spec.get("y", 0)))
    pitch = number(spec.get("pitch", 0))
    phase = math.radians(number(spec.get("phase", 0)))
    require(pitch >= 0 and (count == 1 or pitch > 0), "invalid bore pitch")
    through = spec["depth"] == "through"
    if through:
        # A second port can give multiple opposite caps at equal height.
        # Use the far plane, without trying to assign it a unique centre.
        spans = [datum.sign*(datum.z-z) for z, _ in planes(stock, -datum.sign)]
        require(spans and max(spans) > TOL, "no opposite cap for through bore")
        depth = max(spans) + 1.
    else:
        depth = dimension(spec, "depth")
    counter = 0.
    if "counter_diameter" in spec or "counter_depth" in spec:
        counter = dimension(spec, "counter_diameter")/2
        recess = dimension(spec, "counter_depth")
        require(counter > radius and recess < depth, "invalid counterbore")
    for i in range(count):
        angle = phase + math.tau*i/count
        c = offset.moved(pitch/2*math.cos(angle), pitch/2*math.sin(angle))
        disk_fits(stock, c, max(radius, counter))
        stock = modify(stock, cylinder(c, radius, depth, True), cut=True)
        if counter:
            stock = modify(stock, cylinder(c, counter, recess, True), cut=True)
    return stock, datum


FIELDS = {
    "hub": {"x", "y", "diameter", "height", "rim", "blend"},
    "extend": {"height", "scale"},
    "fillet": {"radius"},
    "bore": {"x", "y", "diameter", "depth", "pitch", "count", "phase",
             "counter_diameter", "counter_depth"},
}


def apply(shape, plan):
    """Apply optional CAD-only edits to an already validated, Z-aligned loft."""
    edits = plan.get("secondary", [])
    require(isinstance(edits, list), "secondary must be an array")
    if not edits:
        return shape
    anchors = {"inlet": end(shape, -1), "outlet": end(shape, 1)}
    for index, spec in enumerate(edits, 1):
        require(isinstance(spec, dict), f"secondary {index} must be an object")
        name = spec.get("id", f"feature{index}")
        try:
            require(isinstance(name, str) and name and name not in anchors, "invalid or duplicate id")
            key = spec.get("anchor", "outlet")
            require(key in anchors, f"unknown anchor {key}")
            datum = anchors[key]
            op = spec["op"]
            require(op in FIELDS, f"unknown operation {op}")
            extra = set(spec) - FIELDS[op] - {"id", "anchor", "op"}
            require(not extra, f"unexpected fields {sorted(extra)}")
            if op == "fillet":
                shape = fillet(shape, datum, dimension(spec, "radius"))
            else:
                shape, datum = {"extend": extend, "hub": hub, "bore": bore}[op](shape, datum, spec)
            anchors[name] = datum
        except Exception as exc:
            raise ValueError(f"secondary {index} ({name}): {exc}") from exc
    return shape


def load_step(path):
    reader = brep.STEPControl_Reader()
    require(reader.ReadFile(str(path)) == brep.IFSelect_RetDone and reader.TransferRoots() == 1,
            "expected one STEP root")
    return brep.checked(reader.OneShape(), "import")


def main():
    from OCP.Message import Message, Message_Warning
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Warning)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--features", type=Path)
    parser.add_argument("--stop", type=int, help="apply only the first N secondary operations")
    args = parser.parse_args()
    try:
        require(args.output.suffix.lower() in (".stp", ".step"), "expected STEP output path")
        require(all(args.output.resolve() != p.resolve() for p in (args.source, args.features) if p),
                "output must differ from source and edit files")
        if args.source.suffix.lower() in (".step", ".stp"):
            stock = load_step(args.source)
            plan = {}
        else:
            import loft_cad
            plan = json.loads(args.source.read_text(encoding="utf-8-sig"))
            stock = loft_cad.build(plan)
        if args.features:
            plan["secondary"] = json.loads(args.features.read_text(encoding="utf-8-sig"))["secondary"]
        if args.stop is not None:
            require(0 <= args.stop <= len(plan.get("secondary", [])), "invalid stop index")
            plan["secondary"] = plan.get("secondary", [])[:args.stop]
        result = apply(stock, plan)
        print(json.dumps(dict(brep.export(result, args.output), operations=len(plan.get("secondary", [])))))
    except Exception as exc:
        parser.exit(1, f"loft_features: {exc}\n")


if __name__ == "__main__":
    main()

