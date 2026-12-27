"""Generate native parts, audit the assembled meshes and package the viewer."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
VIEWS = {"rook": [-48, 34], "impeller": [-62, 49], "lamp": [-58, 15],
         "vise": [-55, 34], "kraken": [-77, 31], "mount": [-61, 37], "hybrid": [-74, 26],
         "fixtures": [-52, 30], "hardware": [-52, 30], "objects": [-52, 30]}


def run(script, *args):
    subprocess.run([sys.executable, "-B", HERE/script, *args], check=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--library", type=Path, help="Catalog from tools/parts/library.py")
    args = cli.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    items = []
    for key, camera in VIEWS.items():
        folder = out/key
        run(key+".py", "--exe", args.exe.resolve(), "--seed", str(args.seed), "--out", folder)
        for item in json.loads((folder/"manifest.json").read_text(encoding="utf8"))["items"]:
            item.setdefault("camera", camera)
            for p in item["parts"] + item.get("steps", []):
                if "history" not in p and (folder/Path(p["obj"]).with_suffix(".json")).is_file():
                    p["history"] = str(Path(p["obj"]).with_suffix(".json"))
                for field in ("obj", "history", "step"):
                    if field in p:
                        p[field] = key + "/" + p[field]
            items.append(item)
    manifest = out/"manifest.json"
    manifest.write_text(json.dumps(dict(seed=args.seed, items=items), indent=2)+"\n", encoding="utf8")
    run("audit.py", manifest, "--out", out/"audit.json", "--interference")
    run("passages.py", out)
    run("../parts_viewer.py", manifest, "--exe", args.exe.resolve(), "--out", out/"parts.html",
        *(["--library", args.library] if args.library else []))


if __name__ == "__main__":
    main()
