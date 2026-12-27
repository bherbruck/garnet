"""Garnet field histories for heat management, electronics and robot mechanisms.

Lengths are millimetres. Angles used to place features are in radians.
"""
from math import cos, sin, tau


def v(x, y, z):
    return dict(x=x, y=y, z=z)


def turn(a):
    return v(cos(a), sin(a), 0)


def section(points):
    return [dict(points=[dict(x=x, y=y) for x, y in (a, b)])
            for a, b in zip(points, points[1:] + points[:1])]


class Stock:
    def __init__(self):
        self.features = []

    def tool(self, label, shape, at, length, width, height, cut=False, **kw):
        op = "cut" if cut else ("join" if self.features else "base")
        if shape != "custom":
            kw.update(length=length, width=width)
        self.features.append(dict(id=label, op=op, kind=shape, at=v(*at),
                                  height=height, **kw))

    def block(self, name, at, length, width, height, **kw):
        self.tool(name, "box", at, length, width, height, **kw)

    def disk(self, name, at, diameter, h, **kw):
        self.tool(name, "circle", at, diameter, diameter, h, **kw)

    def profile(self, name, at, pts, h, **kw):
        self.tool(name, "custom", at, 0, 0, h, spans=section(pts), **kw)

    def design(self, family, name, detail, color, view, genus, pitch):
        return dict(family=family, name=name, description=detail, color=color,
                    camera=list(view), genus=genus,
                    history=dict(features=self.features, pitch=round(pitch, 3)))


def spreader(i, j):
    """Open flow channels between fins with five height distributions."""
    part = Stock()
    n = 5+i
    length, width = 18+6.8*n, 36+2*j
    part.block("cold-plate", (0, 0, 0), length, width, 6, rim=1.6)
    styles = ["Crowned", "Sloped", "Twin crest", "Saddle", "Serrated"]
    for k in range(n):
        u = 2*k/(n-1)-1
        height = (20-9*u*u, 16+6*u, 21-12*abs(abs(u)-.5),
                  12+10*u*u, 20-8*(k%2))[j]
        x = (k-(n-1)/2)*6.8
        top = dict(rim=1.4) if j == 0 else dict(chamfer=2.3)
        if j in (2, 3) and u < 0:
            top.update(ref=v(-1, 0, 0))
        part.block(f"fin-{k+1}", (x, 0, 2+height/2), 3.6, width-4,
                   height, blend=1.05, **top)
    # Pass the mill across the entire bank in the taller two arrangements.
    if j >= 3:
        part.block("cross-channel", (0, 0, 18), length+5, 6, 25, cut=True, rim=1)
    rows = 3 if j in (1, 3) else 2
    for side in (-1, 1):
        for k in range(rows):
            at = (side*(length/2-5.5), (width-12)*(k/(rows-1)-.5), 0)
            part.disk(f"mount-{side}-{k}", at, 5, 14, cut=True, blend=.65)
    return part.design("Heat spreaders", f"{styles[j]} heat sink, {n} fins",
                       f"{2*rows} flange holes flank the {width-4} mm fin bank. " +
                       ("A transverse channel opens the center." if j >= 3 else
                        "Straight channels run the full fin depth."),
                       ["#bb6d43", "#427b9d", "#50717e", "#497a85", "#ce7c4c"][j],
                       (38, 30), 2*rows, 1.21+.045*i+.022*j)


def sled(i, j):
    """A ventilated PCB carrier. Socket centers lie on a rectangular grid."""
    part = Stock()
    length, width = 68+6*i, 56+2*j
    x0, y0 = length/2-10, width/2-13
    part.block("tray-floor", (0, 0, 0), length, width, 5, rim=1.35)
    for side in (-1, 1):
        y = side*(width/2-2.25)
        part.block(f"guide-{side}", (0, y, 7), length, 4.5, 12,
                   chamfer=5, blend=1.1)
        if j in (1, 4):
            part.block(f"cable-notch-{side}", (0, y, 12), 16+3*i, 12, 14,
                       cut=True, rim=2.25)
        for end in (-1, 1):
            xy = (end*x0, side*y0)
            part.disk(f"support-{side}-{end}", (*xy, 5), 11, 9.5,
                      rim=1, blend=1.4)
            part.disk(f"pilot-{side}-{end}", (*xy, 4), 5.2, 20, cut=True, blend=.55)
    n = 2+i
    shapes = ["Slotted", "Oval", "Hex", "Diagonal", "Keyhole"]
    for k in range(n):
        x = (k-(n-1)/2)*10.5
        label = f"air-port-{k+1}"
        if j == 1:
            part.block(label, (x, 0, 0), 6, 18, 14, cut=True)
            for side in (-1, 1):
                part.disk(f"{label}-end-{side}", (x, side*9, 0), 6, 14, cut=True)
        elif j == 2:
            part.profile(label, (x, 0, 0),
                         [(0,-12), (3.4,-8), (3.4,8), (0,12), (-3.4,8), (-3.4,-8)],
                         14, cut=True, blend=.6)
        elif j == 4:
            side = 1 if k % 2 else -1
            part.block(label, (x, 0, 0), 4.6, 22, 14, cut=True)
            part.disk(f"{label}-head", (x, side*10, 0), 8, 14, cut=True)
        else:
            part.block(label, (x, 0, 0), 5.7, 23+3*(k%2), 14, cut=True,
                       ref=turn(.29 if j else 0), blend=.8)
    return part.design("PCB sleds", f"{shapes[j]} PCB sled, {n} vents",
                       f"Four bored standoffs on {2*x0:g} by {2*y0:g} mm centers. "
                       "Beveled side guides lead into the tray.",
                       ["#31868e","#538f79","#487ba4","#24826c","#43747d"][j],
                       (-52, 43), n+4, 1.37+.04*i+.023*j)


def finger(i, j):
    """Bent finger link with a through pivot, lightening ports and a comb pad."""
    part = Stock()
    n = i+1
    run = 36+10*i
    bend = 7*j-14
    stop = run+38
    # Use a fixed 16 mm span for the offset between web and gripping pad.
    pts = [(-2,-8), (run,-8), (run+16,bend-8), (stop-4,bend-8),
           (stop,bend-4), (stop,bend+7), (run+16,bend+7),
           (run,8), (-2,8)]
    part.profile("bent-link", (0,0,0), pts, 12, rim=1.45)
    part.disk("bearing-seat", (0,0,0), 25, 19, rim=1.8, blend=1.5)
    part.disk("pin-bore", (0,0,0), 10+1.2*(j%3), 28, cut=True, blend=1)
    part.disk("retainer-step", (0,0,10), 17.5, 6, cut=True)
    for k in range(n):
        x = 21+10*k
        if j in (0, 2, 4):
            part.disk(f"web-eye-{k+1}", (x,0,0), 6.8, 19, cut=True, blend=.7)
        else:
            part.profile(f"web-eye-{k+1}", (x,0,0),
                         [(-3.4,-4), (3.4,-4), (1.7,4), (-1.7,4)],
                         19, cut=True, ref=turn(tau/2*(k%2)), blend=.6)
    part.block("pad-foot", (stop-10,bend+8,0), 20, 6, 17,
               ref=v(-1,0,0), chamfer=3, blend=1.25)
    teeth = 3+j%2
    for k in range(teeth):
        x = stop-10+(k-(teeth-1)/2)*(19/teeth)
        part.block(f"grip-ridge-{k+1}", (x,bend+12.5,0), 10.5/teeth,
                   17, 5, axis=v(0,1,0), chamfer=1.7, blend=.6)
    styles = ["Low", "Drop", "Straight", "Raised", "High"]
    return part.design("Robot fingers", f"{styles[j]} finger, {run} mm shank",
                       f"Pad center Y is {bend+8:g} mm relative to the pivot. "
                       f"{teeth} beveled teeth cross its width.",
                       ["#bc833a","#b86539","#aea687","#c88243","#a67646"][j],
                       (55, 50), n+1, .89+.047*i+.005*abs(j-2))


def yoke(i, j):
    """Bearing pads share one axis. The offset changes the cheek angles."""
    part = Stock()
    x, lift, offset = 21+3*i, 35+abs(j-2)*2, (j-2)*5
    hx, hy = x+8, 27
    pts = [(-hx+6,-hy), (hx-6,-hy), (hx,-hy+6), (hx,hy-6),
           (hx-6,hy), (-hx+6,hy), (-hx,hy-6), (-hx,-hy+6)]
    part.profile("octagonal-base", (0,0,0), pts, 7, rim=1.7)
    upright = dict(axis=v(1,0,0), ref=v(0,1,0))
    for side in (-1,1):
        wall = [(-20,1), (20,1), (20,7), (offset+10,lift),
                (offset-10,lift), (-20,7)]
        part.profile(f"cheek-{side}", (side*x,0,0), wall, 9, **upright, rim=1.2, blend=2)
        part.disk(f"trunnion-{side}", (side*x,offset,lift), 27, 15, **upright,
                  rim=1.8, blend=1.6)
        part.disk(f"bearing-shoulder-{side}", (side*(x+7),offset,lift), 19, 6,
                  **upright, cut=True)
        for row in (-1,1):
            part.disk(f"bed-bolt-{side}-{row}", (side*(x-12),row*18,0), 6, 16,
                      cut=True, blend=.8)
    part.disk("pivot", (0,offset,lift), 11+i*.7, 2*hx+8, **upright, cut=True, blend=.8)
    windows = (0,) if j%2 else (-7,7)
    for k, y in enumerate(windows):
        part.disk(f"web-relief-{k+1}", (0,y+offset/4,13.5),
                  8 if len(windows) == 2 else 11, 2*hx+8, **upright, cut=True, blend=.85)
    if j == 2:
        part.block("ribbon-cable-slot", (0,0,0), 10, 25, 18, cut=True, blend=1)
    else:
        part.disk("harness-port", (0,-offset/3,0), 17+i, 18, cut=True, blend=1)
    lean = ["10 mm forward", "5 mm forward", "centered", "5 mm aft", "10 mm aft"]
    return part.design("Gimbal yokes", f"{2*x-15} mm clear yoke, {lean[j]}",
                       f"The pivot axis sits {lift-3.5:g} mm above the deck. "
                       f"{2*len(windows)} relief holes lighten the uprights.",
                       ["#566fb1","#3d829b","#516882","#7d71a2","#45648e"][j],
                       (-38, 28), 7+2*len(windows), 1.52+.037*i+.012*abs(j-2))


def encoder(i, j):
    """A keyed rotary shutter. Window dimensions follow the local pitch."""
    part = Stock()
    count, radius = 6+2*i, 42+i*2
    part.disk("rotor", (0,0,0), 2*radius, 5.2, rim=1.25)
    part.disk("keyed-hub", (0,0,3), 24, 19, rim=1.75, blend=1.5)
    part.disk("axle", (0,0,2), 9.6, 31, cut=True, blend=.75)
    part.block("keyway", (5.5,0,2), 5, 4, 31, cut=True)
    bolts = 3+j%3
    for k in range(bolts):
        a = tau*(k+.5)/bolts
        part.disk(f"register-{k+1}", (17.5*cos(a),17.5*sin(a),0), 5, 12, cut=True, blend=.6)
    shapes = ["Radial", "Swept", "Round", "Hexagonal", "Reverse sweep"]
    trace = radius-12
    for k in range(count):
        a = tau*k/count
        center = (trace*cos(a), trace*sin(a), 0)
        label = f"pulse-window-{k+1}"
        w = min(9, 1.55*trace/count)
        if j == 2:
            part.disk(label, center, min(13,2.4*w), 13, cut=True, blend=.72)
        elif j == 3:
            pts = [(-6,0), (-3,-w), (3,-w), (6,0), (3,w), (-3,w)]
            part.profile(label, center, pts, 13, ref=turn(a), cut=True, blend=.62)
        else:
            shift = {0:0, 1:2.7, 4:-2.7}[j]
            inner, outer = w*(trace-6)/trace, w*(trace+6)/trace
            pts = [(-6,-inner-shift), (6,-outer+shift), (6,outer+shift), (-6,inner-shift)]
            part.profile(label, center, pts, 13, ref=turn(a), cut=True, blend=.7)
    # An open witness cut identifies the first sector without piercing the ring.
    marker = tau*.5/count
    part.block("index-notch", (radius*cos(marker),radius*sin(marker),0),
               6, 5, 15, ref=turn(marker), cut=True)
    return part.design("Encoder wheels", f"{shapes[j]} encoder, {count} pulses",
                       f"The {2*radius} mm rotor has a keyed hub and {bolts} register holes. "
                       "A rim notch marks the first sector.",
                       ["#b36a38","#d09240","#487e7a","#bc8250","#a5513a"][j],
                       (-61, 55), 1+count+bolts, 1.24+.04*i)


def designs():
    """Yield five mechanism families with 25 distinct geometries apiece."""
    for family in (spreader, sled, finger, yoke, encoder):
        for i in range(5):
            for j in range(5):
                yield family(i, j)
