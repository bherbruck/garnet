"""Build medium-resolution glTF previews in one low-priority OCCT session.

python tools/cache_glb.py gallery92 > cache.jsonl
Use --force to refresh existing medium files. Large STEP inputs and cases
requiring a specialist tessellator keep their existing STL previews.
"""
import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import sys
import time

from tessellate import tessellate


PRIORITY = ("parts", "primitives", "feature", "boolean", "fillet", "chamfer",
            "shell", "edit", "nurbs", "cnc", "integration", "loft", "sweep")
SPECIAL = {"scale/plate-drilled-with-ten-thousand-holes",
           "swept/fine-thread-with-sharp-crests",
           "parts/threaded-shank-run-out-and-pointed"}


def background():
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x40)
    elif hasattr(os, "nice"):
        os.nice(10)


def generate(root, limit, force):
    def key(path):
        group = path.parent.name
        rank = PRIORITY.index(group) if group in PRIORITY else len(PRIORITY)
        size = path.stat().st_size
        # Do not block hundreds of ordinary cases behind a long sweep.
        return size > 900_000, rank, size, path.name

    for step in sorted(root.glob("*/*.step"), key=key):
        ident = step.relative_to(root).with_suffix("").as_posix()
        dest = step.with_suffix(".glb")
        if ident in SPECIAL or step.stat().st_size > limit:
            yield dict(id=ident, status="special" if ident in SPECIAL else "large")
            continue
        if not force and dest.is_file() and dest.stat().st_size > 28:
            yield dict(id=ident, status="existing")
            continue
        started = time.monotonic()
        try:
            data = tessellate(step, output=dest, lod="medium")
            yield dict(id=ident, status="ok", seconds=round(time.monotonic()-started, 3), **data)
        except Exception as error:
            yield dict(id=ident, status="failed", error=str(error))
        gc.collect(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gallery", type=Path)
    parser.add_argument("--limit", type=int, default=4_000_000, help="Maximum input bytes")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.gallery.is_dir():
        parser.error("Missing gallery folder")
    background()
    totals = Counter()
    for row in generate(args.gallery, args.limit, args.force):
        print(json.dumps(row), flush=True)
        totals[row["status"]] += 1
    print(json.dumps(totals), file=sys.stderr, flush=True)
    if totals["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

