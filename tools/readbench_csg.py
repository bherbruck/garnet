"""Independently reconstruct a swept STEP CSG result in Open CASCADE.

Open CASCADE's default representation transfer does not evaluate a CSG tree.
Read its operands as independent B-reps, then evaluate the STEP operation
using OCCT. Restricted to Garnet's single binary CSG expression and two
MANIFOLD_SOLID_BREP operands. Never used by the kernel or its test adapter.
"""
from pathlib import Path
import argparse
import json
import re
import tempfile

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.STEPControl import STEPControl_Reader
from OCP.StepShape import StepShape_CsgShapeRepresentation, StepShape_ManifoldSolidBrep


def load(path):
    reader = STEPControl_Reader()
    if int(reader.ReadFile(str(path))) != 1:
        raise ValueError(f"Could not read {path}")
    model = reader.StepModel()
    for i in range(1, model.NbEntities() + 1):
        if model.IsErrorEntity(i):
            raise ValueError(f"STEP entity {i} failed validation")
    return reader


def measures(shape):
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError("Open CASCADE reported an invalid shape")
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p, 1e-9)
    v = p.Mass()
    BRepGProp.SurfaceProperties_s(shape, p, 1e-9)
    return {"volume": v, "area": p.Mass()}


def inspect(path):
    reader = load(path)
    model = reader.StepModel()
    roots = [model.Entity(i) for i in range(1, model.NbEntities()+1)
             if isinstance(model.Entity(i), StepShape_CsgShapeRepresentation)]
    if len(roots) != 1:
        raise ValueError("Expected one CSG shape representation")
    result = roots[0].ItemsValue(1).TreeRootExpression().BooleanResult()
    operands = (result.FirstOperand().SolidModel(), result.SecondOperand().SolidModel())
    if not all(isinstance(x, StepShape_ManifoldSolidBrep) for x in operands):
        raise ValueError("Expected two manifold solid operands")
    text = path.read_text(encoding="ascii")
    operation, = re.findall(r"BOOLEAN_RESULT\('',\.(UNION|INTERSECTION|DIFFERENCE)\.,#\d+,#\d+\)", text)
    lhs, rhs = re.findall(r"BOOLEAN_RESULT\('',\.\w+\.,(#\d+),(#\d+)\)", text)[0]
    action = {"UNION": BRepAlgoAPI_Fuse, "INTERSECTION": BRepAlgoAPI_Common, "DIFFERENCE": BRepAlgoAPI_Cut}[operation]
    shapes = []
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        scratch = Path(folder) / 'operand.step'
        for key in (lhs, rhs):
            representation = f"ADVANCED_BREP_SHAPE_REPRESENTATION('',({key}),"
            single, count = re.subn(r"CSG_SHAPE_REPRESENTATION\('',\([#\d,]+\),", representation, text)
            if count != 1:
                raise ValueError("Could not isolate CSG operand")
            scratch.write_text(single, encoding="ascii")
            part = load(scratch)
            if part.TransferRoots() != 1:
                raise ValueError("Failed to transfer CSG operand")
            shapes.append(part.OneShape())
    report = {"file": str(path), "operation": operation, "operands": [measures(x) for x in shapes]}
    calc = action(*shapes)
    if not calc.IsDone():
        raise ValueError("Open CASCADE Boolean operation failed")
    report["result"] = measures(calc.Shape())
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs='+', type=Path)
    for p in parser.parse_args().files:
        print(json.dumps(inspect(p)), flush=True)

