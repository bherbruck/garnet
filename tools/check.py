"""Inspect a Garnet STEP export using cadquery-ocp 8.0.1.1 and numpy.

Optional --obj compares positive-index triangles or convex quads in mm using VTK.
The binary is little-endian: u32 point and triangle counts, xyz float32 triples,
then zero-based uint32 index triples. Adjacent CAD faces have separate vertices.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct

import numpy as np
import OCP
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool, BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_REVERSED, TopAbs_OUT
from OCP.TopExp import TopExp
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as ShapeMap


def unique(shape, kind, cast):
    items = ShapeMap()
    TopExp.MapShapes_s(shape, kind, items)
    return [cast(items.FindKey(i)) for i in range(1, items.Extent() + 1)]


def geometry_type(adaptor):
    return adaptor.GetType().name.removeprefix("GeomAbs_")


def inspect(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f"STEP read failed for {path}")
    reader.SetSystemLengthUnit(1.0)
    roots = reader.NbRootsForTransfer()
    transferred = reader.TransferRoots()
    if transferred == 0:
        raise ValueError("STEP transfer yielded no geometry")
    shape = reader.OneShape()
    solids = unique(shape, TopAbs_SOLID, TopoDS.Solid)
    # Exclude supplemental drafting geometry, construction curves and loose faces.
    complete_shape = shape
    if solids:
        builder = BRep_Builder()
        shape = TopoDS_Compound()
        builder.MakeCompound(shape)
        for solid in solids:
            builder.Add(shape, solid)
    faces = unique(shape, TopAbs_FACE, TopoDS.Face)
    edges = unique(shape, TopAbs_EDGE, TopoDS.Edge)
    face_types = Counter(geometry_type(BRepAdaptor_Surface(f)) for f in faces)
    edge_types = Counter("Degenerate" if BRep_Tool.Degenerated_s(e)
                         else geometry_type(BRepAdaptor_Curve(e)) for e in edges)
    outside = []
    for solid in solids:
        test = BRepClass3d_SolidClassifier(solid)
        test.PerformInfinitePoint(1e-7)
        outside.append(test.State() == TopAbs_OUT)
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    surface, volume = GProp_GProps(), GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, surface, Eps=1e-9)
    BRepGProp.VolumeProperties_s(shape, volume, Eps=1e-9, OnlyClosed=True)
    valid = BRepCheck_Analyzer(shape).IsValid()
    return shape, faces, dict(
        source=path.name, ocp=OCP.__version__, valid=valid, roots=roots,
        excluded_faces=len(unique(complete_shape, TopAbs_FACE, TopoDS.Face)) - len(faces),
        transferred=transferred, solids=len(solids), outward=bool(solids) and all(outside),
        faces=len(faces), edges=len(edges), face_types=face_types, edge_types=edge_types,
        bounds_mm=(*box.CornerMin().Coord(), *box.CornerMax().Coord()), area_mm2=surface.Mass(), volume_mm3=volume.Mass(),
    )


def triangulate(shape, faces, chord, angle):
    mesher = BRepMesh_IncrementalMesh(shape, chord, False, angle, False)
    if not mesher.IsDone():
        raise ValueError("Meshing failed")
    points, triangles = [], []
    for face in faces:
        loc = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, loc)
        if mesh is None or not mesh.NbTriangles():
            raise ValueError("Face lacks triangulation")
        tr = loc.Transformation()
        reverse = (face.Orientation() == TopAbs_REVERSED) != tr.IsNegative()
        base = len(points) - 1
        points.extend(mesh.Node(i).Transformed(tr).Coord() for i in range(1, mesh.NbNodes() + 1))
        for i in range(1, mesh.NbTriangles() + 1):
            a, b, c = mesh.Triangle(i).Get()
            if reverse:
                b, c = c, b
            triangles.append((base+a, base+b, base+c))
    xyz = np.asarray(points, dtype="<f4")
    idx = np.asarray(triangles, dtype="<u4")
    if not np.isfinite(xyz).all() or idx.max() >= len(xyz):
        raise ValueError("Mesh cannot be represented as f32 positions and u32 indices")
    # Pole triangles in periodic surfaces may collapse after projection to float32.
    a, b, c = xyz[idx].astype(float).transpose(1, 0, 2)
    good = np.any(np.cross(b-a, c-a) != 0, axis=1)
    if not good.all():
        used, inverse = np.unique(idx[good].ravel(), return_inverse=True)
        xyz, idx = xyz[used], inverse.astype("<u4").reshape(-1, 3)
    return xyz, idx


def metrics(points, tris):
    a, b, c = points[tris].astype(float).transpose(1, 0, 2)
    normal = np.cross(b-a, c-a)
    signed = np.einsum("ij,ij->", a - points.mean(axis=0, dtype=float), normal) / 6.
    return dict(points=len(points), triangles=len(tris), volume_mm3=float(signed),
                area_mm2=float(np.linalg.norm(normal, axis=1).sum() / 2))


def load_obj(path):
    points, tris = [], []
    with path.open(encoding="utf8") as src:
        for line_no, line in enumerate(src, 1):
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            if fields[0] == "v":
                if len(fields) != 4:
                    raise ValueError(f"Expected xyz at OBJ line {line_no}")
                points.append([float(x) for x in fields[1:]])
            elif fields[0] == "f":
                ids = [int(x.split("/")[0]) - 1 for x in fields[1:]]
                if len(ids) not in (3, 4) or min(ids) < 0 or max(ids) >= len(points):
                    raise ValueError(f"Invalid OBJ face at line {line_no}")
                tris.extend((ids[0], ids[j], ids[j+1]) for j in range(1, len(ids)-1))
    if not tris or not np.isfinite(points).all():
        raise ValueError("OBJ must contain finite, indexed faces")
    return np.array(points), np.array(tris)


def distances(source, target, limit):
    """Sample vertices and triangle centroids against the other triangle surface."""
    from vtkmodules.vtkCommonCore import vtkPoints, reference
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData, vtkStaticCellLocator
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    xyz, idx = target
    points = vtkPoints()
    points.SetData(numpy_to_vtk(xyz.astype(float), deep=True))
    cells = vtkCellArray()
    cells.SetData(3, numpy_to_vtkIdTypeArray(idx.ravel().astype(np.int64), deep=True))
    poly = vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(cells)
    search = vtkStaticCellLocator()
    search.SetDataSet(poly)
    search.BuildLocator()
    xyz, idx = source
    rng = np.random.default_rng(42)

    def sample(data):
        return data if len(data) <= limit else data[rng.choice(len(data), limit, replace=False)]

    queries = np.vstack((sample(xyz), xyz[sample(idx)].mean(axis=1, dtype=float)))
    nearest = [0., 0., 0.]
    cell, part, squared = reference(0), reference(0), reference(0.)
    errors = []
    for point in queries:
        search.FindClosestPoint(point, nearest, cell, part, squared)
        errors.append(math.sqrt(float(squared)))
    return dict(samples=len(errors), maximum=max(errors), p95=float(np.percentile(errors, 95)),
                rms=float(np.linalg.norm(errors) / math.sqrt(len(errors))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=Path)
    parser.add_argument("json", type=Path)
    parser.add_argument("--mesh", type=Path)
    parser.add_argument("--obj", type=Path)
    parser.add_argument("--chord", type=float, default=0.02, help="linear deflection in mm")
    parser.add_argument("--angle", type=float, default=0.12, help="angular deflection in radians")
    parser.add_argument("--samples", type=int, default=10000, help="cap per vertex or centroid set")
    args = parser.parse_args()
    if not all(math.isfinite(x) and x > 0 for x in (args.chord, args.angle, args.samples)):
        parser.error("Meshing tolerances and sample cap must be positive")
    paths = [p.resolve() for p in (args.step, args.json, args.mesh, args.obj) if p]
    if len(paths) != len(set(paths)):
        parser.error("Inputs and outputs must be distinct")
    shape, faces, report = inspect(args.step)
    ok = (report["valid"] and report["outward"] and report["roots"] == report["transferred"]
          and report["volume_mm3"] > 0 and report["area_mm2"] > 0)
    if ok and (args.mesh or args.obj):
        mesh = triangulate(shape, faces, args.chord, args.angle)
        report["mesh"] = dict(**metrics(*mesh), chord_mm=args.chord, angle_rad=args.angle)
        if report["mesh"]["volume_mm3"] <= 0:
            raise ValueError("Tessellated signed volume must be positive")
        if args.obj:
            native = load_obj(args.obj)
            report["obj"] = dict(**metrics(*native), source=args.obj.name)
            report["sampled_distance_mm"] = dict(
                method="Seed 42 vertices and centroids to triangles, not a Hausdorff bound",
                obj_to_mesh=distances(native, mesh, args.samples),
                mesh_to_obj=distances(mesh, native, args.samples),
            )
        if args.mesh:
            xyz, idx = mesh
            with args.mesh.open("wb") as out:
                out.write(struct.pack("<II", len(xyz), len(idx)))
                xyz.tofile(out)
                idx.tofile(out)
    args.json.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    if not ok:
        raise SystemExit("Incomplete transfer, invalid or non-outward solid. See report.")


if __name__ == "__main__":
    main()

