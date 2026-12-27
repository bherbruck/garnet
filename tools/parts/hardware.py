#!/usr/bin/env python3
"""Three editable workshop solids. All features and mesh evaluation are native Garnet.

python3 tools/parts/hardware.py --exe bin/garnet-linux-x86_64 --out /tmp/hardware --seed 42
Dimensions in millimetres. Design studies, without load or speed ratings.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import subprocess
import tempfile


def point(x=0, y=0, z=0):
    return dict(x=x, y=y, z=z)


def polar(angle, radius=1, z=0):
    return point(radius*math.cos(angle), radius*math.sin(angle), z)


def span(*p):
    return dict(points=[dict(x=x, y=y, w=w[0] if w else 1) for x, y, *w in p])


def rounded(a, b, r):
    """Rectangle with exact rational quarter-arcs, including obround slots."""
    w = math.sqrt(0.5)
    output = []
    for p, q, u, v in [((a,b-r),(a,b,w),(a-r,b),(r-a,b)),
                       ((r-a,b),(-a,b,w),(-a,b-r),(-a,r-b)),
                       ((-a,r-b),(-a,-b,w),(r-a,-b),(a-r,-b)),
                       ((a-r,-b),(a,-b,w),(a,r-b),(a,b-r))]:
        output.append(span(p,q,u))
        if u != v:
            output.append(span(u,v))
    return output


def feature(name, op, kind="circle", **params):
    return dict(id=name, op=op, kind=kind, **params)


def pulley(rng):
    """Both belts run on cylindrical lands between rounded retaining flanges."""
    pitch = 1.65
    shaft = rng.choice([12, 14, 16])
    ports = rng.choice([6, 8])
    width = rng.choice([9, 10, 11])
    lift = width+4
    tools = [
        feature("lower-flange","base",length=86,height=4.8,rim=1.45),
        feature("slow-land","join",length=70,height=lift,at=point(z=lift/2),blend=1.35),
        feature("middle-flange","join",length=86,height=4.8,at=point(z=lift),rim=1.45,blend=1.25),
        feature("fast-land","join",length=37,height=lift,at=point(z=1.5*lift),blend=1.45),
        feature("upper-flange","join",length=48,height=4.8,at=point(z=2*lift),rim=1.35,blend=1.15),
        feature("collar","join",length=29,height=10,at=point(z=2*lift+4),rim=1.8,edge="top",blend=1.3),
        feature("shaft","cut",length=shaft,height=64,at=point(z=lift),bevel=1.0),
        feature("parallel-key","cut","box",length=6,width=5,height=64,at=point(shaft/2,0,lift),bevel=.55),
    ]
    air = [point(z=z) for z in range(-3,2*lift+10)] + [point(shaft/2+1,0,lift)]
    stock = [point(-11,0,2*lift+6), point(16,0,1.5*lift), point(19,0,lift/2)]
    for i in range(ports):
        angle = math.tau*(i+.5)/ports
        tools.append(feature(f"balance-{i+1}","cut",length=6.6,height=lift+14,
                             at=polar(angle,29.5,lift/2),bevel=.75))
        air.extend(polar(angle,29.5,z) for z in range(-3,lift+4))
        stock.append(polar(angle,24,lift/2))
    return dict(pitch=pitch, features=tools), air, stock, 1+ports


def indexer(rng):
    """Six swept webs connect the hub to a pierced indexing rim."""
    pitch = 1.45
    stops = rng.choice([18, 24, 30])
    bore = rng.choice([17, 18, 19])
    sweep = rng.uniform(9, 12)
    tools = [
        feature("ring","base",length=110,height=7,rim=1.35),
        feature("register","join",length=42,height=9,at=point(z=4),rim=1.35,edge="top",blend=1.55),
        feature("spindle","cut",length=bore,height=30,bevel=1.0),
    ]
    # Closed cubic profile in radial and circumferential coordinates.
    window = [
        span((-9,-4),(-9,-10),(-4,-14),(1,-14)),
        span((1,-14),(4,-14),(8,-10),(8,-6)),
        span((8,-6),(8,1),(4,sweep),(0,sweep+2)),
        span((0,sweep+2),(-3,sweep+3.5),(-6,sweep),(-6,6)),
        span((-6,6),(-6,2),(-9,1),(-9,-4)),
    ]
    air = [point(z=z) for z in range(-4,10)]
    stock = [point(0,12,5)]
    for i in range(6):
        a = i*math.tau/6
        tools.append(feature(f"web-window-{i+1}","cut","custom",
                             at=polar(a,32),ref=polar(a),spans=window,height=18,blend=.95))
        tools.append(feature(f"bolt-{i+1}","cut",at=polar(a,15.5),length=5.4,height=30,bevel=.8))
        air.extend(polar(a,15.5,z) for z in range(-4,10))
        air.append(polar(a,32))
        stock.append(polar(a+math.pi/6,32))
    for i in range(stops):
        a = i*math.tau/stops
        tools.append(feature(f"detent-{i+1}","cut",at=polar(a,48.5),length=5.6,
                             height=18,bevel=.75))
        air.extend(polar(a,48.5,z) for z in (-3,0,3))
        stock.append(polar(a+math.pi/stops,48.5))
    return dict(pitch=pitch,features=tools), air, stock, 13+stops


def clevis(rng):
    """The two ears share one pivot axis and carry outward bearing pads."""
    pitch = 1.42
    lift = rng.choice([28, 30, 32])
    diameter = rng.choice([12, 14, 16])
    gap = rng.choice([16, 18, 20])
    axis = point(0,-1,0)
    w = math.sqrt(.5)
    arch = [
        span((-20,1-lift),(20,1-lift)),
        span((20,1-lift),(20,11-lift),(15,-8),(15,0)),
        span((15,0),(15,15,w),(0,15)),
        span((0,15),(-15,15,w),(-15,0)),
        span((-15,0),(-15,-8),(-20,11-lift),(-20,1-lift)),
    ]
    tools = [feature("sole","base","custom",spans=rounded(46,32,10),height=11,rim=2.6)]
    stock = [point(0,0,0)]
    air = [point(0,y,lift) for y in range(-30,31)]
    air.extend(point(0,0,z) for z in range(7,lift+10))
    for sign, side in [(-1,"near"),(1,"far")]:
        ear = sign*(gap/2+5.5)
        tools.append(feature(side+"-lug","join","custom",spans=arch,height=11,axis=axis,
                             at=point(0,ear,lift),rim=2.0,blend=3.1))
        tools.append(feature(side+"-boss","join",length=23,height=7,axis=axis,
                             at=point(0,ear+sign*6.5,lift),rim=1.25,blend=1.2))
        stock.extend([point(0,ear,10),point(-11,ear,lift),point(0,ear,lift+11)])
        for i in (-1,1):
            x, y = 33*i, sign*19
            tools.append(feature(f"{side}-slot-{i+2}","cut","custom",at=point(x,y),
                                 spans=rounded(7,4,4),height=30,bevel=1.2))
            air.extend(point(x+dx,y,z) for dx in (-3,0,3) for z in (-5,0,5))
    tools.append(feature("pin","cut",length=diameter,height=74,axis=axis,at=point(z=lift),bevel=1.1))
    return dict(pitch=pitch,features=tools), air, stock, 6



def dump(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8")


def native(exe, mode, src, dst):
    p = subprocess.run([exe,mode,src,dst], text=True,capture_output=True)
    if p.returncode:
        raise ValueError(f"{mode} failed at {src.name}: {p.stdout} {p.stderr}")
    return p.stdout


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--seed",type=int,default=42)
    args = cli.parse_args()
    exe = args.exe.resolve()
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    items, checks = [], []
    for name, design, title, color, view, text in [
        ("pulley",pulley,"Two-speed flat belt pulley","#CF863C",[-49,31],
         "The keyed bore drives both belt lands. Rounded flanges guide the belt and evenly spaced holes lighten the larger stage."),
        ("indexer",indexer,"Rotary indexing wheel","#3A8BAC",[-68,55],
         "A six-bolt register locates the wheel. Swept windows lighten the web inside the detent ring."),
        ("clevis",clevis,"Double-ear pivot bracket","#D86440",[-42,28],
         "Four mounting slots position the foot. Two arched ears share a transverse pivot bore with reinforced bearing faces."),
    ]:
        history, air, stock, holes = design(random.Random(args.seed))
        path = out/(name+".json")
        dump(path,dict(history,probes=air+stock))
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp)/"signs.json"
            native(exe,"--probe",path,report)
            values = json.loads(report.read_text())
        if len(values)!=len(air)+len(stock) or min(values[:len(air)])<=0 or max(values[len(air):])>=0:
            raise ValueError(f"{name} probe failure {values}")
        metrics = native(exe,"--refine",path,out/(name+".obj"))
        print(name, metrics.strip(), flush=True)
        got = re.search(r"volume: ([^,]+), area: ([^,]+), shells: (\d+), euler: (-?\d+)", metrics)
        if not got or int(got[3])!=1 or int(got[4])!=2-2*holes or float(got[1])<=0:
            raise ValueError(f"{name} expected a single shell with {holes} passages")
        part = dict(name=title, obj=name+".obj", history=path.name, color=color, explode=[0,0,0])
        items.append(dict(name=title, camera=view, description=text, parts=[part]))
        checks.append(dict(name=name, seed=args.seed, probes=len(values), passages=holes,
                           volume_mm3=float(got[1]), area_mm2=float(got[2]), euler=int(got[4])))
    dump(out/"manifest.json",dict(items=items))
    dump(out/"hardware-checks.json",checks)


if __name__ == "__main__":
    main()
