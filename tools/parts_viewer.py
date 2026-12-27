"""Bundle Garnet OBJ parts and optional feature snapshots into an offline viewer.

Paths are relative to the manifest. A minimal manifest is
{"items":[{"name":"Bracket","parts":[{"name":"Body","obj":"body.obj"}]}]}.
A part may include "color":"#c03452", "explode":[0,0,15] in millimetres
and "history":"file.json". Each item may include "description", "camera"
[yaw, elevation] in degrees and "steps" [{ "name":"Cut", "obj":"cut.obj" }].
Input uses triangulated OBJ in a common right-handed coordinate system, Z up.
"""
import argparse
import base64
import hashlib
import json
import math
import re
import sys
import zlib
from parts.surfaces import compile_history
from array import array
from pathlib import Path

PALETTE = ["#c5435c", "#437a95", "#eda242", "#758393", "#4eab96", "#8b70bd"]


def pack(data):
    if sys.byteorder == "big":
        data.byteswap()
    return data.tobytes()


def mesh(path):
    xyz = array("d")
    indices = array("I")
    with path.open(encoding="utf8") as stream:
        sampled = False
        for number, line in enumerate(stream, 1):
            if number == 1:
                sampled = line.startswith("# Garnet field preview")
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            if fields[0] == "v":
                if len(fields) < 4:
                    raise ValueError(f"{path}:{number}: missing vertex coordinate")
                xyz.extend(map(float, fields[1:4]))
            elif fields[0] == "f":
                if len(fields) != 4:
                    raise ValueError(f"{path}:{number}: expected a triangle")
                for field in fields[1:]:
                    value = int(field.split("/")[0])
                    indices.append(value - 1 if value > 0 else len(xyz) // 3 + value)
    if not xyz or not indices or max(indices) >= len(xyz)//3 or not all(map(math.isfinite, xyz)):
        raise ValueError(f"{path}: invalid or empty geometry")
    lo = [min(xyz[i::3]) for i in range(3)]
    hi = [max(xyz[i::3]) for i in range(3)]
    scale = [65535 / (b - a) if b > a else 0.0 for a, b in zip(lo, hi)]
    points = array("H", (round((x-lo[i%3])*scale[i%3]) for i, x in enumerate(xyz)))
    # Delta coding keeps locally numbered triangle runs small after deflate.
    wide = len(xyz)//3 > 65535
    mask = 0xffffffff if wide else 0xffff
    diffs = array("I" if wide else "H")
    prev = 0
    for i in indices:
        diffs.append((i-prev) & mask)
        prev = i
    payload = zlib.compress(pack(points) + pack(diffs), 6)
    return dict(lo=lo, hi=hi, sampled=sampled, count=len(xyz)//3, triangles=len(indices)//3,
                data=base64.b64encode(payload).decode("ascii"))


def vector(values, length):
    result = list(map(float, values))
    if len(result) != length or not all(map(math.isfinite, result)):
        raise ValueError(f"Expected {length} finite coordinates")
    return result


def bundle(manifest, exe=None, catalog_path=None):
    library = json.loads(manifest.read_text(encoding="utf8"))
    meshes, items, seen = [], [], {}

    def entry(info, index, prefix):
        name = info.get("name") or f"{prefix} {index+1}"
        path = manifest.parent / info["obj"]
        digest = hashlib.sha256(path.read_bytes()).digest()
        if digest not in seen:
            seen[digest] = len(meshes)
            meshes.append(mesh(path))
        color = info.get("color", PALETTE[index % len(PALETTE)])
        if not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ValueError(f"Expected #rrggbb color in {name}")
        part = dict(name=name, mesh=seen[digest], color=color)
        if "explode" in info:
            part["explode"] = vector(info["explode"], 3)
        if info.get("history"):
            raw = (manifest.parent / info["history"]).read_bytes()
            json.loads(raw)
            m = meshes[part["mesh"]]
            if "surface" not in m:
                m["surface"] = compile_history(manifest.parent/info["history"], exe)
            part["history"] = base64.b64encode(raw).decode("ascii")
        if info.get("step"):
            raw = (manifest.parent / info["step"]).read_bytes()
            if not raw.startswith(b"ISO-10303-21;"):
                raise ValueError(f"Bad STEP file for {name}")
            part["step"] = base64.b64encode(raw).decode("ascii")
        return part

    for i, obj in enumerate(library["items"]):
        parts = [entry(p, j, "Part") for j, p in enumerate(obj["parts"])]
        if not parts:
            raise ValueError("An item needs at least one part")
        steps = []
        for j, step in enumerate(obj.get("steps", [])):
            if "obj" in step:
                steps.append(entry({"color": parts[0]["color"], **step}, j, "Step"))
            else:
                steps.append(dict(name=step["name"] if isinstance(step, dict) else str(step)))
        items.append(dict(name=obj.get("name") or f"Model {i+1}",
                          description=obj.get("description") or "", parts=parts, steps=steps,
                          camera=vector(obj.get("camera", [-53, 28]), 2)))
    if catalog_path:
        from parts.thumbs import thumbnail_item
        for item in items:
            item["thumb"] = thumbnail_item(item, meshes)
    if not items:
        raise ValueError("No items")
    template = Path(__file__).with_name("parts_viewer.html").read_text(encoding="utf8")
    icon = (Path(__file__).resolve().parents[1] / "docs/garnet.png").read_bytes()
    data = json.dumps(dict(items=items, meshes=meshes), separators=(",", ":"), allow_nan=False)
    return assemble(template, icon, data, catalog_path.read_text(encoding='utf8') if catalog_path else '[]')


def assemble(template, icon, data, library='[]'):
    folder = Path(__file__).resolve().parent/"parts"
    surface = folder/"surface"
    code = (folder/"mesh_modes.js").read_text(encoding="utf8")+"\n"+(surface/"live.js").read_text(encoding="utf8")+"\n"+(surface/"display.js").read_text(encoding="utf8")
    code += "\n"+(folder/"library.js").read_text(encoding="utf8")
    code += "\n"+(folder/"edit.js").read_text(encoding="utf8")
    shade = template[template.index("      float key=max("):template.index("      color=vec4(rgb,1.);")]
    normals = (surface/"normals.glsl").read_text(encoding="utf8")
    code = code.replace("@@NORMALS@@", normals)
    template = template.replace("@@NORMALS@@", normals)
    code = code.replace("@@SHADE@@", shade).replace("@@WASM@@", base64.b64encode((surface/"view.wasm").read_bytes()).decode())
    template = template.replace("@@LIBRARIES@@", code)
    template = template.replace("@@LIBRARY@@", library.replace("<", "\\u003c"))
    return template.replace("@@ICON@@", base64.b64encode(icon).decode("ascii")).replace(
        "@@DATA@@", data.replace("<", "\\u003c"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--exe", type=Path, help="Native Garnet for resolving field histories")
    parser.add_argument("--library", type=Path, help="Catalog from tools/parts/library.py")
    args = parser.parse_args()
    html = bundle(args.manifest, args.exe, args.library)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf8")
    print(f"Bundled {args.out.name} ({len(html.encode('utf8')):,} bytes)")


if __name__ == "__main__":
    main()
