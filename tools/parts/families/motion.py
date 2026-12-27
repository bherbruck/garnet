"""Parametric power transmission studies for the native Garnet field evaluator.

All dimensions are in millimetres. These designs explore shape and fit features.
They are not rated for load, speed or manufacture.
"""
import math


def _polar(radius=0, angle=0, z=0):
    return dict(x=radius*math.cos(angle), y=radius*math.sin(angle), z=z)


def _round(name, op, diameter, height, center=None, **finish):
    return dict(id=name, op=op, kind="circle", length=diameter, height=height,
                at=center or _polar(), **finish)


def _bar(name, op, a, b, angle, width, height, **finish):
    return dict(id=name, op=op, kind="box", length=b-a, width=width, height=height,
                at=_polar((a+b)/2, angle), ref=_polar(1, angle), **finish)


def _keyed(features, bore, angle, depth):
    features.append(_round("shaft", "cut", bore, depth, bevel=.85))
    features.append(_bar("keyway", "cut", 0, bore/2+2.5, angle, 5, depth, bevel=.45))


def _item(family, name, description, color, camera, pitch, tools, genus):
    return dict(name=name, family=family, description=description, color=color,
                camera=camera, history=dict(pitch=pitch, features=tools), genus=genus)


def _cam(i, j):
    # Restoring the inner island leaves a closed track with a continuous
    # floor. The island shares its centre with the cutter, not the spindle.
    offset = 4+i
    count = (3, 4, 5, 6, 8)[j]
    slot = (7, 8, 9, 8, 7)[j]
    depth = 5+j/2
    angle = (j-i)*math.pi/10
    seat = _polar(offset, angle, 6-depth)
    f = [
        _round("blank", "base", 108, 12, rim=2),
        _round("race", "cut", 66, 2*depth+4, _polar(offset, angle, 8), blend=.95),
        _round("race-island", "join", 66-2*slot, depth+3,
               _polar(offset, angle, seat["z"]+(depth-3)/2), rim=1.1, edge="top", blend=.8),
        _round("drive-boss", "join", 26, 11, _polar(z=8.5), rim=1.6, edge="top", bevel=1.15),
    ]
    _keyed(f, 12+2*(j%2), angle, 40)
    for k in range(count):
        a = angle + math.tau*(k+.5)/count
        f.append(_round(f"fixture-{k+1}", "cut", 6.4, 28, _polar(46.5,a), bevel=.8))
    f.append(_round("index-notch", "cut", 7, 25, _polar(54,angle), blend=.8))
    return _item("Face cams", f"Face cam · {2*offset} mm stroke · {count} mounts",
                 f"A {slot} mm track runs {offset} mm off the shaft axis. "
                 f"The rim notch marks maximum lift. {count} chamfered bores fasten the disk.",
                 ("#CD8746","#D69D54","#B77740","#CA823A","#D19150")[i],
                 [-48,52], 1.93, f, count+1)


def _geneva(i, j):
    # Right-angle pin entry fixes the crank radius and centre distance.
    # The radial slot extends beyond the theoretical innermost pin centre.
    n = 4+i
    slot = 6+.5*j
    radius = 49
    centers = radius/math.cos(math.pi/n)
    crank = centers*math.sin(math.pi/n)
    inner = centers-crank-.55
    relief = crank*(.57+.012*j)
    height = 10+j
    f = [
        _round("star", "base", 2*radius, height, rim=1.35),
        _round("arbor-boss", "join", 23, 13, _polar(z=height/2+2.5),
               rim=1.5, edge="top", blend=1.1),
    ]
    for k in range(n):
        a, b = math.tau*k/n, math.tau*(k+.5)/n
        f.append(_round(f"lock-{k+1}", "cut", 2*relief, 32, _polar(centers,b), bevel=.8))
        f.append(_round(f"stop-{k+1}", "cut", slot, 32, _polar(inner,a), bevel=.65))
        f.append(_bar(f"slot-{k+1}", "cut", inner, radius+6, a, slot, 32, bevel=.65))
        f.append(_round(f"web-{k+1}", "cut", 7+j*.5, 32, _polar(24+i,b), bevel=.75))
    _keyed(f, 11, math.pi/n, 46)
    return _item("Geneva wheels", f"Geneva star · {n} slots · {slot:g} mm entry",
                 f"Round-ended slots divide one turn into {n} steps. The locking arcs "
                 f"and pin path share a nominal driver offset of {centers:.1f} mm.",
                 ("#458BA3","#44799B","#39848D","#448EAD","#427F97")[j],
                 [-68,53], 1.70, f, n+1)


def _coupling(i, j):
    # Bore an annular upstand. The circular spider pockets break through
    # both walls but leave the backing flange intact below the jaws.
    teeth = 3+i
    rise = 12+2*j
    height = 10
    bank = 5
    radius = 29
    socket = min(14.5-j*.25, radius*math.sin(math.pi/teeth)-2.4)
    f = [
        _round("flange", "base", 80, height, rim=1.6),
        _round("drive", "join", 36, 16, _polar(z=-10), rim=1.8, edge="bottom", blend=1.8),
        _round("rim", "join", 74, rise+4, _polar(z=bank+(rise-4)/2),
               rim=1.35, edge="top", blend=.85),
        _round("cup", "cut", 42, rise+6, _polar(z=bank+(rise+6)/2), blend=1.0),
    ]
    for k in range(teeth):
        a = math.tau*k/teeth
        f.append(_round(f"seat-{k+1}", "cut", 2*socket, rise+7,
                        _polar(radius,a,bank+(rise+7)/2-.5), blend=1.0))
        f.append(_round(f"fastener-{k+1}", "cut", 7+j*.5, 32, _polar(radius,a), bevel=.85))
    _keyed(f, 14+2*(j%3), math.pi/teeth, 62)
    return _item("Jaw couplings", f"Coupling half · {teeth} dogs · {rise} mm rise",
                 f"The {teeth} raised dogs cradle a flexible insert. One bolt hole "
                 "runs through the floor of each circular seat.",
                 ("#E47642","#BD5D44","#CF6B45","#D88A44","#E26038")[j],
                 [-53,36], 1.78, f, teeth+1)


def _crank(i, j):
    angle = (65, 85, 100, 120, 145)[i]
    turns = math.radians(angle)
    reach = 58+6*j
    short = 51+2*((i+j)%4)
    windows = 1+j//2
    thick = 10+2*(i%2)
    f = [_round("fulcrum", "base", 34, 26, rim=2.0)]
    for tag, a, length, count, pin in [
        ("long", (math.pi-turns)/2, reach, windows, 12),
        ("short", (math.pi+turns)/2, short, 1, 10),
    ]:
        f.append(_bar(tag+"-web", "join", 5, length, a, 20, thick, rim=1.8, blend=2.4))
        f.append(_round(tag+"-boss", "join", pin+14, 20,
                        _polar(length,a), rim=1.8, blend=1.75))
        f.append(_round(tag+"-journal", "cut", pin, 38, _polar(length,a), bevel=1.05))
        # Keep each window outside the fillet bands at both bosses.
        for k in range(count):
            r = (length+4)/2 if count == 1 else 27 + (length-50)*k/(count-1)
            f.append(_round(f"{tag}-port-{k+1}", "cut", 8+i*.5, 28,
                            _polar(r,a), blend=1.1))
    _keyed(f, 15, -math.pi/2, 42)
    return _item("Bell cranks", f"Bell crank · {angle}° · {reach} mm arm",
                 f"The keyed pivot couples a {reach} mm arm to a {short} mm arm. "
                 "The 12 mm and 10 mm pin bores have chamfered entries.",
                 ("#D0583B","#C95244","#C86932","#B84D39","#D9623D")[i],
                 [-70,43], 1.48, f, 4+windows)


def _rack_outline(n, spacing):
    # Travel follows X. The short root chamfers relieve the transitions
    # from the lands to the straight tooth flanks.
    length = n*spacing
    root = -12
    depth = .56*spacing
    start = (-length/2, root)
    spans = []
    current = start

    def to(*points):
        nonlocal current
        spans.append(dict(points=[dict(x=x,y=y) for x,y in (current,*points)]))
        current = points[-1]

    for k in range(n):
        c = (k+.5)*spacing - length/2
        a, b = .34*spacing, .17*spacing
        to((c-a-1, root))
        to((c-a+.18*(a-b), root-.18*depth))
        to((c-b, root-depth))
        to((c+b, root-depth))
        to((c+a-.18*(a-b), root-.18*depth))
        to((c+a+1, root))
    to((length/2, root))
    to((length/2, 14))
    to((-length/2, 14))
    to(start)
    return spans


def _rack(i, j):
    n = 5+i
    spacing = 12+j
    length = n*spacing
    height = 16+2*(j%3)
    count = 2+i//2
    mount_step = (length-24)/(count-1)
    f = [dict(id="toothed-bar", op="base", kind="custom", height=height,
              spans=_rack_outline(n,spacing), rim=1.0)]
    if j%2:
        f.append(dict(id="back-relief", op="cut", kind="box", length=length+8,
                      width=4, height=7, at=dict(x=0,y=10.5,z=height/2), bevel=.65))
    for k in range(count):
        x = (k-(count-1)/2)*mount_step
        f.append(_round(f"bolt-{k+1}", "cut", 8, height+14, _polar(x), bevel=.75))
        f.append(_round(f"spotface-{k+1}", "cut", 14, 9,
                        _polar(x,0,height/2+.5), bevel=.75))
    dowels = 0
    if j>=2:
        for k in sorted({0,count-2}):
            x = (k+1-count/2)*mount_step
            f.append(_round(f"locator-{k+1}", "cut", 5.5, height+14, _polar(x), bevel=.65))
            dowels += 1
    return _item("Drive racks", f"Drive rack · {n} teeth · {spacing} mm pitch",
                 f"A {length} mm rack with relieved tooth roots and {count} recessed "
                 "bolt seats. The flat tooth tips face the pinion.",
                 ("#607591","#687C8C","#4D7794","#718FA0","#627694")[j],
                 [-64,38], 1.15+.031*i+.035*j, f, count+dowels)


def designs():
    """Yield five families, each with a five by five matrix of parameter values."""
    for make in (_cam, _geneva, _coupling, _crank, _rack):
        for i in range(5):
            for j in range(5):
                yield make(i,j)
