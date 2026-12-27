"""Sample a STEP B-rep with OCCT and write an indexed, hard-edge-preserving GLB.

Usage: python tools/tessellate.py path/to/part.step --lod medium
Only cadquery-ocp is required. The output is adjacent to the STEP by default.
Linear tolerances are in millimetres. Angular tolerances are in radians.
"""
import argparse
from array import array
import json
import math
from pathlib import Path
import struct
import sys
import tempfile

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepLib import BRepLib_ToolTriangulatedShape
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

_FACE = TopoDS.Face if hasattr(TopoDS, "Face") else TopoDS.Face_s

# Fraction of the bounding box diagonal and angular deflection in radians.
LEVELS = {"low": (0.001, 0.24), "medium": (0.00025, 0.12), "fine": (0.00008, 0.06),
          "ultra": (0.000025, 0.035), "high": (0.00008, 0.06)}


def read_step(path):
    reader = STEPControl_Reader()
    if int(reader.ReadFile(str(path))) != 1 or not reader.TransferRoots():
        raise ValueError(f"OCCT could not transfer {path}")
    shape = reader.OneShape()
    if shape.IsNull():
        raise ValueError("Empty STEP shape")
    return shape


def planar_loop(face):
    """Recover a small unmeshed planar triangle or quad from its linear edges."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_VERTEX
    surface = BRepAdaptor_Surface(face)
    if surface.GetType() != GeomAbs_Plane:
        return None
    # STEP transfer can merge edges narrower than OCCT's modelling
    # tolerance. An exactly zero-area planar face has no drawable facets.
    properties = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, properties, 1e-8)
    if properties.Mass() == 0.0:
        return (), None
    cast_edge = TopoDS.Edge if hasattr(TopoDS, "Edge") else TopoDS.Edge_s
    cast_vertex = TopoDS.Vertex if hasattr(TopoDS, "Vertex") else TopoDS.Vertex_s
    edges = TopExp_Explorer(face, TopAbs_EDGE)
    count = 0
    while edges.More():
        if BRepAdaptor_Curve(cast_edge(edges.Current())).GetType() != GeomAbs_Line:
            return None
        count += 1
        edges.Next()
    nodes = TopExp_Explorer(face, TopAbs_VERTEX)
    corners = set()
    while nodes.More():
        corners.add(BRep_Tool.Pnt_s(cast_vertex(nodes.Current())).Coord())
        nodes.Next()
    if len(corners) not in (3, 4) or len(corners) != count:
        return None
    axes = surface.Plane().Position()
    x, y = axes.XDirection(), axes.YDirection()
    if face.Orientation() == TopAbs_REVERSED:
        y.Reverse()
    normal = x.Crossed(y).Coord()
    center = tuple(sum(values)/count for values in zip(*corners))

    def angle(p):
        offset = [a-b for a, b in zip(p, center)]
        u = sum(a*b for a, b in zip(offset, x.Coord()))
        v = sum(a*b for a, b in zip(offset, y.Coord()))
        return math.atan2(v, u)

    ring = sorted(corners, key=angle)
    area = sum(math.sqrt(triangle_area2(ring[0], ring[j-1], ring[j]))/2 for j in range(2, count))
    if not math.isclose(area, properties.Mass(), rel_tol=1e-7):
        return None
    return ring, normal


def triangle_area2(a, b, c):
    u, v, w = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    x, y, z = c[0]-a[0], c[1]-a[1], c[2]-a[2]
    return (v*z-w*y)**2 + (w*x-u*z)**2 + (u*y-v*x)**2


def mesh(shape, lod="medium", linear=None, angular=None):
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box, False)
    if box.IsVoid() or box.IsOpen():
        raise ValueError("Unbounded shape")
    diagonal = math.sqrt(box.SquareExtent())
    ratio, angle = LEVELS[lod]
    linear = max(1.01e-7, diagonal * ratio) if linear is None else linear
    angular = angle if angular is None else angular
    if not (0 < linear < math.inf and 0 < angular < math.pi):
        raise ValueError("Expected a positive chord tolerance and angle between 0 and pi")
    # A large translation can exceed float32's resolution even when the
    # part itself is small. Recenter before quantizing and restore placement
    # in the glTF node, where the translation is stored as JSON numbers.
    bounds = box.CornerMin().Coord() + box.CornerMax().Coord()
    origin = (0., 0., 0.)
    if max(map(abs, bounds)) * 2**-23 > diagonal * 2.5e-6:
        origin = tuple((bounds[i] + bounds[i+3]) * 0.5 for i in range(3))
    # Keep the triangulations attached to their faces. CAD normals require UV
    # parameters and support surfaces, which an STL round trip would discard.
    tess = BRepMesh_IncrementalMesh(shape, linear, False, angular, False)
    if not tess.IsDone():
        raise ValueError("OCCT tessellation failed")
    positions = array("f")
    normals = array("f")
    indices = array("I")
    faces = skipped = collapsed = planar = 0
    walker = TopExp_Explorer(shape, TopAbs_FACE)
    while walker.More():
        face = _FACE(walker.Current())
        walker.Next()
        faces += 1
        location = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, location)
        if tri is None or not tri.HasUVNodes() or tri.NbTriangles() == 0:
            patch = planar_loop(face)
            if patch is None:
                raise ValueError(f"Missing UV triangulation on face {faces}")
            corners, normal = patch
            if not corners:
                collapsed += 1
                continue
            base = len(positions)//3
            for corner in corners:
                positions.extend(a-b for a, b in zip(corner, origin))
                normals.extend(normal)
            for j in range(2, len(corners)):
                a, b, c = base, base+j-1, base+j
                if triangle_area2(positions[3*a:3*a+3], positions[3*b:3*b+3], positions[3*c:3*c+3]) == 0:
                    skipped += 1
                    continue
                indices.extend((a, b, c))
            planar += 1
            continue
        # Evaluate the support surface at each node. Force forward face
        # orientation here and apply the topological sense exactly once.
        forward = _FACE(face.Reversed()) if face.Orientation() == TopAbs_REVERSED else face
        if tri.HasNormals():
            tri.RemoveNormals()
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(forward, tri)
        if not tri.HasNormals():
            raise ValueError(f"Missing surface normals on face {faces}")
        transform = location.Transformation()
        reverse = face.Orientation() == TopAbs_REVERSED
        flip = reverse != transform.IsNegative()
        base = len(positions)//3
        # Share indices within this face only. Adjacent faces can retain
        # different normals at identical hard-edge coordinates.
        for i in range(1, tri.NbNodes()+1):
            p = tri.Node(i).Transformed(transform)
            n = tri.Normal(i).Transformed(transform)
            if reverse:
                n.Reverse()
            positions.extend((p.X()-origin[0], p.Y()-origin[1], p.Z()-origin[2]))
            normals.extend(n.Coord())
        for i in range(1, tri.NbTriangles()+1):
            a, b, c = tri.Triangle(i).Get()
            a, b, c = base+a-1, base+b-1, base+c-1
            if flip:
                b, c = c, b
            if triangle_area2(positions[3*a:3*a+3], positions[3*b:3*b+3], positions[3*c:3*c+3]) == 0:
                skipped += 1
                continue
            indices.extend((a, b, c))
    if not indices or not all(map(math.isfinite, positions)) or not all(map(math.isfinite, normals)):
        raise ValueError("Empty or non-finite tessellation")
    metadata = dict(lod=lod, faces=faces, linearDeflection=linear, angularDeflection=angular,
                    units="mm", origin=origin, vertices=len(positions)//3, triangles=len(indices)//3,
                    degenerateTrianglesSkipped=skipped, collapsedPlanarFaces=collapsed, planarLoopsRecovered=planar)
    return positions, normals, indices, metadata


def glb(positions, normals, indices, metadata):
    views = []
    data = bytearray()
    for values, target in ((positions, 34962), (normals, 34962), (indices, 34963)):
        if values.itemsize != 4:
            raise ValueError("Expected 32-bit arrays")
        if sys.byteorder == "big":
            values = values[:]
            values.byteswap()
        views.append(dict(buffer=0, byteOffset=len(data), byteLength=4*len(values), target=target))
        data.extend(values.tobytes())
    vertex_count = len(positions)//3
    accessors = [
        dict(bufferView=0, componentType=5126, count=vertex_count, type="VEC3",
             min=[min(positions[i::3]) for i in range(3)], max=[max(positions[i::3]) for i in range(3)]),
        dict(bufferView=1, componentType=5126, count=vertex_count, type="VEC3"),
        dict(bufferView=2, componentType=5125, count=len(indices), type="SCALAR"),
    ]
    # Keep accessor values in the CAD coordinate system for model inspection.
    # The scene node maps Z-up millimetres to glTF's Y-up metres.
    q = math.sqrt(0.5)
    x, y, z = metadata["origin"]
    model = {
        "asset": {"version": "2.0", "generator": "Garnet STEP preview / OCCT"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "scale": [0.001]*3, "rotation": [-q, 0, 0, q],
                   "translation": [0.001*x, 0.001*z, -0.001*y]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1},
                                    "indices": 2, "mode": 4}], "extras": metadata}],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}],
    }
    header = json.dumps(model, separators=(",", ":"), allow_nan=False).encode("utf8")
    header += b" " * (-len(header) % 4)
    return (struct.pack("<4sIIII", b"glTF", 2, 28+len(header)+len(data), len(header), 0x4E4F534A)
            + header + struct.pack("<II", len(data), 0x004E4942) + data)


def tessellate(path, output=None, lod="medium", linear=None, angular=None):
    path = Path(path)
    output = Path(output) if output else path.with_suffix(".glb")
    if output.resolve() == path.resolve():
        raise ValueError("Output would overwrite the input")
    result = mesh(read_step(path), lod, linear, angular)
    content = glb(*result)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(content)
    try:
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(output=str(output), bytes=len(content), **result[3])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--lod", choices=LEVELS, default="medium")
    parser.add_argument("--linear", type=float, help="Override absolute chord tolerance in millimetres")
    parser.add_argument("--angular", type=float, help="Override angular tolerance in radians")
    args = parser.parse_args()
    print(json.dumps(tessellate(args.step, args.output, args.lod, args.linear, args.angular)))


if __name__ == "__main__":
    main()

