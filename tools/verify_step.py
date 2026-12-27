"""Optional independent STEP check for examples/bracket.step using cadquery-ocp."""
from pathlib import Path
from math import isclose
from OCP.STEPControl import STEPControl_Reader
from OCP.IFSelect import IFSelect_RetDone
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID, TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer

def count(shape, kind):
    it = TopExp_Explorer(shape, kind)
    n = 0
    while it.More():
        n += 1
        it.Next()
    return n

path = Path(__file__).resolve().parents[1] / "examples" / "bracket.step"
reader = STEPControl_Reader()
if reader.ReadFile(str(path)) != IFSelect_RetDone or reader.TransferRoots() != 1:
    raise RuntimeError("STEP import failed")
shape = reader.OneShape()
solid_count = count(shape, TopAbs_SOLID)
shell_count = count(shape, TopAbs_SHELL)
valid = BRepCheck_Analyzer(shape).IsValid()
props = GProp_GProps()
BRepGProp.VolumeProperties_s(shape, props)
volume = props.Mass()
BRepGProp.SurfaceProperties_s(shape, props)
area = props.Mass()
print(f"valid={valid} solids={solid_count} shells={shell_count} volume={volume:.9f} mm^3 area={area:.9f} mm^2")
# Direct dimensional calculation in mm, independent of the CSG evaluation.
expected = 96*60*8 + 96*8*48 + 2*8*14*16 - 2*10*26*8 - 44*8*18 - 20*8*8
if not (valid and solid_count == shell_count == 1 and
        isclose(volume, expected, abs_tol=1e-6, rel_tol=0) and
        isclose(area, 24224, abs_tol=1e-6, rel_tol=0)):
    raise RuntimeError("Bracket did not match the reference geometry")
