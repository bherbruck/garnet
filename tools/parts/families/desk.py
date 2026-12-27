"""Five parametric desk families. All material comes from native field features.

Call designs() to enumerate all 125 single-piece configurations. The five
profiles in each family vary geometry as well as style. Lengths are in mm.
"""
import math

X = (1, 0, 0)
Y = (0, 1, 0)
Z = (0, 0, 1)
FRONT = (0, -1, 0)
PALETTE = ("#208781", "#db6846", "#9394cc", "#e7a834", "#4e829e",
           "#d8768c", "#79a956", "#357a9c", "#ee8952", "#ac80bd")


def _xyz(p):
    return dict(zip("xyz", p))


def _move(center, axis, offset):
    return tuple(c + u*offset for c, u in zip(center, axis))


def _tool(name, op, kind, at, length, height, axis=Z, ref=X, **extras):
    return dict(id=name, op=op, kind=kind, at=_xyz(at), length=length, height=height,
                axis=_xyz(axis), ref=_xyz(ref), **extras)


def _disk(name, op, at, diameter, depth, axis=Z, **finish):
    return _tool(name, op, "circle", at, diameter, depth, axis, **finish)


def _box(name, op, at, length, width, height, axis=Z, ref=X, **finish):
    return _tool(name, op, "box", at, length, height, axis, ref, width=width, **finish)


def _rounded(name, op, at, length, width, height, radius, axis=Z, ref=X, **finish):
    return _tool(name, op, "custom", at, length, height, axis, ref, width=width,
                 section=dict(kind="rounded", length=length, width=width, radius=radius),
                 **finish)


def _seam(name, radius):
    return dict(id=name+"-fillet", op="finish", kind="seam", anchor=name, blend=radius)


def _item(family, name, description, color, camera, pitch, features, genus):
    return dict(family=family, name=name, description=description, color=PALETTE[color % len(PALETTE)],
                camera=camera, history=dict(pitch=round(pitch, 3), features=features), genus=genus)


def _reeds(n, style):
    # Derive the pitch circle from the chord between adjacent barrels.
    spread = (0, 0.04, 0.16, 0.13, 0.095)[style]
    sweep = (0, 0, 0, math.pi/2, -0.7)[style]
    title = ("Upright", "Spiral", "Fountain", "Pinwheel", "Crown")[style]
    radius = 24 / (2*math.sin(math.pi/n))
    diameter = (10, 11, 12, 10, 12)[style]
    f = [_disk("saucer", "base", (0, 0, 4.5), 2*radius+27, 9, rim=3)]
    for i in range(n):
        theta = math.tau*i/n
        start = (radius*math.cos(theta), radius*math.sin(theta), 5)
        axis = (spread*math.cos(theta+sweep), spread*math.sin(theta+sweep),
                math.sqrt(1-spread*spread))
        height = (44, 35+23*i/(n-1), 48, 45+5*math.sin(theta), 42+12*(i % 2))[style]
        key = f"reed-{i+1}"
        f.append(_disk(key, "join", _move(start, axis, height/2), 20, height,
                       axis, rim=1.7, blend=1.4))
        # Each tool extends above the rim and stops 10 mm above the desk.
        f.append(_disk(key+"-pocket", "cut", _move(start, axis, 5+height/2),
                       diameter, height, axis, bevel=0.8))
        if style in (1, 3):
            # Drill only the outside wall. The open end of the cutter is
            # inside the socket, giving one handle per sight hole.
            radial = (math.cos(theta), math.sin(theta), 0)
            point = _move(_move(start, axis, height*0.56), radial, 6)
            f.append(_disk(key+"-window", "cut", point, 8.5, 15, radial, ref=Z, bevel=0.65))
    f.append(_disk("coin-recess", "cut", (0, 0, 10), 2*(radius-12), 10, rim=1.7))
    ports = (0, 1, 0, 1, 1)[style]
    if ports:
        f.append(_disk("lead-entry", "cut", (0, 0, 5), 9, 20, blend=0.9))
    note = "The core passes a charging lead." if ports else "The shallow center catches small clips."
    if style in (1, 3):
        note = "Side windows show whether each tube is occupied."
        ports += n
    return _item("Reed pencil gardens", f"{title} garden with {n} reeds",
                 f"{n} blind sockets on a circular foot take pencils under {diameter} mm wide. {note}",
                 style+3*n, [-62, 34], 2.01+0.119*(n-5), f, ports)


def _hooks(species, style):
    animal = ("Bear", "Rabbit", "Cat", "Koala", "Spaniel")[species]
    names = ("key peg", "headset peg", "cord keeper", "twin hook", "scarf hook")
    depth = (25, 49, 34, 30, 42)[style]
    f = [_disk("face", "base", (0, 0, 0), 70, 13, Y, rim=2.8)]
    for s, tag in ((-1, "left"), (1, "right")):
        if species in (0, 3):
            x, z, d = (24, 26, 28) if species == 0 else (34, 10, 34)
            f.append(_disk(tag+"-ear", "join", (s*x, 0, z), d, 13, Y, rim=2.3, blend=1.3))
            f.append(_disk(tag+"-cup", "cut", (s*x, -6, z), d-12, 9, Y, rim=2.4))
        elif species in (1, 4):
            x, z, t = (16, 42, 0.18) if species == 1 else (34, 0, -0.16)
            f.append(_box(tag+"-ear", "join", (s*x, 0, z), 22, 27, 13,
                          FRONT, (1, 0, -s*t), rim=2, blend=1.3))
            for u, suffix in ((1, "-top"), (-1, "-bottom")):
                end = _move((s*x, 0, z), (s*t, 0, 1), u*13.5/math.hypot(1, t))
                f.append(_disk(tag+"-ear"+suffix, "join", end, 22, 13, Y, rim=2))
            # Three analytic tools form a capsule-shaped ear recess.
            point = (s*x, -6, z)
            f.append(_box(tag+"-cup", "cut", point, 11, 24, 9,
                          FRONT, (1, 0, -s*t), rim=1.9))
            extent = 12/math.hypot(1, t)
            for u, suffix in ((1, "-top"), (-1, "-bottom")):
                end = _move(point, (s*t, 0, 1), u*extent)
                f.append(_disk(tag+"-cup"+suffix, "cut", end, 11, 9, Y, rim=1.9))
        else:
            # Triangular ears on the same flat rear datum as the mask.
            points = [(s*x, z) for x, z in ((0, 21), (33, 5), (32, 45))]
            if s < 0:
                points.reverse()
            spans = [dict(points=[dict(x=x, y=z) for x, z in (p, q)])
                     for p, q in zip(points, points[1:]+points[:1])]
            f.append(_tool(tag+"-ear", "join", "custom", (0, 0, 0), 34, 13, FRONT,
                           width=46, spans=spans, rim=1.9))
            f.append(_disk(tag+"-cup", "cut", (s*25, -6, 29), 10, 8, Y, rim=2))
        eye = (s*12, 0, 9)
        f.append(_disk(tag+"-screw", "cut", eye, 8, 24, Y, bevel=0.7))
        f.append(_disk(tag+"-eye", "cut", (s*12, -7, 9), 14, 9, Y, blend=0.9))
        if style != 3:
            for i in range(1+species % 3):
                f.append(_box(f"{tag}-whisker-{i}", "cut", (s*21, -6, -3-6*i),
                              13, 3.1, 7, FRONT, (1, 0, s*(1-i)*0.22), rim=1.1))
    stems = (-15, 15) if style == 3 else (0,)
    for j, x in enumerate(stems):
        key = f"peg-{j+1}"
        shaft = (15, 23, 20, 15, 19)[style]
        f.append(_disk(key, "join", (x, -depth/2-4, -11), shaft,
                       depth+5, Y, rim=1.8, blend=2.5))
        lip = (x, -depth-7, -6)
        if style == 4:
            f.append(_rounded(key+"-paddle", "join", lip, 36, 26, 11, 10,
                              FRONT, rim=3.4, blend=1.6))
        else:
            f.append(_disk(key+"-stop", "join", lip, shaft+8, 10, Y, rim=3.4, blend=1.2))
        if style == 2:
            f.append(_disk(key+"-tie", "cut", (0, -22, -11), 9, 32, X, ref=Z, bevel=0.8))
    purpose = ("A round stop keeps keys on the short peg.",
               "A broad barrel supports a headset band.",
               "A side bore accepts a tie for a coiled cord.",
               "Two pegs separate keys and a lanyard.",
               "A soft-edged paddle spreads the load on a scarf.")[style]
    return _item("Animal wall hooks", f"{animal} {names[style]}",
                 f"Two recessed eyes double as mounting holes. {purpose}", 4*species+style,
                 [-61, 17], 1.65 if species in (0, 2) else 1.77, f, 2+int(style == 2))


def _combs(n, style):
    titles = ("Pocket", "Ripple", "Lean", "Alternating", "Graduated")
    screwed = style in (1, 3, 4)
    pitch = (17, 19, 18, 19, 20)[style]
    width = n*pitch
    total = width+(38 if screwed else 10)
    f = [
        _box("foot", "base", (0, 0, 3.5), total-34, 34, 7, rim=1.9),
        _disk("left-pad", "join", (17-total/2, 0, 3.5), 34, 7, rim=1.9),
        _disk("right-pad", "join", (total/2-17, 0, 3.5), 34, 7, rim=1.9),
        _box("bridge", "join", (0, 0, 12), width-4, 18, 18, Y, rim=1.4, blend=1.6),
    ]
    for i in range(n):
        tag = f"channel-{i+1}"
        x = (i-(n-1)/2)*pitch
        z = (21, 22+3*math.cos(math.tau*i/n), 22, 20+4*(i % 2), 19+6*i/(n-1))[style]
        diameter = (8, 10, 9, 9+(i % 2), 7+5*i/(n-1))[style]
        lean = (0, 0, 0.30, (1 if i % 2 else -1)*0.17, 0)[style]
        f.append(_box(tag+"-neck", "join", (x, 0, z-6), pitch+1.8, 13, 18, Y, rim=1.2))
        f.append(_disk(tag+"-crown", "join", (x, 0, z), pitch+3, 18, Y, rim=1.5))
        f.append(_disk(tag+"-seat", "cut", (x, 0, z), diameter, 32, Y, bevel=0.6))
        f.append(_box(tag+"-gate", "cut", (x+7*lean, 0, z+7), diameter*0.65, 16,
                      32, FRONT, (1, 0, -lean), blend=0.52))
    if screwed:
        for side, sign in (("left", -1), ("right", 1)):
            x = sign*(width/2+9)
            f.append(_disk(side+"-mount", "cut", (x, 0, 4), 6.4, 18, bevel=1.3))
    base = "two beveled screw holes" if screwed else "an unbroken pad for adhesive"
    return _item("Scallop cable combs", f"{titles[style]} cable comb for {n} leads",
                 f"Feed up to {n} leads through the narrow gates. The foot has {base}.",
                 2*style+n, [-62, 26], 1.32+0.112*(n-3), f, 2 if screwed else 0)


def _stands(n, style):
    title = ("Arcade", "Crescent", "Gable", "Cadence", "Skylight")[style]
    lean = (14, 19, 12, 21, 25)[style]
    # The backrest window cutters and the two front lips all share the
    # inclined plane. Altering the lean preserves the groove width.
    angle = math.radians(lean)
    front = (0, -math.cos(angle), math.sin(angle))
    up = (0, math.sin(angle), math.cos(angle))
    spacing = (24, 23, 26, 24, 23)[style]
    length = spacing*n+14
    height = (56, 64, 59, 63, 54)[style]

    def place(x, rise, offset):
        return _move(_move((x, 1, 11), up, rise), front, offset)

    # The front bevel is cut above a rounded lower edge.
    f = [
        _box("foot", "base", (0, 1, 6), 76, length+16, 12, ref=(0, -1, 0),
             rim=2.8, edge="bottom", chamfer=4.4 if style in (0, 2) else 3),
        _rounded("back", "join", place(0, height/2-5, -6), length, height+10,
                 12, 11, front, rim=2.7, blend=2.5),
    ]
    for i in range(n):
        x = (i-(n-1)/2)*spacing
        key = f"light-{i+1}"
        rise = (37, 43-13*abs(2*x/(spacing*n)), 32, 31+12*(i % 2), 29)[style]
        if style == 4:
            f.append(_disk(key, "cut", place(x, rise, -6), 16, 28, front, bevel=1.4))
        else:
            f.append(_box(key, "cut", place(x, (rise+10)/2, -6), 15, rise-10, 28, front,
                          rim=1.5))
            if style == 2:
                # A rotated square cuts a pointed window above the sill.
                f.append(_box(key+"-peak", "cut", place(x, rise, -6), 14, 14, 28,
                              front, _move(X, up, 1)))
            else:
                f.append(_disk(key+"-arch", "cut", place(x, rise, -6), 15, 28, front))
    gap = 27 if style % 2 else 20
    lip = (length-gap)/2
    for s, side in ((-1, "west"), (1, "east")):
        f.append(_box(side+"-stop", "join", place(s*(gap+lip)/2, 0, 19), lip, 27, 10,
                      front, rim=2.4, blend=1.4))
    ports = style % 2
    if ports:
        f.append(_disk("cord", "cut", (0, -12, 5), 15, 30, bevel=1.5))
        f.append(_disk("race", "cut", (0, 15, 0), 13, 55, Y, blend=0.9))
    feature = "A channel takes the lead to the back." if ports else "Split lips leave the middle accessible."
    return _item("Arcade reading stands", f"{title} rest with {n} windows",
                 f"The back leans {lean} degrees to support a phone or pocket notebook. {feature}",
                 n+4*style, [-63, 25], 2.16+(n-2)*0.23, f, n+ports)


def _palettes(n, style):
    title = ("Petal", "Shell", "Pebble", "Lagoon", "Sundial")[style]
    # A fan leaves an unbroken neck for the thumb loop. The center well
    # remains clear even in the largest layout.
    start = math.radians((52, 48, 51, 56, 50)[style])
    r = 31+2.4*(n-5)
    diameter = min(25, 2*r*math.sin((math.pi-start)/(n-1))-4)
    shoulder = r+diameter/2
    outside = shoulder+(1 if style in (0, 3) else 5)
    rests = 2 if style in (1, 4) else 1
    thumb = (outside+(21 if rests == 2 else 15), 0, 8)
    f = [
        _disk("body", "base", (0, 0, 8), 2*outside, 16, rim=3.6),
        _disk("bridge", "join", (outside, 0, 8), 43, 16, rim=3.6, blend=2.5),
        _disk("grip", "join", thumb, 49, 16, rim=3.6, blend=3.2),
        _disk("thumb", "cut", thumb, 26+style, 32),
        _seam("thumb", 2.4),
    ]
    for i in range(n):
        angle = start+(math.tau-2*start)*i/(n-1)
        x, y = r*math.cos(angle), r*math.sin(angle)
        name = f"pigment-{i+1}"
        if style in (0, 3):
            f.append(_disk(name+"-pad", "join", (x, y, 8), diameter+9, 16,
                           rim=3.1, blend=1))
        if style == 2 or (style == 4 and i % 2 == 0):
            f.append(_disk(name, "cut", (x, y, 15), diameter, 16,
                           rim=4.2, bevel=0.7))
        else:
            f.append(_tool(name, "cut", "sphere", (x, y, 18.5), diameter, 0,
                           blend=1.05))
    if style in (1, 3):
        # The corner centers lie inside a reserved disk. The corner radius
        # and a five millimetre divider separate the mix from every cup.
        space = r-diameter/2-5-7
        f.append(_rounded("mix", "cut", (0, 0, 15), 14+1.6*space, 14+1.2*space, 15, 7,
                          rim=3.2, blend=1.2))
    else:
        f.append(_disk("mix", "cut", (0, 0, 15), 2*r-diameter-10, 16,
                       rim=3.6, blend=1.15))
    # Clear the outer edge of the two cups nearest the grip.
    for j in range(rests):
        x = r*math.cos(start)+diameter/2+5.5+9.5*j
        f.append(_disk(f"brush-seat-{j+1}", "cut", (x, 0, 17), 7.2, 2*outside+12,
                       Y, blend=0.8))
    text = "One groove cradles a brush." if rests == 1 else "Twin grooves separate wet brushes."
    if style == 3:
        eye = (-outside-4, 0, 8)
        f.append(_disk("hanger", "join", eye, 22, 16, rim=2.8, blend=2))
        f.append(_disk("hanger-hole", "cut", eye, 10, 24, bevel=1.4))
        text = "An extra eye lets the palette dry on a peg."
    elif style == 4:
        text = "Flat and curved cups keep dry and liquid colors apart."
    return _item("Pocket paint palettes", f"{title} palette for {n} colors",
                 f"{n} paint cups encircle a mixing well beside a rounded thumb loop. {text}",
                 3*style+n+1, [-71, 53], 1.98+(n-5)*0.07, f, 1+int(style == 3))


def designs():
    """Enumerate independent histories in gallery order."""
    for make, start in ((_reeds, 5), (_hooks, 0), (_combs, 3), (_stands, 2), (_palettes, 5)):
        for style in range(5):
            for n in range(start, start+5):
                yield make(n, style)
