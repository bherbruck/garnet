"""Editable analytic assembly mount with per-feature STEP exports."""
import argparse
import json
import math
from pathlib import Path
import random
import subprocess
import sys

TOOLS = Path(__file__).resolve().parents[1]


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    args = cli.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    document = json.loads((TOOLS.parent/"examples/parts/mount.json").read_text(encoding="utf8"))
    nodes = {row["id"]:row for row in document["nodes"]}
    rng = random.Random(args.seed)
    # Keep the published example as the nominal design.
    if args.seed != 42:
        nodes["rim"]["radius"] = rng.uniform(.9, 2.5)
        nodes["boretool"]["radius"] = rng.uniform(3, 6)
        nodes["boretool"]["frame"]["origin"][0] += rng.uniform(-2, 2)
    dump(out/"mount.json", document)
    subprocess.run([sys.executable, "-B", TOOLS/"feature_tree.py", out/"mount.json",
                    "--binary", args.exe.resolve(), "--out", out, "--save-steps"],
                   stdout=subprocess.DEVNULL, check=True)
    rows = json.loads((out/"timeline.json").read_text(encoding="utf8"))["features"]
    labels = dict(plate="Extrude plate", joined="Join boss", mount1="Drill first bolt hole",
                  mount4="Complete pattern", bored="Bore through both", rim="Fillet boss rim")
    steps = []
    for i, row in enumerate(rows):
        name = row["id"]
        if name not in labels:
            continue
        vertices, triangles = row["preview"]
        with (out/(name+".obj")).open("w", encoding="ascii") as stream:
            for x, y, z in vertices:
                stream.write(f"v {x} {y} {z}\n")
            for a, b, c in triangles:
                stream.write(f"f {a+1} {b+1} {c+1}\n")
        dump(out/(name+".json"), dict(document, nodes=document["nodes"][:i+1], result=name))
        steps.append(dict(name=labels[name], obj=name+".obj", history=name+".json"))
    r = nodes["rim"]["radius"]
    bore = nodes["boretool"]["radius"]
    loss = 2*math.pi*r*r*(12*(1-math.pi/4)-r*(5/6-math.pi/4))
    expected = 32000 + math.pi*(12**2*14 - 4*3**2*8 - bore**2*22) - loss
    actual = rows[-1]["solids"][0]["volume"]
    if abs(expected-actual)>1e-7:
        raise ValueError(f"Expected {expected}, measured {actual}")
    part = dict(name="Mount", history="mount.json", obj="rim.obj", step="result.step", color="#4384b6")
    item = dict(name="Bearing mount", parts=[part], steps=steps,
                description="Five bores pass through the joined stock. The rim fillet is last. Download the analytic solid as STEP or edit the feature history.")
    dump(out/"manifest.json", dict(items=[item]))


if __name__ == "__main__":
    main()
