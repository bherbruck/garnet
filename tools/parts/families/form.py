"""Five collections of one-piece furnishings and spatial studies in millimetres."""

from math import cos, hypot, pi, sin, tau


X = (1, 0, 0)
Z = (0, 0, 1)
FRONT = (0, -1, 0)


def vec(p):
    return dict(zip("xyz", (round(a, 7) for a in p)))


def polar(radius, a, z):
    return radius*cos(a), radius*sin(a), z


def outline(vertices):
    """Counterclockwise local profile, closed by the last span."""
    pts = [dict(x=round(x, 5), y=round(y, 5)) for x, y in vertices]
    return [dict(points=[a, b]) for a, b in zip(pts, pts[1:] + pts[:1])]


class Casting:
    def __init__(self):
        self.steps = []

    def add(self, name, kind, p, length, width, height, *, axis=Z, ref=X, rim=0,
            bevel=0, blend=0, cut=False, profile=None):
        f = dict(id=name, op="cut" if cut else ("join" if self.steps else "base"),
                 kind=kind, at=vec(p), height=round(height, 6))
        if kind == "custom":
            f["spans"] = outline(profile)
        else:
            f["length"] = round(length, 6)
            if kind == "box":
                f["width"] = round(width, 6)
        if axis != Z:
            f["axis"] = vec(axis)
        if ref != X:
            f["ref"] = vec(ref)
        if blend:
            f["blend"] = blend
        if rim:
            f["rim"] = rim
        if bevel:
            f["chamfer"] = bevel
        self.steps.append(f)

    def prism(self, name, p, profile, h, **options):
        self.add(name, "custom", p, 0, 0, h, profile=profile, **options)

    def box(self, name, p, length, width, height, **options):
        self.add(name, "box", p, length, width, height, **options)

    def disc(self, name, p, diameter, height, **options):
        self.add(name, "circle", p, diameter, 0, height, **options)

    def ball(self, name, p, diameter, **options):
        self.add(name, "sphere", p, diameter, 0, diameter, **options)

    def bar(self, name, a, b, diameter, *, extension=0, blend=0, shape="round"):
        d = tuple(v-u for u, v in zip(a, b))
        length = hypot(*d)
        m = tuple((u+v)/2 for u, v in zip(a, b))
        axis = tuple(x/length for x in d)
        ref = X if abs(axis[0]) < .9 else (0, 1, 0)
        if shape == "blade":
            self.box(name, m, diameter, diameter*.82, length+extension,
                     axis=axis, ref=ref, blend=blend, bevel=1.6)
        else:
            self.disc(name, m, diameter, length+extension,
                      axis=axis, ref=ref, blend=blend)

    def finish(self, name, family, description, color, camera, genus, pitch):
        return dict(name=name, family=family, description=description,
                    color=color, camera=camera, genus=genus,
                    history=dict(pitch=round(pitch, 3), features=self.steps))


def arcade(style, count):
    """The two-dimensional aperture profiles lie in the front elevation."""
    casting = Casting()
    stride = (23, 22, 25, 23, 24)[style]
    span = count*stride+6
    s = span/2
    h = (48, 54, 46, 51, 49)[style]
    centres = [(j-(count-1)/2)*stride for j in range(count)]
    casting.box("screen", (0, 0, h/2), span, 9, h, rim=1.25)
    casting.box("plinth", (0, 0, 2.5), span+7, 16, 7, bevel=2.3, blend=.9)
    casting.box("sill", (0, 0, 7), span+2, 12, 5, rim=1.4, blend=.8)
    # Each opening crosses the full thickness. Blind mouldings leave the
    # aperture count unchanged.
    extra = 0
    if style == 0:
        casting.box("entablature", (0, 0, h), span+5, 15, 6, rim=1.7, blend=1.3)
        for j, x in enumerate(centres):
            casting.disc(f"oculus-{j+1}", (x, 0, 42), 5.4, 24, axis=FRONT, cut=True, blend=.6)
            extra += 1
    elif style == 1:
        rise = 12+count
        roof = [(-s-2, -2), (s+2, -2), (s+2, 2), (0, rise+2), (-s-2, 2)]
        casting.prism("pediment", (0, 0, h), roof, 13, axis=FRONT, rim=1.4)
        casting.disc("gable-eye", (0, 0, h+5), 7, 24, axis=FRONT, cut=True, blend=.8)
        extra = 1
    elif style == 2:
        for j in range(3):
            casting.box(f"terrace-{j+1}", (0, 0, h+4*j), span*(1-j*.26),
                        14-2*j, 6, bevel=2.5, blend=.8)
    elif style == 3:
        casting.box("parapet", (0, 0, h), span+4, 14, 6, rim=1.4)
        for j in range(count+1):
            casting.box(f"merlon-{j+1}", ((j-count/2)*stride, 0, h+5),
                        10, 11, 10, bevel=3.4, blend=1.3)
    else:
        for j, x in enumerate(centres):
            casting.disc(f"scallop-{j+1}", (x, 0, h-1), 25, 11, axis=FRONT, rim=1.7)
            casting.prism(f"diamond-{j+1}", (x, 0, h+1),
                          [(0, -5), (5, 0), (0, 5), (-5, 0)], 20, axis=FRONT,
                          cut=True, blend=.65)
            extra += 1
    for j, x in enumerate(centres):
        profiles = [
            [(-7, 12), (7, 12)] + [(7*cos(k*pi/10), 28+7*sin(k*pi/10)) for k in range(11)],
            [(-6.5, 13), (6.5, 13), (6.5, 34), (4, 41), (0, 47), (-4, 41), (-6.5, 34)],
            [(-8, 13), (8, 13), (8, 31), (4, 31), (4, 38),
             (-4, 38), (-4, 31), (-8, 31)],
            [(-5, 13), (5, 13)] + [(8*cos(-.89+k*(pi+1.78)/12),
                                     34+8*sin(-.89+k*(pi+1.78)/12)) for k in range(13)],
            [(0, 12), (5, 18), (8, 26), (6, 33), (0, 40), (-6, 33), (-8, 26), (-5, 18)]
        ]
        casting.prism(f"light-{j+1}", (x, 0, 0), profiles[style], 25,
                      axis=FRONT, cut=True, blend=1.05)
    finish = ("round arch", "lancet", "stepped", "keyhole", "leaf")[style]
    details = ("round arches below a perforated frieze", "lancet windows under a pierced gable",
               "a stepped lintel and three receding roof courses", "keyhole windows and a crenellated parapet",
               "leaf openings and pierced diamond finials")
    colors = ("#c4754b", "#5889ac", "#ad605c", "#d6ac72", "#448e86")
    name = ("Forum", "Vesper", "Mesa", "Citadel", "Linden")[style]
    return casting.finish(f"{name} {finish} screen, {count} bay" + ("s" if count > 1 else ""),
                          "Arcade screens", f"A {span} mm architectural screen with {details[style]}.",
                          colors[(style+2*count)%5], [-66, 17], count+extra,
                          .86+.151*count+.045*(style in (1, 4)))


def pull(style, count):
    casting = Casting()
    spacing = 32+16*count
    s = spacing/2
    z = (29, 32, 28, 34, 31)[style]
    genus = 0
    if style == 0:
        casting.disc("shaft", (0, 0, z), 12, spacing+20, axis=X, ref=Z, rim=2)
        for j in range(count+2):
            t = j/(count+1)
            casting.ball(f"bead-{j+1}", (-s+spacing*t, 0, z), 15+6*sin(pi*t), blend=1.35)
    elif style == 1:
        # Stagger the crown over the open-web grip.
        profile = [(-s-8, -9), (s+8, -9), (s+8, 4), (s, 9), (0, 13),
                   (-s, 9), (-s-8, 4)]
        casting.prism("truss", (0, 0, z), profile, 13, axis=FRONT, rim=2)
        for j in range(count+1):
            x = (j-count/2)*16
            casting.disc(f"bore-{j+1}", (x, 0, z+1), 10, 25, axis=FRONT, cut=True, blend=1)
            genus += 1
    elif style == 2:
        # The grip is a bent strip in plan, with splayed end blocks.
        ribbon = [(-s-8, -5), (-s, -10), (0, -15), (s, -10), (s+8, -5),
                  (s+8, 5), (s-3, 9), (0, 1), (-s+3, 9), (-s-8, 5)]
        casting.prism("bow", (0, 0, z), ribbon, 13, rim=2.6)
        for j in range(count):
            x = (j-(count-1)/2)*16
            casting.ball(f"finger-cove-{j+1}", (x, -18+4*abs(x)/s, z),
                         14, cut=True, blend=1.6)
    elif style == 3:
        casting.box("lintel", (0, 0, z), spacing+18, 19, 13, bevel=5)
        for j in range(count):
            x = (j-(count-1)/2)*16
            casting.prism(f"piercing-{j+1}", (x, 0, z), [(0, -5.5), (5.5, 0),
                          (0, 5.5), (-5.5, 0)], 24, cut=True, blend=.9)
    else:
        casting.disc("rail", (0, 0, z), 15, spacing+21, axis=X, ref=Z, rim=3.4)
        for j in range(count+1):
            x = (j-count/2)*16
            casting.disc(f"grip-ring-{j+1}", (x, 0, z), 21, 7, axis=X, ref=Z,
                         rim=2, blend=.9)
    for side, x in (("left", -s), ("right", s)):
        if style in (0, 4):
            casting.disc(side+"-post", (x, 0, z/2), 12, z, blend=2)
            casting.disc(side+"-rose", (x, 0, 3.5), 23, 7, rim=2, blend=2)
        else:
            casting.box(side+"-post", (x, 0, z/2), 13, 14, z, rim=2, blend=2)
            casting.box(side+"-pad", (x, 0, 3.5), 21, 22, 7, bevel=3, blend=1)
        casting.disc(side+"-socket", (x, 0, 4), 6, 22, cut=True, blend=.75)
    if style == 3:
        genus = count
    form = ("Pearl bead", "Spandrel", "Crescent", "Harlequin", "Reeded")[style]
    detail = (f"{count+2} graduated beads on a turned shaft",
              f"{count+1} circular windows through a pitched web",
              f"a swept plan and {count} scalloped finger rests",
              f"{count} diamond cutouts along a bevelled lintel",
              f"{count+1} rounded collars and flared feet")[style]
    colors = ("#925745", "#bc8745", "#2b8586", "#756686", "#817468")
    return casting.finish(f"{form} pull, {spacing} mm centres", "Cabinet pulls",
                          f"A two-post drawer handle with {detail}. Both feet have blind screw sockets.",
                          colors[(style+3*count)%5], [-58, 31 if style in (2, 3) else 18],
                          genus, .974+.096*count)

def pendant(style, count):
    """Two hollow rims connected by a circuit of ribs, with optional belt."""
    casting = Casting()
    n = count+3
    low = (25, 30, 20, 28, 29)[style]
    high = (25, 16, 20, 26, 19)[style]
    h = (40, 48, 51, 49, 46)[style]+3*count
    genus = n+1
    phase = (0, .6, .25, -.3, 0)[style]
    casting.disc("lower-hoop", (0, 0, 0), 2*low+10, 9, rim=2.3)
    casting.disc("opening", (0, 0, 0), 2*low-10, 18, cut=True, blend=1.25)
    for i in range(n):
        a = i*tau/n
        start, end = polar(low, a, 0), polar(high, a+phase, h)
        if style in (0, 1):
            casting.bar(f"rib-{i+1}", start, end, 8, extension=2, blend=1.6,
                        shape="round" if style == 0 else "blade")
            if style == 0:
                z = h*(.65 if i%2 else .35)
                casting.ball(f"drop-{i+1}", polar(low, a, z), 14, blend=1.65)
        elif style in (2, 3):
            radius = 33 if style == 2 else 16
            corner = polar(radius, a+.5*phase, .45*h)
            casting.bar(f"lower-strut-{i+1}", start, corner, 7.5, extension=3, blend=1.3)
            casting.bar(f"upper-strut-{i+1}", corner, end, 7.5, extension=3, blend=1.3)
            if style == 2:
                casting.ball(f"joint-{i+1}", corner, 12.5, blend=.8)
        else:
            # Adjacent chevrons share the same top node. Each leg is
            # another independent connection between the two hoops.
            end = polar(high, a+pi/n, h)
            casting.bar(f"left-leg-{i+1}", start, end, 7.5, extension=4, blend=1.4)
            casting.bar(f"right-leg-{i+1}", polar(low, a+tau/n, 0), end, 7.5,
                        extension=4, blend=1.4)
            genus += 1
    if style == 3:
        casting.disc("waist-band", (0, 0, .45*h), 43, 9, rim=2.3, blend=1.25)
        casting.disc("waist-bore", (0, 0, .45*h), 22, 15, cut=True, blend=1)
        genus += n
    casting.disc("shoulder", (0, 0, h), high*2+10, 9, rim=2.2, blend=1.3)
    casting.disc("neck", (0, 0, h+5), 26, 12, rim=1.6, blend=1.25)
    casting.disc("cord-port", (0, 0, h), 13, 30, cut=True, blend=1.35)
    style_name = ("Chime", "Pinwheel", "Gem", "Spool", "Chevron")[style]
    detail = ("staggered beads on straight rods", "canted blades between flared rims",
              "faceted ribs with spherical joints", "a hollow waist band gathering the uprights",
              "paired diagonal struts beneath a narrow crown")[style]
    colors = ("#b67f38", "#428c91", "#ce6653", "#719d7d", "#816ca3")
    return casting.finish(f"{style_name} pendant, {n} bays", "Pendant cages",
                          f"A pendant shade with {detail}. Its shoulder sits {h} mm above the lower hoop.",
                          colors[(style+count)%5], [-71+style*6, 24], genus,
                          1.375+.076*count+.12*(style in (3, 4)))

def sculpture(style, count):
    casting = Casting()
    n = count+2
    if style == 0:
        # A (2,q) torus knot has one component precisely for odd q.
        q = 2*count+1
        segments = 26+5*q
        path = []
        for i in range(segments):
            a = tau*i/segments
            path.append(polar(27+count*1.7+9.5*cos(q*a), 2*a, 9.5*sin(q*a)))
        for i, (a, b) in enumerate(zip(path, path[1:]+path[:1])):
            casting.bar(f"strand-{i+1}", a, b, 8, extension=3.7, blend=1.2 if i else 0)
        name = f"Shuttle knot, two by {q}"
        text = f"A single continuous strand passes over and under itself at {q} crossings."
        genus, pitch, angle = 1, 1.06+.107*count, [-54, 57]
    elif style == 1:
        # The equator and two fans form 3n graph edges on n+2 nodes.
        vertices = [polar(28, tau*i/n, 0) for i in range(n)]
        for i, p in enumerate(vertices):
            casting.bar(f"equator-{i+1}", p, vertices[(i+1)%n], 7.6, extension=3)
            casting.ball(f"vertex-{i+1}", p, 12, blend=1.3)
            for tag, z in (("north", 27+count*3), ("south", -28)):
                casting.bar(f"{tag}-{i+1}", p, (0, 0, z), 7.6, extension=2, blend=1.2)
        casting.ball("capital", (0, 0, 27+count*3), 13, blend=1)
        casting.ball("tip", (0, 0, -28), 13, blend=1)
        name = f"Facet cage, {2*n} triangular faces"
        text = f"An asymmetric bipyramid with bead joints around a {n}-sided equator."
        genus, pitch, angle = 2*n-1, 1.04+.081*count, [-77, 15]
    elif style == 2:
        # Truncate the radial windows before the polar axis. The intact
        # caps connect all meridians without thin tips at the poles.
        casting.ball("globe", (0, 0, 0), 66)
        limit = .25*tau/n
        for i in range(2*n):
            a = i*pi/n
            profile = [(r*cos(b), r*sin(b)) for r, b in
                       [(16, -limit*.60), (43, -limit*.60),
                        (43, limit*.60), (16, limit*.60)]]
            casting.prism(f"window-{i+1}", (0, 0, 0), profile, 76,
                          ref=polar(1, a, 0), cut=True, blend=1.05)
        casting.ball("inner-globe", (0, 0, 0), 49, cut=True, blend=1.1)
        casting.disc("stand", (0, 0, -34), 26, 8, rim=2.2, blend=1.3)
        casting.ball("finial", (0, 0, 33), 13, blend=1)
        name = f"Meridian globe, {2*n} ribs"
        text = f"A hollow sphere pierced by {2*n} tapered windows carries a solid finial."
        genus, pitch, angle = 2*n-1, 1.395+.081*count, [-52, 23]
    elif style == 3:
        # Oblique rings lie on planes through the common radial lines.
        for i in range(n):
            a = tau*i/n
            axis = (-sin(a), cos(a), .58)
            pos = polar(24, a, 0)
            casting.disc(f"petal-{i+1}", pos, 41, 7.5, rim=1.9, axis=axis, ref=Z)
            casting.disc(f"eye-{i+1}", pos, 25, 15, cut=True, blend=1.15,
                         axis=axis, ref=Z)
        casting.ball("heart", (0, 0, 0), 31, blend=1.6)
        name = f"Cyclamen study, {n} petals"
        text = f"A whorl of {n} tilted rings opens around a spherical hub."
        genus, pitch, angle = n, 1.16+.076*count, [-78, 45]
    else:
        # Every cantilevered annulus joins the mast independently.
        step = 13
        casting.disc("mast", (0, 0, (n-1)*step/2), 13, (n-1)*step+12, rim=2.2)
        for i in range(n):
            a = (i-(n-1)/2)*pi*.37
            p = polar(18, a, step*i)
            casting.disc(f"terrace-{i+1}", p, 40, 7.5, rim=1.8, blend=1.4)
            casting.disc(f"skylight-{i+1}", p, 22, 11.5, cut=True, blend=.9)
        casting.disc("pedestal", (0, 0, -8), 33, 8, rim=2, blend=1.3)
        name = f"Helix mobile, {n} rings"
        text = f"A spiral of {n} cantilevered hoops climbs a central mast in {step} mm steps."
        genus, pitch, angle = n, 1.12+.12*count, [-61, 27]
    colors = ("#be4e66", "#3c84a0", "#a1794f", "#8371b1", "#379388")
    return casting.finish(name, "Spatial studies", text, colors[(count+style*2)%5],
                          angle, genus, pitch)

def caddy(style, count):
    casting = Casting()
    n = count+1
    genus = 0
    if style == 0:
        span = 17*n+7
        casting.box("tray", (0, 0, 4), span, 64, 8, rim=2)
        for tag, y in (("front", -23), ("rear", 23)):
            casting.box(tag+"-comb", (0, y, 14), span-4, 10, 17, bevel=3, blend=1.3)
        for i in range(n):
            x = (i-(n-1)/2)*17
            casting.disc(f"saddle-{i+1}", (x, 0, 22), 12.5, 72, axis=FRONT, cut=True, blend=1)
        casting.box("central-well", (0, 0, 9), span-12, 25, 11, rim=2.8, cut=True, blend=1.3)
        name = f"Comb rack, {n} pens"
        text = f"Two matching rails cradle {n} pens above a recessed tray for clips."
        pitch, camera = 1.11+.103*count, [-51, 34]
    elif style == 1:
        step = 16
        tilt = (9+2*count)*pi/180
        normal = (0, -cos(tilt), sin(tilt))
        casting.box("deck", (0, 0, 4), 60, step*n+19, 8, bevel=3.6)
        for i in range(n+1):
            y = (i-n/2)*step
            h = 28+i*32/n
            # The local vertical of each divider follows the file lean.
            casting.prism(f"partition-{i+1}", (0, y, 4),
                          [(-27, 0), (27, 0), (27, h-8), (13, h), (-20, h), (-27, h-7)],
                          6.5, axis=normal, rim=1.8, blend=1.3)
            d = .58*h
            casting.disc(f"finger-hole-{i+1}", (0, y+d*sin(tilt), 4+d*cos(tilt)),
                         15, 14, axis=normal, cut=True, blend=1)
        name = f"Folio sorter, {n} slots"
        text = f"Graduated dividers lean {9+2*count} degrees from vertical. Round openings give finger access."
        pitch, camera, genus = 1.33+.21*count, [-42, 29], n+1
    elif style == 2:
        span = 24*n+8
        casting.box("block", (0, 0, 8.5), span, 49, 17, rim=3.4)
        casting.disc("pencil-groove", (0, 13, 18), 15, span+14,
                     axis=X, ref=Z, cut=True, blend=1.2)
        for i in range(n):
            x = (i-(n-1)/2)*24
            casting.ball(f"scoop-{i+1}", (x, -8, 17.5), 20, cut=True, blend=1.15)
        for tag, side in (("left", -1), ("right", 1)):
            casting.box(tag+"-runner", ((span/2-11)*side, 0, -1),
                        13, 40, 8, bevel=3, blend=1.1)
        name = f"Pebble valet, {n} bowls"
        text = f"A pencil groove runs behind {n} spherical scoops. Two chamfered runners lift the tray."
        pitch, camera = 1.04+.142*count, [-61, 39]
    elif style == 3:
        casting.disc("saucer", (0, 0, 4.5), 80, 9, rim=3.2)
        casting.disc("central-cup", (0, 0, 29), 23, 50, rim=2, blend=1.8)
        casting.disc("central-well", (0, 0, 35), 15, 52, cut=True, blend=.95)
        for i in range(n):
            theta = tau*i/n
            slope = .19+.025*count
            axis = polar(slope, theta, 1)
            h = 37+5*(i%2)
            casting.disc(f"socket-{i+1}", polar(27+slope*h/2, theta, 4+h/2),
                         20, h*hypot(1, slope), axis=axis, rim=1.9, blend=1.6)
            casting.disc(f"bore-{i+1}", polar(27+slope*(h/2+5), theta, 9+h/2),
                         12, h*hypot(1, slope), axis=axis, cut=True, blend=.9)
        name = f"Bouquet stand, {n+1} sockets"
        text = f"A vertical brush cup is surrounded by {n} outward-leaning sleeves with closed bottoms."
        pitch, camera = 1.60+.12*count, [-61, 37]
    else:
        sides = n+1
        h = 57+2*count
        casting.disc("foot", (0, 0, 4), 70, 8, rim=2)
        for tag, r, bottom, top in (("shell", 34, 4, h), ("inside", 24, 10, h+10)):
            polygon = [(r*cos(tau*i/sides), r*sin(tau*i/sides)) for i in range(sides)]
            casting.prism(tag, (0, 0, (bottom+top)/2), polygon, top-bottom, rim=2,
                          cut=tag=="inside", blend=1.25)
        for i in range(sides):
            a = tau*(i+.5)/sides
            p = polar(29*cos(pi/sides), a, 0)
            casting.prism(f"window-{i+1}", p, [(-5, 21), (0, 17), (5, 21),
                          (5, h-13), (0, h-8), (-5, h-13)], 22, axis=polar(1, a, 0),
                          ref=polar(1, a+pi/2, 0), cut=True, blend=.95)
        name = f"Atrium cup, {sides} facets"
        text = f"A polygonal pencil cup with {sides} pointed windows and a solid circular foot."
        pitch, camera, genus = 1.52+.089*count, [-72, 29], sides
    colors = ("#5681a1", "#c76c49", "#969548", "#337e76", "#ad5a74")
    return casting.finish(name, "Desktop organizers", text, colors[(2*style+count)%5],
                          camera, genus, pitch)


def designs():
    for family in (arcade, pull, pendant, sculpture, caddy,):
        for style in range(5):
            for count in range(1, 6):
                yield family(style, count)
