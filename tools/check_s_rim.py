"""Independent numerical check of the 80 × 20 × 14 mm S-extrusion at 2 and 3 mm.

Run beside brep.py with SciPy installed. Evaluates the ideal geometry by
integrating horizontal slices of the cubic profile, without using any OCCT
curves, mesh samples or mass properties in the reference computation.
"""
import json
from functools import lru_cache
from math import cos, hypot, pi

from scipy.integrate import quad
from scipy.optimize import brentq

from brep import build, properties


def integrate(f, lo, hi):
    return quad(f, lo, hi, epsabs=1e-10, epsrel=1e-12)[0]


@lru_cache(None)
def section(d):
    """Area and perimeter of the section inset by d mm from every rim edge."""
    def curve(u):
        # Upper cubic traversed left to right, inward unit normal (dy,-dx)/speed.
        x = 80*u - 40
        y = 10 + 150*u*(1-u)*(1-2*u)
        dy = 150*(1-6*u+6*u*u)
        ddy = 150*(12*u-6)
        speed = hypot(80, dy)
        # The parallel curve tangent is scaled by 1 + d * signed curvature.
        k = 1 + d * 80 * ddy / (speed**3)
        if k <= 0:
            raise ValueError("Inset curve develops a cusp")
        return x+d*dy/speed, y-d*80/speed, 80*k, speed*k

    # Intersect the inset cubic and the two translated end segments.
    a = brentq(lambda u: curve(u)[0]+40-d, 0, 1, xtol=1e-15)
    b = brentq(lambda u: curve(u)[0]-40+d, 0, 1, xtol=1e-15)
    end_length = curve(a)[1] + curve(b)[1]
    if end_length <= 0:
        raise ValueError("Inset consumes a straight end")
    # Central symmetry gives equal contributions from both long sides.
    area = 2*integrate(lambda u: curve(u)[1]*curve(u)[2], a, b)
    perimeter = 2*(integrate(lambda u: curve(u)[3], a, b) + end_length)
    return area, perimeter


def reference(r):
    area, perimeter = section(0)

    # Each rim spans a quarter circle. The vertical height element is
    # r*cos(theta) dtheta and the surface arc element is r dtheta.
    def ring(theta):
        return section(r*(1-cos(theta)))

    volume = area*(14-2*r) + 2*r*integrate(lambda t: cos(t)*ring(t)[0], 0, pi/2)
    surface = 2*section(r)[0] + perimeter*(14-2*r) + 2*r*integrate(lambda t: ring(t)[1], 0, pi/2)
    return dict(volume_mm3=volume, area_mm2=surface)


def compare(r):
    feature = dict(id="S", kind="spline", op="base", length=80, width=20, height=14,
                   amplitude=50, rim=r, edge="both", center=dict(x=0, y=0, z=0),
                   x=dict(x=1, y=0, z=0), y=dict(x=0, y=1, z=0), z=dict(x=0, y=0, z=1))
    occt = properties(build(dict(features=[feature])))
    ideal = reference(r)
    delta = {k: abs(occt[k]/ideal[k]-1) for k in ideal}
    print(json.dumps(dict(radius_mm=r, ideal=ideal, occt=occt, relative_error=delta)))
    if delta["volume_mm3"] > 1e-6 or delta["area_mm2"] > 3e-4:
        raise ValueError("Outside the sample's volume or estimated area regression limits")


if __name__ == "__main__":
    compare(2)
    compare(3)

