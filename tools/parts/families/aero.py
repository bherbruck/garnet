"""Five families of editable fluid passages and aerodynamic skins."""

from math import cos, sin, tau


def v(x=0, y=0, z=0):
    return dict(x=x, y=y, z=z)


def ellipse(a, b, dx=0, dy=0):
    return dict(kind="ellipse", length=a, width=b, dx=dx, dy=dy)


def capsule(a, b, r):
    return dict(kind="rounded", length=a, width=b, radius=r)


def foil(a, b, camber):
    """Closed cubic airfoil with a rounded leading edge and a blunt tail."""
    x0, x1 = -a/2, a/2
    p = (x0, 0)
    q = (x1, camber-b*.14)
    r = (x1, camber+b*.14)
    paths = [[p, (x0, -b*.86), (a*.07, -b*.5), q],
             [q, r],
             [r, (a*.07, b*.5), (x0, b*.86), p]]
    return dict(kind="custom", spans=[
        dict(points=[dict(x=x, y=y) for x, y in path]) for path in paths
    ])


def lift(tag, op, a, b, rise, neck, collar, offset=0, x=0, y=0, **kw):
    return dict(id=tag, op=op, kind="transition", at=v(x, y, offset+(rise+neck+collar)/2),
                lower=a, upper=b, height=rise, neck=neck, collar=collar, **kw)


def disc(tag, op, d, h, z, x=0, y=0, **kw):
    return dict(id=tag, op=op, kind="circle", length=d, height=h, at=v(x, y, z), **kw)


def pad(tag, op, section, h, z, x=0, y=0, **kw):
    return dict(id=tag, op=op, kind="custom", section=section, height=h, at=v(x, y, z), **kw)


def box(tag, op, a, b, h, z, x=0, y=0, **kw):
    return dict(id=tag, op=op, kind="box", length=a, width=b, height=h, at=v(x, y, z), **kw)


def part(family, name, text, color, camera, g, pitch, features):
    return dict(family=family, name=name, description=text, color=color, camera=camera,
                genus=g, history=dict(pitch=pitch, features=features))


def horn(i, j):
    style = ["Oval", "Twin curve", "Soft square", "Clover", "Trefoil"][i]
    dy = [-6, 5, 0, -3, 6][j]
    dx = [0, -6, 10, 5, -9][j]
    a, b, h = 47+3*j, 41-2*j, 28+4*((i+2*j) % 5)
    n = j+3

    def bell(growth):
        q = ellipse(a*growth, b*growth, dx, dy)
        if i == 1:
            q.update(kind="spline", amplitude=12*growth)
        if i >= 2:
            q.update(kind="organic", square=[-.125, .14, 0][i-2], lobes=.15 if i==4 else 0)
        return q

    fs = [
        disc("foot", "base", 48, 7, 3.5, rim=1.7),
        lift("horn", "join", ellipse(24, 24), bell(1), h, 7, 6, 4, blend=2),
        pad("bell-lip", "join", bell(1.14), 6, h+15, rim=2, blend=1),
        # Identical changing interval, extended parallel sections at both ports.
        lift("throat", "cut", ellipse(16, 16), bell(.715), h, 16, 12, -5, bevel=.75)
    ]
    for k in range(n):
        t = tau*(k+i/10)/n
        fs.append(disc(f"stud-{k+1}", "cut", 5.4, 14, 3, 18.6*cos(t), 18.6*sin(t), bevel=.75))
    return part("Offset feed horns", f"{style} horn, {n} studs",
                f"A 16 mm throat flares over {h} mm into a {style.lower()} mouth with a rolled lip.",
                ["#df7639", "#387d91", "#b96660", "#63988a", "#ad7246"][i], [-46, 37],
                n+1, 1.72 + .012*j, fs)


def fin(i, j):
    sweep = [-14, -6, 5, 14, 24][i]
    h = 32+4*j
    tip = 22+4*((j+3*i) % 5)
    fs = [
        box("deck", "base", 64, 36, 8, 4, rim=2, edge="bottom", chamfer=3),
        lift("fin", "join", foil(49, 17, 0), dict(foil(tip, 10+1.3*i, j-2), dx=sweep),
             h, 7, 4, 4, blend=2.4),
        dict(id="tip-cap", op="join", profile="fin", height=5, at=v(z=h+15), rim=2)
    ]
    for k, (x,y) in enumerate([(-23,-12), (22,-12), (-23,12), (22,12)]):
        fs.append(disc(f"anchor-{k+1}", "cut", 5, 16, 4, x, y, bevel=.8))
    for k in range(j):
        u = (k+.7)/(j+.4)
        z = 11+h*u
        t = u**3*(10-15*u+6*u*u)
        fs.append(disc(f"lightening-{k+1}", "cut", 8-2*u, 36, z, sweep*t-3,
                       axis=v(y=1), blend=.85))
    return part("Swept stabilizers", f"Keel {sweep:+d} mm, {tip} mm tip",
                f"Cubic airfoil sections change chord from 49 to {tip} mm above a chamfered four-bolt deck.",
                ["#408ba5","#6a7d9c","#cd8743","#448a7d","#ce6748"][j], [-64, 23],
                4+j, 1.25, fs)


def stator(i, j):
    n = 3+j
    h = 18+2*i
    yaw = [-28, -15, 0, 15, 28][i]
    tilt = yaw*tau/360
    d = 18+1.6*((i+3*j) % 5)
    fs = [
        disc("case", "base", 72, h, 0, rim=2.3),
        disc("intake", "cut", 62, h+10, 0, blend=1.7)
    ]
    # Each vane root crosses the hub. The outer end is buried in the case.
    for k in range(n):
        t = tau*k/n
        axis = v(sin(tilt)*sin(t), -sin(tilt)*cos(t), cos(tilt))
        fs.append(box(f"vane-{k+1}", "join", 27, 4.3, h*.56, 0, 19.6*cos(t), 19.6*sin(t),
                      ref=v(cos(t),sin(t)), axis=axis, rim=1.8, blend=1.25))
    fs.extend([
        disc("hub", "join", d, h+5, .5, rim=1.9, blend=1.4),
        dict(id="spinner", op="join", kind="sphere", length=d-1.2,
             at=v(z=h/2+1), blend=1),
        disc("spindle", "cut", 6+j, h+38, 0, bevel=.9)
    ])
    return part("Guide vane rings", f"Stator {n} vanes, {yaw:+d} deg",
                f"The {h} mm deep shroud carries {n} guide vanes and a domed hub with a {6+j} mm spindle bore.",
                ["#c77540", "#4e789e", "#389993", "#b25249", "#78875b"][j], [-57, 49],
                n+1, 1.52, fs)


def fairing(i, j):
    a, b = 78+4*i, 38+2*j
    height = 15+3*((i+2*j) % 5)
    shift = [-15, -10, -6, 1, 6][i]
    n = 1+j
    lower = foil(a, b, 0)
    # Slot positions track the leading-edge retreat through the whole taper.
    fs = [
        pad("shoe", "base", foil(a+6, b+7, 0), 6, 3, rim=2),
        lift("shell", "join", lower, dict(foil(39+3*j, 16+i, 0), dx=shift),
             height, 4, 3, 3, blend=1.5),
        dict(id="crest", op="join", profile="shell", height=6, at=v(z=height+10), rim=2.4)
    ]
    for k in range(n):
        x = shift-3+(k-(n-1)/2)*7.7
        fs.append(box(f"gill-{k+1}", "cut", 4.6, 8+2*(n-1-abs(2*k+1-n)), height+25,
                      (height+12)/2, x, blend=.9))
    return part("Vented fairings", f"Gills {n}, {a} mm chord",
                f"A swept dorsal cover with a {height} mm taper and {n} open ventilation slots in its crown."
                if n>1 else f"A single air slot pierces a {height} mm high taper with a soft cubic nose.",
                ["#489795","#df8649","#b66356","#7387ac","#568e6b"][i], [-50, 42],
                n, 1.42+.048*j, fs)


def manifold(i, j):
    n = 2+j
    a = 18*n+5
    h = 17+2*i
    depth = 14+2*j
    dx = [-7, -3, 0, 4, 9][i]
    # A blind gallery connects all vertical nozzles to one underside feed.
    fs = [
        box("collector", "base", a, 30, 19, 0, rim=4),
        lift("feed", "join", ellipse(24, 24, dx), ellipse(35+3*j, 24),
             depth, 4, 4, -depth-14, blend=1.8),
        disc("spigot", "join", 29, 7, -depth-14, dx, rim=1.8, blend=1.3)
    ]
    for k in range(n):
        x = 18*(k-(n-1)/2)
        y = 3*sin((k+1)*tau/(n+1))
        z = h+2*((k+i) % 3)
        fs.extend([
            disc(f"tower-{k+1}", "join", 13, z, 6+z/2, x, y, blend=1.35),
            disc(f"bead-{k+1}", "join", 16, 5, 5+z, x, y, rim=1.5)
        ])
    fs.extend([
        box("gallery", "cut", a-11, 17, 10, 0, rim=3),
        disc("supply", "cut", 13, 20+depth, -(20+depth)/2, dx*.89, bevel=1.15)
    ])
    for k in range(n):
        fs.append(dict(id=f"jet-{k+1}", op="cut", kind="circle", length=7.5, height=52,
                       anchor=f"tower-{k+1}", face="bottom", at=v(z=-17), bevel=.85))
    return part("Air distributors", f"Comb {n} ports, {dx:+d} mm offset",
                f"One eccentric feed opens into a rounded gallery serving {n} staggered outlets with hose beads."
                if dx else f"A centered feed opens into a rounded gallery serving {n} staggered outlets with hose beads.",
                ["#377d94","#b96339","#8a799f","#538e73","#c96051"][i], [-61, 31],
                n, 1.36+.12*j, fs)


def designs():
    for make in (horn, fin, stator, fairing, manifold):
        for i in range(5):
            for j in range(5):
                yield make(i, j)
