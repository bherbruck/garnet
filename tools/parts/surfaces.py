"""Encode resolved construction frames and section curves for the offline viewer."""
from pathlib import Path
import base64
import json
import math
import struct
import subprocess
import tempfile
from . import analytic_view, vise_view

KINDS = ["box", "circle", "sphere", "custom", "transition", "revolve", "screw"]


def xyz(p):
    return [p[k] for k in "xyz"]


def shared(a, b):
    if (not a or b["op"] != "join" or a["op"] == "cut" or a.get("combine")
            or "sphere" in (a["kind"], b["kind"]) or a["chamfer"] > 0
            or (a["rim"] and a["edge"] != "bottom") or (b["rim"] and b["edge"] != "top")):
        return False
    separation = sum((b["center"][k]-a["center"][k])*a["z"][k] for k in "xyz")
    return (math.dist(xyz(a["z"]), xyz(b["z"])) < 1e-12 and
            abs(separation - .5*(a["height"]+b["height"])) < 1e-10)


def curve(spans):
    # Rational de Casteljau in homogeneous coordinates, as in loft.evaluate.
    for span in spans:
        poles = [(p["x"]*p["w"], p["y"]*p["w"], p["w"]) for p in span["points"]]
        count = 1 if len(poles)==2 else 48
        for i in range(count):
            u, q = i/count, poles
            while len(q)>1:
                q = [tuple(a*(1-u)+b*u for a,b in zip(s,t)) for s,t in zip(q,q[1:])]
            x, y, w = q[0]
            yield [x/w, y/w]*2


def encode(tools):
    rows, pairs, previous = [], [], None
    if not tools or len(tools)>256:
        return None
    for t in tools:
        kind = t["kind"]
        if kind not in KINDS or t.get("corner",0):
            return None
        start, speed = len(pairs), 1.
        if kind=="custom":
            pairs.extend(curve(t["spans"]))
        if kind=="transition":
            edges = [[a["x"],a["y"],b["x"],b["y"]] for a,b in zip(t["inlet"],t["outlet"])]
            pairs.extend(edges)
            travel = max(math.hypot(x-u,y-v) for x,y,u,v in edges)
            # Peak derivative of quintic smoothstep is 15/8.
            speed = math.hypot(1,1.875*travel/(t["height"]-t["neck"]-t["collar"]))
        if kind in ("revolve","screw"):
            pairs.extend(p*2 for p in t["profile"])
            if kind=="screw":
                speed = math.hypot(1,t["rise"]/min(r for r,_ in t["profile"]))
        n = len(pairs)-start
        if n>1024 or len(pairs)>27000:
            return None
        f = t.get("combine") or {}
        row = [v for k in ("center","x","y","z") for v in xyz(t[k])]
        row += [KINDS.index(kind),t["length"]/2,t["width"]/2,t["height"]/2,t["rim"],
                {"top":1,"bottom":-1,"both":0}[t["edge"]],t["chamfer"],
                t.get("neck",0),t.get("collar",0),speed,start,n,t.get("rise",0),
                t.get("angle",0),*t.get("clip",[0,0]),["base","join","cut"].index(t["op"]),
                t["blend"],t["bevel"],int(shared(previous,t)),(2 if f.get("cut") else 1) if f else 0,
                f.get("blend",0),f.get("bevel",0),0]
        if len(row)!=36:
            raise ValueError("Unexpected primitive record size")
        rows.extend(row)
        previous = t
    rows.extend(q for pair in pairs for q in pair)
    return dict(count=len(tools), data=base64.b64encode(struct.pack(f"<{len(rows)}f",*rows)).decode())


def resolve(h, exe):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/"plan.json"
        source = Path(tmp)/"input.json"
        source.write_text(json.dumps(h), encoding="utf8")
        subprocess.run([str(exe), "--resolve", str(source), str(out)], check=True)
        return json.loads(out.read_bytes())["features"]


def controls(h, tools, exe):
    # Preserve the owner of the last applicable modifier at this rollback.
    active = h["features"][:h.get("stop") or None]
    source = {f["id"]:i for i,f in enumerate(active)}
    accents = {(f["anchor"],f["kind"]):i for i,f in enumerate(active) if f["op"]=="finish"}
    labels = {"blend":"Joint fillet","bevel":"Bevel","rim":"Rim fillet","chamfer":"Chamfer"}
    out = []
    for j,t in enumerate(tools):
        for field,slot in [("rim",16),("chamfer",18),("blend",29),("bevel",30),("blend",33),("bevel",34)]:
            owner = t if slot<32 else t.get("combine")
            if not owner or not owner.get(field) or not owner.get("id"):
                continue
            name = owner["id"]
            i = accents.get((name,"seam" if field=="blend" else field),source[name])
            if not active[i].get(field):
                continue
            value = owner[field]
            label = "Bore fillet" if field=="blend" and owner.get("op")=="cut" else labels[field]
            limit = max(2*value, value+1)
            w = min(t["length"],t["width"] or t["length"])
            if field=="rim":
                limit = min(limit,.495*min(w,t["height"]),t["height"]-t["chamfer"]-.01)
            elif field=="chamfer":
                limit = min(limit, t["length"]-.01, t["height"]-t["rim"]-.01)
            elif slot<32:
                limit = min(limit,.5*w)
            # A chamfer datum translates linearly by (-d/2,0,-d/2).
            # Resolve a second placement to include indirect dependants.
            motion = []
            if field=="chamfer" and any(f.get("anchor")==name and f.get("face")=="chamfer" for f in active):
                import copy
                other=copy.deepcopy(h)
                other["features"][i][field]=value*.99
                moved=resolve(other,exe)
                for k,(a,b) in enumerate(zip(tools,moved)):
                    for axis,(u,v) in enumerate(zip(xyz(a["center"]),xyz(b["center"]))):
                        if abs(u-v)>1e-9:
                            motion.append([36*k+axis,u,(u-v)/(.01*value)])
            out.append(dict(name=name,label=label,i=i,field=field,slot=36*j+slot,
                            value=value,limit=max(value,round(limit,3)),motion=motion))
    return out


def compile_history(path, exe):
    h=json.loads(path.read_bytes())
    if isinstance(h,list):
        return encode(vise_view.analytic(h))
    if "nodes" in h:
        tools=analytic_view.analytic(h)
        out=encode(tools)
        if out:
            out["controls"]=[dict(name="Boss",label="Rim fillet",field="radius",slot=52,i=i,
                                  value=f["radius"],limit=4,motion=[]) for i,f in enumerate(h["nodes"])
                             if f["cmd"]=="fillet"]
        return out
    if "features" not in h or not exe:
        return None
    tools=resolve(h,exe)
    out=encode(tools)
    if out:
        out["controls"]=controls(h,tools,exe)
    return out
