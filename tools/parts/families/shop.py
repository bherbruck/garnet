"""Editable workholding, layout and tool-storage studies. Dimensions in mm."""
import math


def pt(x=0, y=0, z=0):
    return dict(x=x, y=y, z=z)


def profile(points):
    return [dict(points=[dict(x=x, y=y, w=1) for x, y in (a, b)])
            for a, b in zip(points, points[1:] + points[:1])]


def plane_stock(dx, dy, clip):
    return profile([(-dx+clip, -dy), (dx-clip, -dy), (dx, -dy+clip), (dx, dy-clip),
                    (dx-clip, dy), (-dx+clip, dy), (-dx, dy-clip), (-dx, -dy+clip)])


def tool(name, op, kind, pos, **params):
    return dict(id=name, op=op, kind=kind, at=pt(*pos), **params)


def box(name, op, pos, x, y, z, **params):
    return tool(name, op, "box", pos, length=x, width=y, height=z, **params)


def bore(name, pos, diameter, depth, **params):
    return tool(name, "cut", "circle", pos, length=diameter, height=depth, **params)


def design(name, family, text, color, camera, pitch, features, genus):
    return dict(name=name, family=family, description=text, color=color, camera=camera,
                history=dict(pitch=round(pitch, 3), features=features), genus=genus)


def saddle(i, j):
    width = 18 + 3*i
    run = 54 + 10*j
    n = [2, 2, 3, 3, 4][j]
    top = 28 + i
    half = width/2
    flare = 6 + j
    side = half + flare + 12
    holes = side + 10
    f = [tool("apron", "base", "custom", (0, 0, 5), height=10, rim=1.8,
              spans=plane_stock(holes+10, run/2, 5+i)),
         box("guide", "join", (0, 0, (top+7)/2), 2*side, run-4, top-7, rim=1.5, blend=2),
         tool("sliding-way", "cut", "custom", (0, 0, 0), height=run+6, axis=pt(y=-1),
              spans=profile([(-half-flare, 15), (half+flare, 15), (half, top),
                             (half, top+6), (-half, top+6), (-half, top)]), bevel=.9)]
    drains = [0] if i < 2 else [-half*.55, half*.55]
    for k, x in enumerate(drains):
        f.append(bore(f"oil-groove-{k+1}", (x, 0, 15.5), 6, run+4, axis=pt(y=-1), blend=.65))
    for sign, tag in [(-1, "left"), (1, "right")]:
        for k in range(n):
            y = (run-24)*(k/(n-1)-.5)
            pos = (sign*holes, y, 5)
            f.append(bore(f"{tag}-bolt-{k+1}", pos, 7+i*.5, 20, bevel=.8))
            if (i+j)%2:
                f.append(bore(f"{tag}-seat-{k+1}", (*pos[:2], 10), 13, 7, bevel=.55))
    return design(f"{width} mm dovetail saddle, {run} mm long", "Dovetail saddles",
                  f"The {width} mm throat opens to {width+2*flare} mm at the floor. "
                  f"{2*n} bolt holes flank the guide.",
                  "#4287A1", [-57, 31], 1.59+.04*i+.075*j, f, 2*n)


def cradle(i, j):
    run = 44 + j*8
    mouth = 30 + i*4
    depth = 13 + 2*j
    n = [1, 2, 3, 4, 5][j]
    height = 32 + depth
    w = mouth/2
    d = [19, 16, 12, 10, 8][j]
    f = [tool("blank", "base", "custom", (0, 0, height/2), height=height,
              spans=plane_stock(38, run/2, 3+.6*i), rim=1.8),
         tool("stock-seat", "cut", "custom", (0, 0, 0), height=run+12, axis=pt(y=-1),
              spans=profile([(0, 32), (w*(1+6/depth), height+6),
                             (-w*(1+6/depth), height+6)]), bevel=.9),
         bore("chip-relief", (0, 0, 32), 6.5, run+10, axis=pt(y=-1), blend=.65)]
    for sign, side in [(-1, "left"), (1, "right")]:
        f.append(box(f"{side}-strap-slot", "cut", (sign*38, 0, 29), 14+2*i,
                     run+8, 8+j*.6, bevel=1.2))
    for k in range(n):
        x = 0 if n==1 else (k/(n-1)-.5)*(59-d)
        f.append(bore(f"passage-{k+1}", (x, 0, 13), d, run+8, axis=pt(y=-1), bevel=1.1))
    return design(f"V-block, {mouth} mm mouth, {run} mm long", "Slotted V-blocks",
                  f"The V seat has a chip relief at its root. Side slots admit a strap clamp "
                  f"above the {d} mm through bore{'s' if n>1 else ''}.",
                  "#6E88A1", [-68, 31], 1.65+.105*j, f, n)

def rack(i, j):
    n = 4+i
    step = 15+j
    front = 6+j
    back = 10+j
    lift = 10+2*j
    half = (n-1)*step/2+16
    stagger = j%2
    f = [tool("tray", "base", "custom", (0, 0, 8), height=16,
              spans=plane_stock(half, 23, 4+i*.6), rim=2.3),
         box("rear-terrace", "join", (0, 11, 14+lift/2), 2*half-2, 23,
             lift+4, rim=1.9, blend=1.5)]
    # Put a tapered lead-in on every socket. The front bank drains through
    # the sole, while the rear holes leave a solid floor for short tools.
    for k in range(n):
        x = (k-(n-1)/2)*step
        f.append(bore(f"front-socket-{k+1}", (x, -11, 8), front, 26, bevel=1.45))
    for k in range(n-stagger):
        x = (k-(n-stagger-1)/2)*step
        f.append(bore(f"rear-socket-{k+1}", (x, 11, 14+lift/2), back, lift+16,
                      rim=1.3, edge="bottom", bevel=1.6))
    if stagger:
        # Two shallow, spherical seats occupy the gaps at the ends.
        for sign, end in [(-1, "left"), (1, "right")]:
            f.append(tool(f"{end}-seat", "cut", "sphere", (sign*(half-8), 11, 19+lift),
                          length=12, blend=.7))
    for s, tag in [(-1, "left"), (1, "right")]:
        f.append(box(f"{tag}-grip", "cut", (s*half, 0, 5), 8, 24, 7, rim=2, bevel=.75))
    return design(f"Tool rack, {2*n-stagger} sockets, {front} and {back} mm",
                  "Stepped tool racks",
                  f"The front row has {n} drain-through sockets. A {lift} mm rise exposes "
                  f"{n-stagger} blind sockets behind them.",
                  "#CE743C", [-62, 38], 1.42+.11*i+.07*j, f, n)


def square(i, j):
    n = i+2
    height = 51+7*j
    width = 24+15*n
    half = width/2
    throat = 13+2*j
    # The windowed upright sits behind the base slots.
    f = [tool("sole", "base", "custom", (0, 0, 5), height=10, rim=1.5,
              spans=plane_stock(half+5, 27, 6)),
         tool("upright", "join", "custom", (0, 12, 0), axis=pt(y=-1), height=11,
              spans=profile([(-half, 6), (half, 6), (half, height-8),
                             (half-8, height), (-half+8, height), (-half, height-8)]),
              rim=1.4, blend=1.9)]
    for sign, end in [(-1, "left"), (1, "right")]:
        # Profile coordinates follow Y and Z as the gusset extrudes along X.
        f.append(tool(f"{end}-brace", "join", "custom", (sign*(half-5), 0, 0),
                      axis=pt(x=1), ref=pt(y=1), height=8,
                      spans=profile([(-20, 7), (10, 7), (10, height-9), (5, height-9),
                                     (-20, 15)]), blend=1.5, rim=1.2))
    for k in range(n):
        x = (k-(n-1)/2)*15
        z = (height+13)/2
        span = height-27
        f.append(box(f"gauge-slot-{k+1}", "cut", (x, 12, z), 8, span, 23,
                     axis=pt(y=-1), bevel=1))
    count = 2+i//2
    for k in range(count):
        x = (k/(count-1)-.5)*(width-36)
        # A chamfered slot permits adjustment toward and away from the upright.
        f.append(tool(f"clamp-{k+1}", "cut", "custom", (x, -11, 5), height=22,
                      spans=plane_stock(4, throat/2, 2.5), bevel=.95))
    return design(f"{height} mm angle plate, {n} windows",
                  "Inspection angle plates",
                  f"Twin gussets support {n} vertical inspection windows. "
                  f"{count} foot slots provide {throat} mm openings for clamps.",
                  "#368F81", [-55, 24], 1.51+.113*i+.067*j, f, n+count)


def platen(i, j):
    n = 4+i
    radius = 48+2*j
    spindle = 14+2*j
    land = 16+j
    ring = radius-10
    throat = 7+j*.5
    f = [tool("table", "base", "circle", (0, 0, 10), length=2*radius,
              height=20, rim=2.1),
         tool("register", "join", "circle", (0, 0, 21), length=2*land,
              height=9, rim=1.45, blend=1.25),
         bore("arbor", (0, 0, 12), spindle, 37, bevel=1.2),
         box("drive-key", "cut", (0, spindle/2+1, 12), 6+j*.5, 6, 38, bevel=.75)]
    for k in range(n):
        a = math.tau*k/n
        ref = pt(math.cos(a), math.sin(a))
        inner = land+6
        outer = radius+6
        mid = (outer+inner)/2
        pos = (mid*math.cos(a), mid*math.sin(a))
        f.append(box(f"slot-neck-{k+1}", "cut", (*pos, 18), outer-inner, throat, 14,
                     ref=ref, bevel=1))
        f.append(box(f"slot-foot-{k+1}", "cut", (*pos, 10.5), outer-inner, throat+7,
                     7, ref=ref, bevel=.7))
        b = a+math.pi/n
        x, y = ring*math.cos(b), ring*math.sin(b)
        f.append(bore(f"index-{k+1}", (x, y, 10), 7+j*.5, 30, bevel=1.0))
        if j%2:
            f.append(bore(f"spotface-{k+1}", (x, y, 20), 12, 7, bevel=.6))
    return design(f"{2*radius} mm fixture plate, {n} T-slots",
                  "Rotary fixture plates",
                  f"The {spindle} mm keyed bore centers a raised register. "
                  f"Index holes alternate with {n} radial T-slots open at the rim.",
                  "#BD8C42", [-48, 43], 1.84+.073*i+.081*j, f, n+1)


def designs():
    for builder in (saddle, cradle, rack, square, platen):
        for i in range(5):
            for j in range(5):
                yield builder(i, j)
