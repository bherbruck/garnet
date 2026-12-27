"""Cross-check the default gallery pipe STEP against two finite annuli with communicating bores."""
import argparse
import hashlib
import math
import json
import random
from pathlib import Path
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_OUT, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.gp import gp_Pnt
from tessellate import read_step

def verify(path):
    body = read_step(path)
    assert BRepCheck_Analyzer(body).IsValid()
    parts = TopExp_Explorer(body, TopAbs_SOLID)
    assert parts.More()
    solid = parts.Current()
    parts.Next()
    assert not parts.More()
    check = BRepClass3d_SolidClassifier(solid)
    angle = math.radians(37)
    sa, ca = math.sin(angle), math.cos(angle)
    def test(p, inside):
        check.Perform(gp_Pnt(*p), 1e-7)
        assert check.State() == (TopAbs_IN if inside else TopAbs_OUT), (p,inside,str(check.State()))
    for i in range(-120,121):
        t = i/4
        test((0,0,t),False)
        test((t*sa,0,t*ca),False)
    rng = random.Random(52)
    wall = void = 0
    for i in range(3000):
        x,y,z = rng.uniform(-14,14), rng.uniform(-7,7), rng.uniform(-22,22)
        distances = (math.hypot(x,y), math.hypot(x*ca-z*sa,y))
        closest = min(distances)
        assert abs(z)<30 and abs(x*sa+z*ca)<30
        inside = 4 < closest < 6
        test((x,y,z),inside)
        wall += int(inside)
        void += int(not inside)
    return dict(step_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), valid=True, solids=1,
                bore_axis_samples=482, wall_samples=wall, nonmaterial_samples=void, mismatches=0)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step",type=Path)
    print(json.dumps(verify(cli.parse_args().step),indent=2))

