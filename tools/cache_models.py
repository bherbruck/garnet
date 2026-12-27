"""Rebuild a browsable cache from the kernel's own upstream BRep Bench outputs.

Linux: python3 tools/cache_models.py export OUT --upstream path/to/brep-bench
OCCT: python tools/cache_models.py mesh OUT
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path
import os
import json
import hashlib
import subprocess
import sys
import struct


def export(args):
    sys.path.insert(0,str(args.upstream.resolve()/'harness'))
    import suite
    exe=args.binary.resolve(strict=True)
    args.out.mkdir(exist_ok=True,parents=True)
    def job(c):
        ident=c["id"]
        base=args.out/ident
        base.parent.mkdir(exist_ok=True,parents=True)
        step=base.with_suffix(".step")
        stl=base.with_suffix(".stl")
        env=os.environ.copy()
        env.pop("BREP_BENCH_PARAMS",None)
        for p in (stl,step):
            if p.exists():
                raise FileExistsError(p)
        if c["family"]:
            env["BREP_BENCH_PARAMS"]=json.dumps(c["family"].public)
        proc=subprocess.run([exe,"--bench",ident,stl,step],env=env,capture_output=True,timeout=60)
        row=dict(id=ident,code=proc.returncode,step=step.is_file(),stl=stl.is_file())
        if not (row["step"] or row["stl"]):
            print(ident,proc.returncode,proc.stdout[:120],proc.stderr[:120],flush=True)
        return row
    cases=[c for c in suite.cases() if c["expect"] is not None]
    print(len(cases),"source cases",flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        rows=list(executor.map(job,cases))
    data=dict(binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),cases=rows)
    (args.out/"native.json").write_text(json.dumps(data,indent=2))
    print(len(rows),sum(r['step'] for r in rows),sum(r['stl'] for r in rows))


def stl_count(path):
    with path.open("rb") as f:
        f.seek(80)
        n=struct.unpack("<I",f.read(4))[0]
        if not n or path.stat().st_size!=84+50*n:
            raise ValueError("Not a complete binary STL")
        return n


def normalize_stl(path):
    """Repack the kernel's ASCII facets as little-endian binary STL."""
    with path.open('rb') as src:
        if src.read(6)!=b'solid ':
            return stl_count(path)
        src.seek(0)
        tmp=path.with_suffix('.stl.part')
        n=0
        with tmp.open('wb') as dest:
            dest.write(b'Garnet native mesh'.ljust(80,b' ')+bytes(4))
            fields=[]
            for line in src:
                tokens=line.split()
                if not tokens:
                    continue
                if tokens[0]==b'facet':
                    if fields or tokens[1]!=b'normal':
                        raise ValueError("Malformed normal")
                    fields=list(map(float,tokens[2:]))
                elif tokens[0]==b'vertex':
                    fields.extend(map(float,tokens[1:]))
                elif tokens[0]==b'endfacet':
                    dest.write(struct.pack('<12fH',*fields,0))
                    fields=[]
                    n+=1
            if fields or not n:
                raise ValueError("Incomplete STL")
            dest.seek(80)
            dest.write(struct.pack('<I',n))
    stl_count(tmp)
    tmp.replace(path)
    return n


def structured(step, method):
    """Sample the exact STEP control nets or circular edge loops, avoiding
    OCCT's large transfer and triangulation cost on dense structured faces.
    This specialized reader accepts Garnet's untrimmed Bezier strips and
    its axis-aligned perforated plate writer, not arbitrary STEP files.
    """
    import math
    import re
    import numpy as np
    out=step.with_suffix(".stl")
    temp=step.with_suffix(".binary.tmp")
    text=step.read_text(encoding="ascii")
    points={int(i):tuple(map(float,coord.split(','))) for i,coord in
            re.findall(r"#(\d+)=CARTESIAN_POINT\('',\(([^()]+)\)\);",text)}
    count=0
    volume=0.
    with temp.open('wb') as stream:
        stream.write(b"Garnet STEP tessellation".ljust(80,b' ')+bytes(4))

        def triangle(a,b,c):
            nonlocal count,volume
            xyz=np.stack(np.broadcast_arrays(a,b,c),axis=-2).reshape(-1,3,3)
            normals=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
            norm=np.linalg.norm(normals,axis=-1)
            if not np.isfinite(norm).all() or np.any(norm<=0):
                raise ValueError("Invalid triangle")
            volume+=np.einsum("ij,ij->",normals,xyz[:,0])/6
            data=np.zeros(len(xyz),dtype=[("n","<f4",(3,)),("v","<f4",(3,3)),("c","<u2")])
            data["v"]=xyz
            data["n"]=normals/norm[:,None]
            stream.write(data.tobytes())
            count+=len(data)

        def quad(a,b,c,d):
            triangle(a,b,c)
            triangle(a,c,d)

        if method=="STEP spline strips":
            # Consecutive degree-p Bezier patches share one pole row.
            # The first and last V boundaries terminate on planar caps.
            nets=re.findall(r"#(\d+)=B_SPLINE_SURFACE_WITH_KNOTS\('',(\d+),(\d+),\((.*?)\),\.UNSPECIFIED\.,\.F\.,\.F\.,\.F\.,\((.*?)\),\((.*?)\),",text)
            if not nets or text.count("=ADVANCED_FACE(")!=len(nets)+2 or text.count("=PLANE(")!=2:
                raise ValueError("Expected one closed set of spline strips")
            strips=[]

            def sample(net,axis,degree,mults,samples):
                multiplicities=list(map(int,mults.split(',')))
                spans=len(multiplicities)-1
                if multiplicities!=[degree+1]+[degree]*(spans-1)+[degree+1]:
                    raise ValueError("Non-Bezier knot vector")
                p=np.moveaxis(net,axis,0)
                if len(p)!=spans*degree+1:
                    raise ValueError("Inconsistent pole count")
                t=np.arange(samples,dtype=float)/samples
                weights=np.stack([math.comb(degree,i)*(1-t)**(degree-i)*t**i for i in range(degree+1)],axis=1)
                pieces=[np.einsum("ij,jkl->ikl",weights,p[j:j+degree+1]) for j in range(0,len(p)-1,degree)]
                return np.moveaxis(np.concatenate([*pieces,p[-1:]],axis=0),0,axis)

            for sid,du,dv,rows,mu,mv in nets:
                if not re.search(r"=ADVANCED_FACE\('',\(#\d+\),#"+sid+r",\.T\.\);",text):
                    raise ValueError("Unexpected spline orientation")
                grid=np.array([[points[int(i)] for i in re.findall(r"#(\d+)",row)] for row in re.findall(r"\(([^()]+)\)",rows)])
                xyz=sample(sample(grid,0,int(du),mu,14),1,int(dv),mv,16)
                strips.append(xyz)
            for i,strip in enumerate(strips):
                if not np.allclose(strip[0],strips[i-1][-1],atol=1e-7,rtol=0):
                    raise ValueError("Disconnected strips")
            xyz=np.concatenate([s[:-1] for s in strips])
            nxt=np.roll(xyz,-1,axis=0)
            quad(xyz[:,:-1],nxt[:,:-1],nxt[:,1:],xyz[:,1:])
            for end in [0,-1]:
                ring=xyz[:,end]
                if np.ptp(ring[:,2])>1e-7:
                    raise ValueError("Non-planar end loop")
                a,b=(ring,nxt[:,end]) if end else (nxt[:,end],ring)
                center=ring.mean(axis=0)
                if np.any(np.cross(a-center,b-center)[:,2]*(1 if end else -1)<=0):
                    raise ValueError("No valid fan at cap")
                triangle(center,a,b)
        elif method=="STEP drill grid":
            # Each cylinder appears between a matched pair of circular
            # loops. Partition the two planes on grid midlines and share
            # each polygonal trim with the straight through wall.
            axes={int(k):points[int(v)] for k,v in re.findall(r"#(\d+)=AXIS2_PLACEMENT_3D\('',#(\d+),",text)}
            def circles(kind):
                return [(axes[int(i)],float(r)) for i,r in re.findall("="+kind+r"\('',#(\d+),([^()]+)\);",text)]
            cylinders=circles("CYLINDRICAL_SURFACE")
            loops=circles("CIRCLE")
            if not cylinders or len(loops)!=len(cylinders)*2 or text.count("=ADVANCED_FACE(")!=len(cylinders)+6:
                raise ValueError("Unsupported perforation topology")
            low,high=sorted(set(xyz[2] for xyz,r in loops))
            if set(loops)!={((x,y,z),r) for (x,y,_),r in cylinders for z in (low,high)}:
                raise ValueError("Mismatched bore planes")
            pts=np.array(list(points.values()))
            keys=np.array([p for p,r in cylinders])
            x,y=np.unique(keys[:,0]),np.unique(keys[:,1])
            if len(x)*len(y)!=len(cylinders) or len(set(map(tuple,keys)))!=len(cylinders):
                raise ValueError("Incomplete grid")

            def limits(axis,values):
                return np.r_[pts[:,axis].min(),(values[:-1]+values[1:])/2,pts[:,axis].max()]

            xlim,ylim=limits(0,x),limits(1,y)
            z=np.array([0.,0.,high-low])
            n=16
            theta=np.arange(n)*(2*math.pi/n)-3*math.pi/4
            directions=np.column_stack([np.cos(theta),np.sin(theta),np.zeros(n)])
            for start in range(0,len(cylinders),128):
                group=cylinders[start:start+128]
                base=np.array([p for p,r in group])
                base[:,2]=low
                radii=np.array([r for p,r in group])
                ix,iy=np.searchsorted(x,base[:,0]),np.searchsorted(y,base[:,1])
                left,right=xlim[ix],xlim[ix+1]
                bottom,top=ylim[iy],ylim[iy+1]
                if np.any(np.minimum.reduce([base[:,0]-left,right-base[:,0],base[:,1]-bottom,top-base[:,1]])<=radii):
                    raise ValueError("Drill reaches cell boundary")
                rim=base[:,None,:]+radii[:,None,None]*directions
                nxt=np.roll(rim,-1,axis=1)
                quad(rim,rim+z,nxt+z,nxt)
                zl=base[:,2]
                corners=[np.column_stack([x0,y0,zl]) for x0,y0 in [(left,bottom),(right,bottom),(right,top),(left,top)]]
                for i,mask in enumerate([iy==0,ix==len(x)-1,iy==len(y)-1,ix==0]):
                    a,b=corners[i],corners[(i+1)%4]
                    if mask.any():
                        quad(a[mask],b[mask],b[mask]+z,a[mask]+z)
                    lo=i*n//4
                    mid=lo+n//8
                    stop=lo+n//4
                    triangle(a,rim[:,mid],b)
                    triangle(a+z,b+z,rim[:,mid]+z)
                    for center,span in [(a,slice(lo,mid)),(b,slice(mid,stop))]:
                        triangle(center[:,None,:],rim[:,span],nxt[:,span])
                        triangle(center[:,None,:]+z,nxt[:,span]+z,rim[:,span]+z)
        else:
            raise ValueError(method)
        if not volume>0:
            raise ValueError("Non-positive signed volume")
        stream.seek(80)
        stream.write(struct.pack("<I",count))
    stl_count(temp)
    temp.replace(out)
    return count


def render(step):
    out=step.with_suffix(".stl")
    ident=step.relative_to(step.parents[1]).with_suffix('').as_posix()
    try:
        if out.exists():
            return ident,"existing",stl_count(out)
        direct={"swept/fine-thread-with-sharp-crests":"STEP spline strips",
                "scale/plate-drilled-with-ten-thousand-holes":"STEP drill grid"}
        if ident in direct:
            return ident,direct[ident],structured(step,direct[ident])
        if b"CSG_SHAPE_REPRESENTATION" in step.read_bytes():
            return ident,"csg",0
        from OCP.STEPControl import STEPControl_Reader
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.StlAPI import StlAPI_Writer
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        reader=STEPControl_Reader()
        if int(reader.ReadFile(str(step)))!=1 or not reader.TransferRoots():
            raise RuntimeError("OCCT transfer failed")
        shape=reader.OneShape()
        box=Bnd_Box()
        BRepBndLib.Add_s(shape,box,False)
        size=box.SquareExtent()**.5
        if not size>0:
            raise ValueError("Empty shape")
        tess=BRepMesh_IncrementalMesh(shape,max(size*0.0007,1e-7),False,0.20,False)
        if not tess.IsDone():
            raise ValueError("Meshing failed")
        temp=out.with_suffix(".stl.tmp")
        writer=StlAPI_Writer()
        writer.ASCIIMode=False
        if not writer.Write(shape,str(temp)):
            raise ValueError("STL write failed")
        n=stl_count(temp)
        temp.replace(out)
        return ident,"occt",n
    except Exception as e:
        return ident,str(e),0


def meshes(args):
    steps=sorted(args.out.resolve().glob("*/*.step"))
    rows={}
    for path in args.out.glob('*/*.stl'):
        if not path.with_suffix('.step').exists():
            rows[path.relative_to(args.out).with_suffix('').as_posix()]={"method":"native","triangles":normalize_stl(path)}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for ident,method,n in pool.map(render,steps):
            if not n:
                print(ident,method,flush=True)
            rows[ident]={"method":method,"triangles":n}
            if len(rows)%50==0:
                print(len(rows),"processed",flush=True)
    (args.out/"previews.json").write_text(json.dumps(rows,indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('export','mesh'))
    parser.add_argument('out',type=Path)
    parser.add_argument('--upstream',type=Path)
    parser.add_argument('--binary',type=Path,default=Path(__file__).resolve().parents[1]/'bin'/'garnet-linux-x86_64')
    parser.add_argument('--jobs',type=int,default=5)
    args=parser.parse_args()
    if args.action=='export':
        export(args)
    else:
        meshes(args)


if __name__=="__main__":
    main()



