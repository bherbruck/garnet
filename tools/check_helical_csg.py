"""Check a recursive AP214 CSG with OCCT solids independent of Garnet.

Read each manifold solid operand via OCCT and evaluate the CSG with
BRepClass3d at deterministic interior/exterior probes. Optionally compare
against an adapter's STEP interpretation. This does not certify a fused
B-rep. Standalone verification tool, never called by Garnet or its adapter.
"""
import argparse
import json
from pathlib import Path
import random
import re
import shlex
import subprocess
import tempfile

from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN, TopAbs_OUT
from readbench_csg import load, measures


def read_expression(path):
    """For the Garnet AP214 dialect, resolve operations and transfer leaves."""
    # Validate the complete STEP document before isolating its operands.
    reader = load(path)
    text = path.read_text(encoding="ascii")
    roots = re.findall(r"CSG_SHAPE_REPRESENTATION\('',\((#\d+)\),", text)
    if len(roots) != 1:
        raise ValueError("Expected one constructive representation")
    wrappers = dict(re.findall(r"(#\d+)=CSG_SOLID\('',(#\d+)\)", text))
    operators = {key: (op, a, b) for key, op, a, b in re.findall(
        r"(#\d+)=BOOLEAN_RESULT\('',\.(UNION|INTERSECTION|DIFFERENCE)\.,(#\d+),(#\d+)\)", text)}
    leaves = set(re.findall(r"(#\d+)=MANIFOLD_SOLID_BREP\(", text))
    shapes = {}
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        scratch = Path(folder) / "operand.step"
        for key in sorted(leaves):
            one = text.replace("CSG_SHAPE_REPRESENTATION('',(" + roots[0] + "),",
                               "ADVANCED_BREP_SHAPE_REPRESENTATION('',(" + key + "),")
            scratch.write_text(one, encoding="ascii")
            part = load(scratch)
            if part.TransferRoots() != 1:
                raise ValueError(f"Failed to transfer operand {key}")
            shapes[key] = part.OneShape()
    sizes = {key: measures(s) for key, s in shapes.items()}
    classifiers = {key: BRepClass3d_SolidClassifier(s) for key, s in shapes.items()}
    if not classifiers:
        raise ValueError("No manifold solid operands")
    seen = set()

    def classify(key, point, depth):
        if depth > 64:
            raise ValueError("Cyclic or very deep CSG expression")
        seen.add(key)
        if key in wrappers:
            return classify(wrappers[key], point, depth + 1)
        if key in operators:
            op, left, right = operators[key]
            a = classify(left, point, depth + 1)
            b = classify(right, point, depth + 1)
            if op == "UNION":
                return a or b
            if op == "DIFFERENCE":
                return a and not b
            return a and b
        c = classifiers[key]
        c.Perform(point, 1e-7)
        if c.State() not in (TopAbs_IN, TopAbs_OUT):
            raise ValueError(f"Unclassified or boundary probe on {key}")
        return c.State() == TopAbs_IN

    box = Bnd_Box()
    for shape in shapes.values():
        BRepBndLib.AddOptimal_s(shape, box, False, False)
    a = box.CornerMin()
    b = box.CornerMax()
    lo = (a.X(), a.Y(), a.Z())
    hi = (b.X(), b.Y(), b.Z())

    def evaluate(pts):
        values = ["in" if classify(roots[0], gp_Pnt(*p), 0) else "out" for p in pts]
        if seen != set(wrappers) | set(operators) | leaves:
            raise ValueError("Unreachable geometry or operations")
        return values

    return evaluate, sizes, lo, hi, reader.StepModel().NbEntities()


def request(proc, **kwargs):
    proc.stdin.write(json.dumps(kwargs) + "\n")
    proc.stdin.flush()
    result = json.loads(proc.stdout.readline())
    if "ok" not in result:
        raise ValueError(result)
    return result["ok"]


def compare(path, count, adapter):
    evaluate, sizes, lo, hi, entities = read_expression(path)
    gen = random.Random(9137)
    pts = [[gen.uniform(a, b) for a, b in zip(lo, hi)] for _ in range(count)]
    values = evaluate(pts)
    report = dict(file=str(path), entities=entities, operands=sizes, samples=count, inside=values.count("in"))
    if adapter:
        with subprocess.Popen(shlex.split(adapter), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, encoding="utf8") as proc:
            handle = request(proc, cmd="read_step", text=path.read_text(encoding="ascii"))
            got = request(proc, cmd="classify", s=handle, points=pts)
            proc.stdin.close()
        if proc.returncode:
            raise RuntimeError(f"Adapter exited with code {proc.returncode}")
        if len(got) != count:
            raise ValueError("Incomplete classification reply")
        report["disagreements"] = sum(a != b for a, b in zip(values, got))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--samples", type=int, default=1024)
    parser.add_argument("--adapter", help="Optional STEP reader with line-oriented conformance protocol")
    options = parser.parse_args()
    if options.samples < 1:
        parser.error("--samples must be positive")
    failed = False
    for file in options.files:
        report = compare(file, options.samples, options.adapter)
        print(json.dumps(report), flush=True)
        failed |= bool(report.get("disagreements"))
    raise SystemExit(int(failed))
