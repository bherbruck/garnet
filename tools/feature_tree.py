"""Rebuild a named CAD history on a fresh native Garnet session."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import subprocess

from record_tree import BUILD, ONE, MANY

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT/"bin"/"garnet-linux-x86_64"
FRAME = dict(origin=[0,0,0],x=[1,0,0],y=[0,1,0],z=[0,0,1])

class ModelError(Exception):
    pass

class Kernel:
    def __init__(self, binary=DEFAULT):
        self.proc=subprocess.Popen([str(Path(binary).resolve()),"--conformance"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf8")
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)
    def ask(self,cmd,**request):
        self.proc.stdin.write(json.dumps(dict(cmd=cmd,**request),allow_nan=False)+"\n")
        self.proc.stdin.flush()
        line=self.proc.stdout.readline()
        if not line:
            raise ModelError(f"adapter exited during {cmd}")
        reply=json.loads(line)
        if "ok" not in reply:
            raise ModelError(f"{cmd} {reply}")
        return reply["ok"]

def unit(v):
    n=math.hypot(*v)
    if not n>1e-12:
        raise ModelError("zero vector or parallel attachment reference")
    return [x/n for x in v]

def cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def frame_at(k,handles,plane):
    p=plane["point"]
    body=handles[plane["body"]]
    if "search" in plane:
        foot=k.ask("closest",s=body,points=[p])[0]
        if foot is None or math.dist(foot,p)>plane["search"]:
            raise ModelError("support moved beyond the search distance")
        p=foot
    zs=k.ask("normal",s=body,points=[p])[0]
    if zs is None:
        raise ModelError("attachment must identify one smooth face")
    z=unit(zs)
    if "normal" in plane and sum(a*b for a,b in zip(z,unit(plane["normal"]))) < 1.0-1e-8:
        raise ModelError("nearest support has the wrong orientation")
    if plane.get("reverse"):
        z=[-v for v in z]
    y=unit(cross(z,plane["reference"]))
    x=unit(cross(y,z))
    return dict(origin=p,x=x,y=y,z=z)

def substitute(value,params):
    if isinstance(value,str) and value.startswith("$"):
        return params[value[1:]]
    if isinstance(value,dict):
        return {k:substitute(v,params) for k,v in value.items()}
    if isinstance(value,list):
        return [substitute(v,params) for v in value]
    return value

def polygon(points):
    if len(points)<3:
        raise ModelError("a closed sketch requires three or more points")
    return [dict(line=[a,b]) for a,b in zip(points,points[1:]+points[:1])]

import math

def separated_previews(k, handles, solids, h):
    """Draw each native operand for a disjoint compound when no compound mesh is available."""
    def bounds(node):
        # Enclose circular arcs with their full disks. Check only two extrusions
        # with the same frame. A strict separating slab proves disjointness.
        if node.get("cmd")!="extrude" or "profile" not in node:
            return None
        edges=[e for ring in node["profile"] for e in ring]
        pts=[]
        for edge in edges:
            if "line" in edge:
                pts.extend(edge["line"])
            elif "arc" in edge:
                c=edge["arc"]["center"]
                r=edge["arc"]["radius"]
                pts.extend([[c[0]-r,c[1]-r],[c[0]+r,c[1]+r]])
            else:
                return None
        return [(min(t),max(t)) for t in zip(*pts)]
    x,y=solids
    if x.get("frame")!=y.get("frame"):
        return None
    a,b=bounds(x),bounds(y)
    if not a or not b or not any(min(u[1],v[1])+1e-7<max(u[0],v[0]) for u,v in zip(a,b)):
        return None
    try:
        if not math.isclose(k.ask("volume",s=h),sum(k.ask("volume",s=s) for s in handles),rel_tol=1e-10):
            return None
        return pack_preview([k.ask("mesh",s=s,tolerance=0.14) for s in handles])
    except ModelError:
        return None

def preview(k,h):
    """Optional native display data, independent of the model's validity."""
    try:
        groups=[k.ask("mesh",s=h,tolerance=0.14)]
    except ModelError:
        try:
            groups=k.ask("display",s=h,tolerance=0.14)["faces"]
        except ModelError:
            return None
    return pack_preview(groups)

def pack_preview(groups):
    xyz=[]
    tri=[]
    for face in groups:
        if len(tri)+len(face["triangles"])>96000 or len(xyz)+len(face["positions"])>96000:
            return None
        base=len(xyz)
        xyz.extend(face["positions"])
        tri.extend([[base+j for j in t] for t in face["triangles"]])
    if not tri:
        return None
    # Face-local indices can duplicate a seam. For display only, share
    # exactly equal coordinates. No tolerance welding or model edits.
    shared={}
    vertices=[]
    remap=[]
    for point in xyz:
        key=tuple(point)
        if key not in shared:
            shared[key]=len(vertices)
            vertices.append(point)
        remap.append(shared[key])
    return [vertices,[[remap[j] for j in t] for t in tri]]

def execute(k,document,*,stop=None,output=None,parameters=None,check=True,save_steps=False):
    params={**document.get("parameters",{}),**(parameters or {})}
    handles={}
    sketches={}
    source_nodes={}
    timeline=[]
    k.ask("reset")
    if document.get("constructive",False):
        k.ask("enable_constructive")
    if output:
        output.mkdir(parents=True,exist_ok=True)
    def save(name,h):
        data=k.ask("write_step",s=h)
        if not data.startswith("ISO-10303-21;"):
            raise ModelError("invalid STEP text")
        (output/(name+".step")).write_text(data,encoding="utf8")
    for node in document["nodes"]:
        name=node["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",name) or name in handles or name in sketches:
            raise ModelError(f"invalid or duplicate feature ID {name!r}")
        try:
            data=substitute(node,params)
            if document.get('preview') and node['cmd']=='extrude':
                source_nodes[name]=dict(data)
            data.pop("id")
            cmd=data.pop("cmd")
            row=dict(id=name,cmd=cmd,parents=[])
            if cmd=="sketch":
                sketch=data["profile"] if "profile" in data else [polygon(loop) for loop in data["loops"]]
                if "on" in data:
                    row["parents"].append(data["on"]["body"])
                    frame=frame_at(k,handles,data["on"])
                else:
                    frame=data.get("frame",FRAME)
                sketches[name]=dict(profile=sketch,frame=frame)
                row["frame"]=frame
            else:
                if cmd not in BUILD and cmd!="roundtrip":
                    raise ModelError(f"unknown modeling operation {cmd}")
                if "sketch" in data:
                    key=data.pop("sketch")
                    row["parents"].append(key)
                    data={**sketches[key],**data}
                if cmd in ("box","cylinder","cone","sphere","torus","extrude","revolve"):
                    data.setdefault("frame",FRAME)
                for key in sorted(data.keys() & ONE):
                    if isinstance(data[key],str):
                        row["parents"].append(data[key])
                        data[key]=handles[data[key]]
                    elif isinstance(data[key],int):
                        raise ModelError("use feature IDs instead of transient handles")
                for key in sorted(data.keys() & MANY):
                    row["parents"].extend(data[key])
                    data[key]=[handles[x] for x in data[key]]
                if cmd=="roundtrip":
                    h=k.ask("read_step",text=k.ask("write_step",s=data["s"]))
                else:
                    h=k.ask(cmd,**data)
                outputs=[(name,h)] if cmd!="split" else [(f"{name}.{i}",v) for i,v in enumerate(h)]
                row["solids"]=[]
                for ident,handle in outputs:
                    if type(handle) is not int:
                        raise ModelError("expected a solid handle")
                    handles[ident]=handle
                    if check:
                        issues=k.ask("check",s=handle)
                        if issues:
                            raise ModelError(f"native validation {issues}")
                        row["solids"].append(dict(id=ident,volume=k.ask("volume",s=handle),area=k.ask("area",s=handle)))
                    if output and save_steps:
                        save(ident,handle)
                    if document.get("preview") and (name==stop or save_steps) and len(outputs)==1:
                        row["preview"]=preview(k,handle)
                        if row["preview"] is None and cmd=="union" and all(node.get(key) in source_nodes for key in ("a","b")):
                            operands=[source_nodes[node[key]] for key in ("a","b")]
                            row["preview"]=separated_previews(k,[data["a"],data["b"]],operands,handle)
            timeline.append(row)
            if name==stop:
                break
        except (ModelError,KeyError,ValueError,TypeError) as error:
            raise ModelError(f"{name} {error}") from error
    if stop and (not timeline or timeline[-1]["id"]!=stop):
        raise ModelError(f"unknown rollback point {stop}")
    if output:
        result=next(reversed(handles),None) if stop else document.get("result",next(reversed(handles),None))
        if result:
            save("result",handles[result])
        (output/"timeline.json").write_text(json.dumps(dict(parameters=params,result=result,features=timeline),indent=2)+"\n",encoding="utf8")
    return timeline

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("program",type=Path)
    p.add_argument("--binary",type=Path,default=DEFAULT)
    p.add_argument("--out",type=Path)
    p.add_argument("--through",help="stop immediately after this feature")
    p.add_argument("--save-steps",action="store_true",help="export every intermediate solid as STEP")
    p.add_argument("--set",action="append",default=[],metavar="PARAMETER=JSON")
    p.add_argument("--case",help="case ID in a compressed history catalog")
    p.add_argument("--extract",type=Path,help="write a standalone editable history")
    args=p.parse_args()
    if args.case:
        with gzip.open(args.program,"rt",encoding="utf8") as stream:
            doc=next((x for x in map(json.loads,stream) if x["case"]==args.case),None)
        if not doc:
            p.error("no recorded construction for that case")
    else:
        doc=json.loads(args.program.read_text(encoding="utf-8-sig"))
    if args.extract:
        args.extract.write_text(json.dumps(doc,indent=2)+"\n",encoding="utf8")
        if not args.out:
            return
    params={}
    for item in args.set:
        key,value=item.split("=",1)
        if key not in doc.get("parameters",{}):
            p.error(f"unknown parameter {key}")
        params[key]=json.loads(value)
    try:
        with Kernel(args.binary) as k:
            result=execute(k,doc,output=args.out,stop=args.through,parameters=params,save_steps=args.save_steps)
        print(json.dumps(result,indent=2))
    except ModelError as exc:
        p.exit(1,f"Rebuild failed at {exc}\n")
if __name__=="__main__":
    main()
