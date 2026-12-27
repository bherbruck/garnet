"""Tessellate a STEP boundary using a curvature-adapted surface mesh.
Optional dependency: gmsh==5.0.0, installed separately. No CAD editing.
"""
import argparse
import json
import os
from pathlib import Path
import struct
import tempfile

import numpy as np
from quality import measure


def generate(source, resolution=35, minimum=.18, maximum=1.28, *, quadratic=False):
    import gmsh
    if not (0 < minimum <= maximum and 8 <= resolution <= 180):
        raise ValueError("Expected positive ordered edge limits and 8 to 180 segments per circle")
    gmsh.initialize(readConfigFiles=False)
    try:
        gmsh.option.setNumber("General.Terminal",0)
        model = gmsh.model
        model.occ.importShapes(str(Path(source).resolve()))
        model.occ.synchronize()
        if len(model.getEntities(3)) != 1:
            raise ValueError("The surface mesher needs a single solid")
        exact = model.occ.getMass(*model.getEntities(3)[0])
        options = {"General.NumThreads":5, "Mesh.Algorithm":6, "Mesh.MeshSizeExtendFromBoundary":0,
                   "Mesh.MeshSizeFromPoints":0, "Mesh.MeshSizeFromCurvature":resolution,
                   "Mesh.MeshSizeMin":minimum, "Mesh.MeshSizeMax":maximum,
                   "Mesh.Smoothing":7, "Mesh.MinimumCircleNodes":24}
        for key,value in options.items():
            gmsh.option.setNumber(key, value)
        model.mesh.generate(2)
        if quadratic:
            # Gmsh evaluates new nodes on the underlying CAD edges and faces.
            # Triangle6 order is a,b,c,ab,bc,ca. Renumbering may interleave
            # corner nodes with edge nodes, so compact only referenced corners.
            gmsh.option.setNumber("Mesh.SecondOrderLinear", 0)
            model.mesh.setOrder(2)
            tags,xyz,_ = model.mesh.getNodes()
            nodes = np.empty((int(tags.max())+1,3), dtype=float)
            nodes[tags] = xyz.reshape(-1,3)
            cells = model.mesh.getElementsByType(9)[1].reshape(-1,6)
            corners, inv = np.unique(cells[:,:3], return_inverse=True)
            return nodes[corners], inv.reshape(-1,3), exact, nodes[cells[:,3:]]
        tags,xyz,_ = model.mesh.getNodes()
        remap = np.full(int(tags.max())+1,-1,dtype=np.int64)
        remap[tags] = np.arange(len(tags))
        triangles = remap[model.mesh.getElementsByType(2)[1]].reshape(-1,3)
        return xyz.reshape(-1,3), triangles, exact
    finally:
        gmsh.finalize()


def pack(points, faces, exact, mids=None):
    xyz = np.asarray(points,dtype="<f4")
    tri = np.asarray(faces,dtype="<u4")
    if len(tri)>1600000 or len(xyz)>1200000:
        raise ValueError("Surface mesh exceeds the live viewer limit")
    report = measure(xyz,tri)
    if (not report["closed_oriented_manifold"] or report["degenerate_triangles"] or
        report["signed_volume_mm3"] <= 0 or len(np.unique(xyz,axis=0)) != len(xyz)):
        raise ValueError("Surface mesh failed float32 topology or orientation checks")
    if exact <= 0 or abs(report["signed_volume_mm3"]/exact-1) > .005:
        raise ValueError("Surface mesh volume drift exceeds 0.5%")
    report["reference_volume_mm3"] = exact
    blob = struct.pack("<II",len(xyz),len(tri))+xyz.tobytes()+tri.tobytes()
    if mids is not None:
        mids = np.asarray(mids,dtype="<f4")
        if mids.shape != (len(tri),3,3) or not np.isfinite(mids).all():
            raise ValueError("Invalid surface interpolation samples")
        a = xyz[tri]
        b = np.roll(a,-1,axis=1)
        sag = np.linalg.norm(mids-(a+b)*.5,axis=2)
        report["max_midpoint_shift_mm"] = float(sag.max())
        report["max_relative_shift"] = float((sag/np.linalg.norm(b-a,axis=2)).max())
        if report["max_relative_shift"] > .4:
            raise ValueError("CAD edge interpolation deviates too far from the chord")
        blob += mids.tobytes()
    return blob,report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--segments",type=int,default=35)
    ap.add_argument("--minimum",type=float,default=.18)
    ap.add_argument("--maximum",type=float,default=1.28)
    ap.add_argument("--quadratic",action="store_true",help="Include CAD midside nodes for the viewer")
    args = ap.parse_args()
    if args.quadratic and args.output.suffix.lower() != ".bin":
        ap.error("--quadratic requires a .bin output")
    if args.output.suffix.lower() not in (".bin",".obj",".stl") or args.step.resolve()==args.output.resolve():
        ap.error("Choose a separate .bin, .obj or .stl output")
    mesh = generate(args.step,args.segments,args.minimum,args.maximum,quadratic=args.quadratic)
    points,tri,volume = mesh[:3]
    data,report = pack(*mesh)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as folder:
        dest = Path(folder)/args.output.name
        if dest.suffix.lower()==".bin":
            dest.write_bytes(data)
        elif dest.suffix.lower()==".obj":
            with dest.open("w",encoding="ascii") as file:
                np.savetxt(file,points.astype("<f4"),fmt="v %.9g %.9g %.9g")
                np.savetxt(file,tri+1,fmt="f %d %d %d")
        else:
            p = points.astype("<f4")[tri]
            n = np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
            facets = np.zeros(len(tri),dtype=[("n","<f4",3),("v","<f4",(3,3)),("attr","<u2")])
            facets["v"] = p
            facets["n"] = n/np.linalg.norm(n,axis=1,keepdims=True)
            dest.write_bytes(struct.pack("<80sI",b"Garnet CAD surface mm",len(tri))+facets.tobytes())
        os.replace(dest,args.output)
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":
    main()

