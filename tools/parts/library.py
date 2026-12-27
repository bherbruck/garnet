"""Compile and audit the Garnet design library with the native field mesher.

Run python3 -B tools/parts/library.py --exe /path/to/garnet --out library-out --jobs 8.
The native report covers the requested pitch. It does not certify the continuous field.
"""
import argparse
import base64
import csv
import hashlib
import importlib
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
if __package__ in ("", None):
    sys.path.insert(0, str(HERE.parent))

from parts.surfaces import compile_history
from parts.thumbs import thumbnail


def catalog():
    for module in sorted((HERE / "families").glob("*.py")):
        if not module.name.startswith("_"):
            yield from importlib.import_module(f"parts.families.{module.stem}").designs()


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def validate(items):
    if not items:
        raise ValueError("No designs found")
    names = set()
    for d in items:
        for key in ("name", "family", "description"):
            if not isinstance(d[key], str) or not d[key].strip():
                raise ValueError(f"Missing {key} in {d.get('name')!r}")
        name = " ".join(d["name"].casefold().split())
        if name in names:
            raise ValueError(f"Duplicate design name {d['name']!r}")
        names.add(name)
        if not (type(d["genus"]) is int and d["genus"] >= 0 and
                re.fullmatch(r"#[a-fA-F0-9]{6}", d["color"]) and
                len(d["camera"]) == 2 and all(map(math.isfinite, d["camera"]))):
            raise ValueError(f"Invalid genus, color or camera in {name}")


def inspect_mesh(exe, src, obj, genus):
    result = subprocess.run([exe, "--mesh", src, obj], capture_output=True, text=True)
    report = result.stdout + result.stderr
    match = re.search(
        r"(\d+) triangles\s*\|\s*MeshReport\s*\{\s*volume:\s*([^,]+),\s*"
        r"area:\s*([^,]+),\s*shells:\s*(\d+),\s*euler:\s*(-?\d+)\s*\}", report)
    if result.returncode or not match:
        raise ValueError(f"Native mesh failed ({result.returncode}) {report.strip()}")
    triangles, volume, area, shells, euler = match.groups()
    triangles, shells, euler = int(triangles), int(shells), int(euler)
    volume, area = float(volume), float(area)
    if not (shells == 1 and euler == 2-2*genus and triangles > 0 and
            0 < volume < math.inf and 0 < area < math.inf):
        raise ValueError(f"Expected one positive shell and genus {genus}, got {report.strip()}")
    raw = obj.read_bytes()
    obj.unlink()
    if raw.count(b"\nf ") != triangles:
        raise ValueError("Native report and OBJ triangle counts disagree")
    lo, hi = [math.inf]*3, [-math.inf]*3
    count = 0
    for line in raw.splitlines():
        if line.startswith(b"v "):
            _, x, y, z = line.split()
            for i, value in enumerate(map(float, (x, y, z))):
                if not math.isfinite(value):
                    raise ValueError("Nonfinite native vertex")
                if value < lo[i]:
                    lo[i] = value
                if value > hi[i]:
                    hi[i] = value
            count += 1
    # Every manifold edge belongs to two faces, so V - F/2 equals chi.
    if 2*count-triangles != 2*euler or any(a >= b for a, b in zip(lo, hi)):
        raise ValueError("Inconsistent OBJ bounds or Euler characteristic")
    checks = dict(vertices=count, triangles=triangles, shells=shells, euler=euler,
                  genus=1-euler//2, volume_mm3=volume, area_mm2=area,
                  mesh_sha256=hashlib.sha256(raw).hexdigest())
    return lo, hi, checks


def compile_item(job):
    number, d, exe, root = job
    try:
        src = root / f"{number:04d}.json"
        history = d["history"]
        raw = (json.dumps(history, ensure_ascii=False, allow_nan=False, indent=2)+"\n").encode()
        src.write_bytes(raw)
        lo, hi, checks = inspect_mesh(exe, src, src.with_suffix(".obj"), d["genus"])
        surface = compile_history(src, exe)
        if not surface or not surface["count"]:
            raise ValueError("Cannot encode this history for the procedural viewer")
        image = thumbnail(surface, lo, hi, d["camera"], d["color"])
        if not image.startswith("data:image/"):
            raise ValueError("Thumbnail is missing its image data URL")
        mesh = dict(lo=lo, hi=hi, triangles=checks["triangles"], procedural=True, surface=surface)
        body = compact(dict(mesh=mesh, history=history))
        item = {k:d[k] for k in ("name", "family", "description", "camera", "color", "genus")}
        item.update(lo=lo, hi=hi, thumb=image,
                    payload=base64.b64encode(zlib.compress(body, 9)).decode("ascii"))
        # Exclude history labels, control names and sampling pitch from the
        # display-geometry fingerprint. The native OBJ has its own digest.
        row = dict(design=f"designs/{src.name}", family=d["family"], name=d["name"],
                   pitch_mm=history["pitch"], expected_genus=d["genus"],
                   features=len(history["features"]), **checks,
                   surface_sha256=hashlib.sha256(base64.b64decode(surface["data"])).hexdigest(),
                   history_sha256=hashlib.sha256(raw).hexdigest())
        return item, row
    except Exception as exc:
        return None, f"{number:04d} {d['name']} ({type(exc).__name__}) {exc}"


def build(items, exe, out, jobs=1):
    items = list(items)
    validate(items)
    items.sort(key=lambda d: (d["family"].casefold(), d["name"].casefold()))
    exe, out = Path(exe).resolve(), Path(out).resolve()
    if jobs < 1 or not exe.is_file():
        raise ValueError("Expected positive --jobs and an existing --exe")
    out.mkdir(parents=True, exist_ok=True)
    # Publish only when all designs and cross-family duplicate checks pass.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        root = Path(tmp)
        work = [(n, d, exe, root) for n, d in enumerate(items, 1)]
        rows, records, errors, seen = [], [], [], {}
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for index, (item, row) in enumerate(pool.map(compile_item, work), 1):
                if item is None:
                    errors.append(row)
                else:
                    for key in ("surface_sha256", "mesh_sha256"):
                        digest = row[key]
                        if digest in seen:
                            errors.append(f"Duplicate {key} for {row['name']} and {seen[digest]}")
                            break
                        seen[digest] = row["name"]
                    records.append(item)
                    rows.append(row)
                if index % 100 == 0:
                    print(f"Checked {index}/{len(items)} ({len(errors)} errors)", flush=True)
        if errors:
            raise ValueError("\n".join(errors))
        with (root/"checks.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator=chr(10))
            writer.writeheader()
            writer.writerows(rows)
        (root/"library.json").write_bytes(compact(records)+b"\n")
        (out/"designs").mkdir(exist_ok=True)
        for row in rows:
            dst = out/row["design"]
            (root/dst.name).replace(dst)
        for key in ("checks.csv", "library.json"):
            (root/key).replace(out/key)
        print(f"Published {len(records)} audited designs across {len({r['family'] for r in rows})} families")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--jobs", type=int, default=1)
    args = cli.parse_args()
    build(catalog(), args.exe, args.out, args.jobs)


if __name__ == "__main__":
    main()
