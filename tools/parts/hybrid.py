"""Join the finished impeller and manifold as a single sculptural casting."""
import argparse
import json
from pathlib import Path

import impeller
import kraken


def design(seed, pitch=0.85):
    wheel, _ = impeller.design(seed, pitch)
    casting, _ = kraken.design(seed, pitch)
    ops = wheel["features"]
    ops.append(dict(id="lower", op="begin"))
    # Fold the manifold's finish records into their original features before
    # instancing. Their named anchors survive the 128-entry history budget.
    by_id = {}
    for f in casting["features"]:
        if f["op"] == "finish":
            if f["kind"] != "seam":
                raise ValueError("Unknown manifold modifier")
            by_id[f["anchor"]]["blend"] = f["blend"]
            continue
        if "anchor" not in f:
            f.update(anchor="seat")
            f["at"]["z"] -= 48
        by_id[f["id"]] = f
        ops.append(f)
    ops.append(dict(id="solder", op="combine", mode="join"))
    ops.append(dict(id="shoulder", op="finish", anchor="solder", kind="seam", blend=1.35))
    # Open out the two passages coaxially to the common plenum.
    ops.append(dict(id="ream", op="cut", anchor="seat", kind="circle",
                    length=13.2, height=58, at=impeller.vector(z=-3)))
    ops.append(dict(id="round", op="finish", kind="seam", anchor="ream", blend=1.0))
    return wheel


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    history = design(args.seed)
    # Gluing the shells along an annulus adds their Euler characteristics.
    # One passage spans both parts, so their 27 handles become 26.
    metrics = impeller.render(args.exe.resolve(), history, args.out, "hybrid", (2-2*12) + (2-2*15))
    impeller.dump(args.out/"audit.json", metrics)
    item = dict(name="Whirligig", description=(
        "The complete impeller is welded onto the manifold. A final reamer opens a shared passage into the spherical chamber. The wheel is fixed."),
        parts=[dict(name="Fused casting", history="hybrid.json", obj="hybrid.obj", color="#9869cc")])
    impeller.dump(args.out/"manifest.json", dict(items=[item]))


if __name__ == "__main__":
    main()
