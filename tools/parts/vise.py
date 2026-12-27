#!/usr/bin/env python3
"""Seeded twin-rail machinist's vise. Requires only Python 3 and Garnet.

python3 tools/parts/vise.py --exe bin/garnet-linux-x86_64 --out /tmp/vise --seed 42
Each saved history replays against a fresh --conformance session, in order.
Dimensions are millimetres. This concept model omits fasteners and tolerancing
of the assembly. The retaining compound is omitted. The thread pair has real helical flanks.
"""
import argparse
import json
import math
import random
import subprocess
from pathlib import Path

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def frame(origin, x=X, y=Y, z=Z):
    return dict(origin=origin, x=x, y=y, z=z)


def axial(x, y, z):
    return frame((x, y, z), Y, Z, X)


def polygon(points):
    return [dict(line=[a, b]) for a, b in zip(points, points[1:] + points[:1])]


def bore(y, z, r):
    return [dict(arc=dict(center=[y, z], radius=r, start=0, sweep=-math.tau))]


def plate(dx, dy, r):
    loop = []
    for i, (x, y) in enumerate([(dx-r, dy-r), (r-dx, dy-r),
                                (r-dx, r-dy), (dx-r, r-dy)]):
        angle = i*math.pi/2
        loop.append(dict(arc=dict(center=[x, y], radius=r, start=angle, sweep=math.pi/2)))
        loop.append(dict(line=[[(dx-r, dy), (-dx, dy-r), (r-dx, -dy), (dx, r-dy)][i],
                               [(r-dx, dy), (-dx, r-dy), (dx-r, -dy), (dx, dy-r)][i]]))
    return loop


def clipped(dx, z0, z1, c):
    return polygon([(-dx, z0), (dx, z0), (dx, z1-c), (dx-c, z1),
                    (c-dx, z1), (-dx, z1-c)])


def extrude(f, depth, *loops):
    return [dict(cmd="extrude", frame=f, height=depth, profile=loops)]


def turned(f, path):
    return [dict(cmd="revolve", frame=f, angle=math.tau, profile=[polygon(path)])]


def thread(x0, x1, z, pitch, phase, profile):
    # A common axial phase locks the two helices to the same lead. Sweep
    # past both clipping planes so the exported ends are complete sections.
    start = phase + pitch * (math.floor((x0-phase)/pitch)-2)
    turns = math.ceil((x1-start)/pitch)+1
    return [dict(cmd="screw", frame=axial(start, 0, z), rise=pitch/math.tau,
                 angle=math.tau*turns, profile=[polygon(profile)]),
            dict(cmd="cylinder", frame=axial(x0, 0, z), height=x1-x0, radius=10),
            dict(cmd="intersection", a=1, b=2)]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def audit(mesh, expected):
    p, tris = mesh["positions"], mesh["triangles"]
    n = len(p)
    require(len(set(map(tuple, p))) == n, "Duplicate position")
    edges = set()
    volume = 0
    for i, j, k in tris:
        require(0 <= min(i,j,k) and max(i,j,k)<n, "Bad index")
        for a, b in ((i,j),(j,k),(k,i)):
            require(a != b and a*n+b not in edges, "Degenerate or repeated directed edge")
            edges.add(a*n+b)
        x, y, z = p[i]
        u, v, w = p[j]
        a, b, c = p[k]
        area2 = math.hypot((v-y)*(c-z)-(w-z)*(b-y),
                           (w-z)*(a-x)-(u-x)*(c-z), (u-x)*(b-y)-(v-y)*(a-x))
        require(area2 > 1e-10, "Degenerate triangle")
        volume += x*(v*c-w*b) + y*(w*a-u*c) + z*(u*b-v*a)
    require(all((e%n)*n+e//n in edges for e in edges), "Open edge")
    volume /= 6
    require(expected>0 and abs(volume/expected-1)<0.02, f"Volume {volume} vs {expected}")
    return dict(triangles=len(tris), volume_mm3=expected, mesh_volume_mm3=volume,
                euler=n-len(edges)//2+len(tris),
                bounds=[[min(values),max(values)] for values in zip(*p)])


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def build(exe, out, name, label, color, explode, history):
    handle = len(history)
    cmds = history+[dict(cmd="check",s=handle),dict(cmd="volume",s=handle),
                    dict(cmd="mesh",s=handle,tolerance=0.025)]
    proc = subprocess.run([str(exe),"--conformance"], text=True, check=True,
                          input="".join(json.dumps(c)+"\n" for c in cmds), stdout=subprocess.PIPE)
    results = [json.loads(line) for line in proc.stdout.splitlines()]
    require(len(results)==len(cmds), name+" incomplete response")
    for cmd, response in zip(cmds, results):
        require("ok" in response, f"{name} {cmd['cmd']} rejected {response.get('err')}")
    require(results[-3]["ok"]==[], name+" invalid solid")
    mesh = results[-1]["ok"]
    audit_info = audit(mesh, results[-2]["ok"])
    print(name, audit_info["triangles"], "triangles", flush=True)
    save(out/(name+".json"), cmds)
    with (out/(name+".obj")).open("w", encoding="ascii") as obj:
        for x,y,z in mesh["positions"]:
            obj.write(f"v {x:.12g} {y:.12g} {z:.12g}\n")
        for a,b,c in mesh["triangles"]:
            obj.write(f"f {a+1} {b+1} {c+1}\n")
    return dict(name=label, color=color, obj=name+".obj", explode=explode,
                history=name+".json"), audit_info

def generate(exe, out, seed):
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    gap = rng.randint(26, 40)
    width = rng.randint(36, 42)
    rail = width-12
    z = rng.randint(25, 28)
    tip = z+38
    pitch = rng.choice([9.0, 9.5, 10.0])
    tilt = math.radians(rng.randint(14, 19))
    chamfer = rng.randint(3, 6)
    radius = rng.choice([6, 7, 8])
    mount_r = rng.choice([4.0, 4.5])
    fixed = -46
    pad = 5
    jaw = fixed+2*pad+gap
    back = jaw+23
    support = 51
    end = 70
    hub = end+gap+13
    lever_half = 55
    shift = rng.randint(-3,3)
    blue = "#204E67"
    grey = "#5E7B8D"
    steel = "#C5D5DC"
    brass = "#E2A847"
    charcoal = "#33404D"
    coral = rng.choice(["#F3693C", "#F28427", "#ED5136"])
    parts, audits = [], {}

    def part(name, label, color, explode, history):
        item, info = build(exe, out, name, label, color, explode, history)
        parts.append(item)
        audits[name] = info

    # Specify positive radial gaps for the unmodeled retaining compound.
    # Equal-radius solids with different angular meshes can cross at facets.
    guide_fit = 0.04
    bond = 0.06
    shaft_radius = 6.0-bond
    carrier_radius = 8.6+bond

    # Rounded mounting flange and three transverse pairs of bolt holes.
    holes = [bore(x, y, mount_r) for x in (-70,0,70)
             for y in (-width-10, width+10)]
    part("bed", "Six-hole mounting bed", blue, (0,0,-26),
         extrude(frame((0,0,0)), 9, plate(82,width+20,radius), *holes))

    # The paired jaw castings share a stepped side profile and replaceable
    # grip pattern. The moving block runs on both turned guide shafts.
    pilot = width-9
    bolt = tip-10
    shoulder = z+12
    head = polygon([(-width+4,9), (width-4,9), (width-4,shoulder),
                    (width,shoulder+4), (width,tip-chamfer),
                    (width-chamfer,tip), (chamfer-width,tip),
                    (-width,tip-chamfer), (-width,shoulder+4),
                    (4-width,shoulder)])
    pilots = [bore(y,bolt,2.55) for y in (-pilot,pilot)]

    def guides(r):
        return [bore(y,z,r) for y in (-rail,rail)]

    part("fixed", "Stationary jaw", blue, (-45,0,18),
         extrude(axial(-70,0,0),24,head,*guides(5+guide_fit),*pilots))
    part("slide", "Sliding jaw", coral, (0,0,44),
         extrude(axial(jaw,0,0),23,head,*guides(5.18),*pilots))
    part("bridge", "Thread carrier", blue, (30,0,24),
         extrude(axial(support,0,0),end-support,clipped(width-4,9,z+16,chamfer),
                 *guides(5+guide_fit),bore(0,z,carrier_radius)))

    liner = polygon([(-width,tip-17), (3-width,tip-20),
                     (width-3,tip-20), (width,tip-17),
                     (width,tip-3), (width-3,tip), (3-width,tip), (-width,tip-3)])
    part("heel", "Fixed steel liner", steel, (-16,0,39),
         extrude(axial(fixed,0,0),pad,liner,*pilots))
    part("toe", "Moving steel liner", steel, (-11,0,58),
         extrude(axial(jaw-pad,0,0),pad,liner,*pilots))

    for sign, name in ((-1, "front"), (1, "rear")):
        part(name, name.capitalize()+" ground guide", steel, (0,sign*38,6),
             turned(axial(-72,sign*rail,z),
                    [(0,0),(4,0),(5,1),(5,142),(6.4,142),(7.2,142.8),
                     (7.2,145),(6.5,146),(0,146)]))

    # The thread is a formed rib on a shank. It bears on the complementary
    # internal rib. Both are clipped by cylinders using the same phase.
    # Leave room for the two bond lines under the thread and in the carrier.
    length = hub-back
    part("shaft", "Lead screw and thrust foot", charcoal, (38,0,-8),
         turned(axial(back,0,z),[(0,0),(9.5,0),(10.5,1),(10.5,3),
                 (9.5,4),(shaft_radius,4),(shaft_radius,length),(0,length)]))
    root, crest = 6.0, 8.0
    side = 0.45
    land = 4.3
    slack = 0.32
    inner, outer = 6.3, 8.6
    screw = [(root,0),(crest,side*2),(crest,land-side*2),(root,land)]
    low = lambda r: land-side*(r-root)+slack
    high = lambda r: pitch+side*(r-root)-slack
    insert = [(inner,low(inner)),(outer,low(outer)),(outer,high(outer)),(inner,high(inner))]
    part("flight", "Trapezoidal helical flight", grey, (36,0,21),
         thread(back+5,hub-2,z,pitch,back,screw))
    part("insert", "Bronze internal thread", brass, (32,0,51),
         thread(support,end,z,pitch,back,insert))

    # A cross-drilled octagonal hub carries a sliding tommy bar. The stops
    # are shown installed. Clearance is measured normal to the bar axis.
    c, s = math.cos(tilt), math.sin(tilt)
    axis, transverse = (0,c,s), (0,s,-c)

    def along(d):
        return frame((hub+11,c*d,z+s*d),X,transverse,axis)

    octagon = polygon([(-7,-11),(7,-11),(11,-7),(11,7),
                       (7,11),(-7,11),(-11,7),(-11,-7)])
    part("hub", "Cross-drilled drive hub", coral, (64,0,0),
         extrude(along(-12),24,octagon,bore(0,0,3.45)))
    full = 2*lever_half
    grip = [(0,0),(4.8,0),(6.4,1.6),(6.4,6),(5.4,7),(4.5,7),
            (3.2,9),(3.2,full-9),(4.5,full-7),(5.4,full-7),(6.4,full-6),
            (6.4,full-1.6),(4.8,full),(0,full)]
    part("lever", "Sliding tommy bar", steel, (62,-59,-17),
         turned(along(shift-lever_half),grip))

    # Enumerate *every* pair that shares open bounding-box volume. Resolve
    # those pairs by the analytic fitted cross sections, rather than by
    # testing two inscribed tessellations of the same cylindrical surface.
    mates = {}
    def mate(a, b, clearance, kind):
        require(clearance>=0, f"Interference at {a} / {b}")
        mates[tuple(sorted([a,b]))] = dict(kind=kind, clearance_mm=clearance)

    for guide in ("front", "rear"):
        mate(guide,"slide",5.18-5,"radial sliding fit")
        mate(guide,"fixed",guide_fit,"guide bond line")
        mate(guide,"bridge",guide_fit,"guide bond line")
    mate("hub","lever",3.45-3.2,"radial sliding fit")
    mate("shaft","bridge",carrier_radius-shaft_radius,"radial")
    mate("shaft","insert",inner-shaft_radius,"radial")
    mate("flight","bridge",carrier_radius-crest,"radial")
    mate("shaft","flight",root-shaft_radius,"root bond line")
    mate("insert","bridge",carrier_radius-outer,"crest bond line")
    mate("flight","insert",slack,"axial thread flank")

    boxes = {name:info["bounds"] for name,info in audits.items()}
    overlaps = set()
    for i,a in enumerate(sorted(boxes)):
        for b in sorted(boxes)[:i]:
            if all(min(x[1],y[1])-max(x[0],y[0])>1e-7 for x,y in zip(boxes[a],boxes[b])):
                overlaps.add((b,a))
    require(overlaps==set(mates), f"Unexpected volumetric pairs {overlaps ^ set(mates)}")

    # Both thread flanks are affine in radius. The endpoint inequalities
    # cover the entire common radial band. Translating by lead per turn
    # preserves their relative phase over the closing stroke.
    for r in (inner,crest):
        left = low(r) - (land-side*(r-root))
        right = pitch+side*(r-root)-high(r)
        require(min(left,right)>=slack-1e-10, "Thread flank collision")
    require(low(inner)<high(inner) and inner>root and outer>crest, "Thread fit")
    require(back+5<support and hub-gap-2>end, "Incomplete engagement")
    require(jaw-pad-(fixed+pad)==gap and hub-gap>82, "Travel blocked")
    require(z-10.5>9 and rail-7.2>10.5, "Thrust foot blocked")
    require(z-7.2>9 and z+7.2<tip-20, "Guide or pad collision")
    require(lever_half-9-abs(shift)>12, "Bar stops inside hub")
    require(z-(lever_half+abs(shift))*s-6.4*c>0, "Parked lever below bench")
    require(10-mount_r>0 and width-4-rail>5.18, "Hole breakout")
    require(abs(boxes["toe"][0][0]-boxes["heel"][0][1]-gap)<1e-7, "Jaw gap")
    require(abs(boxes["shaft"][0][0]-boxes["slide"][0][1])<1e-7, "Thrust contact")
    require(abs(boxes["shaft"][0][1]-boxes["hub"][0][0])<1e-7, "Hub contact")
    for item in ("fixed","slide","bridge"):
        require(abs(boxes[item][2][0]-boxes["bed"][2][1])<1e-7,"Bed contact")

    dimensions = dict(seed=seed,opening_mm=gap,lead_mm=pitch,closing_turns=gap/pitch,
                      jaw_width_mm=2*width,guide_spacing_mm=2*rail,shaft_height_mm=z,
                      mounting_diameter_mm=2*mount_r,edge_chamfer_mm=chamfer,
                      bed_radius_mm=radius,parked_angle_degrees=math.degrees(tilt))
    save(out/"audit.json",dict(dimensions=dimensions,parts=audits,
         pairs_checked=len(parts)*(len(parts)-1)//2,
         fits={a+"/"+b:d for (a,b),d in mates.items()},
         assumptions=["Flank clearances are axial values on the analytic profiles.",
                      "Mount with the hub overhanging the edge for full handle rotation.",
                      "Thrust foot pushes to close. Retract the jaw manually to reopen.",
                      "Guide and thread retaining compound is omitted from the radial gaps.",
                      "Fasteners and weld beads are omitted."]))
    save(out/"manifest.json",dict(items=[dict(name="Twin-rail bench vise",
         description=(f"{gap} mm opening, {pitch:g} mm lead. A sliding jaw rides on two "
                      "ground guides. The helical screw engages a bronze insert and "
                      "drives the jaw through a thrust foot. Manual jaw return. "
                      "The crossbar swings beyond the bench edge."),
         parts=parts)]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--seed",type=int,default=42)
    args = cli.parse_args()
    generate(args.exe.resolve(),args.out,args.seed)
