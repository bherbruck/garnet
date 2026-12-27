#!/usr/bin/env python3
"""Exercise Garnet's Python/OCP companion with brep-bench's OCCT recipes.

Install into a separate brep-bench checkout with --install PATH. Construction
uses the upstream OCCT case and its helpers unchanged. Garnet checks the body,
writes it and independently reads it back. This does not run Blood.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import time

NAME = "garnet-occt"
HERE = Path(__file__).resolve().parent


def install(root):
    """Register a local OCCT integration run without editing cases or grading."""
    root = root.resolve()
    config = root / "kernels.json"
    manifest = json.loads(config.read_text(encoding="utf-8"))
    entries = manifest["kernels"]
    if any(row["name"] == NAME for row in entries):
        raise SystemExit(f"{NAME} already registered. Use a fresh checkout.")
    upstream = next(row for row in entries if row["name"] == "occt")
    target = root / "kernels" / NAME
    # Keep upstream licenses in the benchmark root. The recipes and their
    # workaround annotations are copied verbatim, including the OCCT helpers.
    shutil.copytree(root / "kernels" / "occt", target,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for script in ("companion_bench.py", "brep.py"):
        shutil.copyfile(HERE / script, target / script)
    cmd = ["python3", f"kernels/{NAME}/companion_bench.py"]
    entries.append({
        "name": NAME, "kernel": upstream["kernel"], "license": upstream["license"],
        "backend": "Open CASCADE", "frontend": "Garnet Python companion with OCCT recipes",
        "source": upstream["source"].replace("kernels/occt/", f"kernels/{NAME}/"),
        "command": cmd, "version": [*cmd, "--version"], "step": True,
    })
    config.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Run from {root} with python3 harness/run.py --kernel {NAME}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, metavar="CHECKOUT")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("case", nargs="?")
    parser.add_argument("stl", nargs="?")
    parser.add_argument("step", nargs="?")
    args = parser.parse_args()
    if args.install:
        install(args.install)
        return
    import brep
    if args.version:
        print(f"Garnet companion / OCCT recipes via OCP {brep.OCP.__version__} (Python)")
        return
    if not args.stl or not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", args.case or ""):
        parser.error("expected CATEGORY/CASE OUT.stl [OUT.step]")
    if not (HERE / "run.py").is_file():
        parser.error("run the installed copy in a brep-bench checkout")
    # run.py is the unmodified upstream OCCT runner. Import only its recipe
    # loader and protocol helpers. Its STEP writer is never called.
    import run as occt
    from OCP.Message import Message
    messenger = Message.DefaultMessenger_s()
    while messenger.Printers().Size():
        messenger.RemovePrinter(messenger.Printers().First())
    try:
        recipe = occt.implementation(args.case)
    except FileNotFoundError:
        raise SystemExit(f"No implementation for {args.case}")
    occt.pause()
    start = time.perf_counter()
    try:
        shape = recipe.build()
        try:
            solid = brep.checked(shape, "Garnet companion")
        except ValueError as exc:
            raise occt.Refused(str(exc)) from exc
        if args.step:
            try:
                brep.export(solid, args.step)
            except ValueError as exc:
                # SPEC 1.23 requires runner measurements and triangles when
                # the STEP writer declines. A failed publication stays visible.
                reply = occt.measure(solid, args.stl)
                reply["step_error"] = str(exc)
            else:
                reply = {"status": "ok"}
        else:
            reply = occt.measure(solid, args.stl)
    except occt.Refused as exc:
        reply = {"status": "refused", "reason": str(exc)}
    # Let any unexpected exception reach the harness as a crash.
    reply["seconds"] = time.perf_counter() - start
    print(json.dumps(reply), flush=True)
    occt.pause()


if __name__ == "__main__":
    main()

