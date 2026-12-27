"""Check whole circular extrusion designs from the pinned CADEvolve sample.

Only accept literal, unbranched XY circle and annulus sketches. Reject every
other syntax. No CadQuery input is executed. Compare with analytic invariants.
"""
import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import subprocess

from adapter import EXPECTED
from feature_audit import FRAME, REL, dimensions, literal


def design(code):
    stmts = ast.parse(code).body
    if len(stmts) not in (5, 6) or ast.unparse(stmts[0]) != "import cadquery as cq":
        return
    prev = "cq"
    names = {"cq", "result"}
    origin = None
    radii = []
    for i, stmt in enumerate(stmts[1:], 1):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)):
            return
        name = stmt.targets[0].id
        node = stmt.value
        if i == len(stmts) - 1:
            if name == "result" and isinstance(node, ast.Name) and node.id == prev:
                return origin, radii, height
            return
        if (name in names or not isinstance(node, ast.Call)
                or not isinstance(node.func, ast.Attribute)
                or not isinstance(node.func.value, ast.Name) or node.func.value.id != prev):
            return
        names.add(name)
        prev = name
        method = node.func.attr
        if i == 1:
            if (method != "Workplane" or len(node.args) != 1
                    or not isinstance(node.args[0], ast.Constant) or node.args[0].value != "XY"
                    or len(node.keywords) != 1 or node.keywords[0].arg != "origin"):
                return
            point = node.keywords[0].value
            if not isinstance(point, ast.Tuple) or len(point.elts) != 3:
                return
            origin = [literal(v) for v in point.elts]
        elif i == len(stmts) - 2:
            if method != "extrude":
                return
            height, = dimensions(node, 1, ("both",))
            if node.keywords:
                if len(node.keywords) != 1 or literal(node.keywords[0].value) != 1:
                    return
                origin[2] -= abs(height)
                height = 2 * abs(height)
            if height <= 0:
                return
        else:
            if method != "circle":
                return
            radius, = dimensions(node, 1)
            if radius <= 0 or (radii and radius >= radii[0]):
                return
            radii.append(radius)


def check(ask, origin, radii, height):
    x, y, z = origin
    outer, inner = radii[0], radii[1] if len(radii) == 2 else 0
    ask("reset")
    def cylinder(r, start, h):
        return ask("cylinder", frame=dict(FRAME, origin=[x, y, start]), radius=r, height=h)
    solid = cylinder(outer, z, height)
    if inner:
        tool = cylinder(inner, z - 1, height + 2)
        solid = ask("difference", a=solid, b=tool)
    cap = math.pi * (outer**2 - inner**2)
    targets = dict(volume=cap*height, area=2*cap + 2*math.pi*(outer+inner)*height,
                   centroid=[x, y, z + height/2],
                   bounding_box=[[x-outer, y-outer, z], [x+outer, y+outer, z+height]],
                   betti=[1, int(inner > 0), 0], check=[])
    def equal(a, b):
        if isinstance(b, list):
            return (isinstance(a, list) and len(a) == len(b)
                    and all(equal(u, v) for u, v in zip(a, b)))
        return math.isclose(a, b, rel_tol=REL, abs_tol=REL)
    return [cmd for cmd, target in targets.items() if not equal(ask(cmd, s=solid), target)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sample", type=Path)
    ap.add_argument("--exe", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    data = args.sample.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED:
        raise ValueError("Unexpected sample digest")
    cases = []
    with subprocess.Popen([args.exe, "--conformance"], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        def ask(cmd, **params):
            p.stdin.write(json.dumps(dict(cmd=cmd, **params)) + "\n")
            p.stdin.flush()
            response = json.loads(p.stdout.readline())
            if "ok" not in response:
                raise RuntimeError(cmd)
            return response["ok"]
        for n, line in enumerate(data.splitlines(), 1):
            try:
                sketch = design(json.loads(line)["code"])
            except ValueError:
                continue
            if sketch is None:
                continue
            try:
                errors = check(ask, *sketch)
            except RuntimeError as e:
                errors = [str(e)]
            cases.append(dict(row=n, loops=len(sketch[1]), failures=errors))
    if p.returncode:
        raise SystemExit(p.returncode)
    passed = sum(not c["failures"] for c in cases)
    report = dict(sample_sha256=EXPECTED, passed=passed, selected=len(cases), cases=cases)
    args.out.write_text(json.dumps(report, indent=2)+"\n")
    print(passed, "of", len(cases))
    return int(not cases or passed != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
