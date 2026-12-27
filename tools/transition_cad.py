"""Place a resolved Garnet loft as a centered solid for subsequent Booleans."""

import math

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Ax3, gp_Trsf

import brep
import loft_cad


def transition_solid(frame, f):
    """Map the lower cap to local -height/2 and the upper to +height/2."""
    height = brep.number(f["height"])
    brep.require(height > 0, "transition requires positive total height")
    brep.require(not any(f.get(key, 0) for key in ("rim", "chamfer", "corner")),
                 "transition supports seam blends only")
    net = f["net"]
    solid = loft_cad.build(net)
    # A standalone loft runs from z=0 to neck + rise + collar. Confirm the
    # cap stations match the resolved tool before using its datum frame.
    patches = net["patches"]
    n = len(patches) // 3
    for ring, row, z in ((patches[:n], 0, 0.0), (patches[-n:], -1, height)):
        brep.require(all(math.isclose(p["z"], z, rel_tol=1e-12, abs_tol=1e-8)
                         for patch in ring for p in patch["rows"][row]),
                     "transition cap position disagrees with total height")

    placement = gp_Trsf()
    base = frame.point(0.0, 0.0, -0.5 * height)
    placement.SetDisplacement(gp_Ax3(), gp_Ax3(frame.axes(base)))
    moved = BRepBuilderAPI_Transform(solid, placement, True)
    brep.require(moved.IsDone(), "transition placement failed")
    return moved.Shape()
