"""Run the upstream brep-bench harness in a fresh directory, without editing the checkout.

From Linux with Python 3.11+ and Rust (edition 2024), run
python3 tools/bench.py path/to/brep-bench --out /tmp/garnet-run --binary bin/garnet-linux-x86_64
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--binary", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    exe = args.binary.resolve(strict=True)
    upstream = args.upstream.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for name in ("harness", "cases"):
        shutil.copytree(upstream / name, out / name, ignore=shutil.ignore_patterns("target", "__pycache__"))
    kernel = out / "kernels" / "garnet"
    kernel.mkdir(parents=True)
    dst = kernel / "garnet"
    shutil.copy2(exe, dst)
    shutil.copy2(root / "benchmarks" / "modules.toml", kernel / "modules.toml")
    dst.chmod(0o755)
    # This local assessment uses one combined Blood runner. No upstream
    # scripts, grading logic, case files or original results are modified.
    cmd = ["kernels/garnet/garnet", "--bench"]
    entry = {"name": "garnet", "command": cmd, "version": cmd+["--version"],
             "step": True, "backend": "Blood", "frontend": "Blood", "binary": cmd[:1],
             "source": "kernels/garnet/bench.blood"}
    (out/"kernels.json").write_text(json.dumps({"kernels": [entry]}), encoding="utf8")
    flags = {}
    for file in (root / "src").rglob("*.blood"):
        if not file.is_file():
            continue
        shutil.copy2(file, kernel / file.name)
        for name, reason in re.findall(r"(?m)^\s*// workaround ([\w/-]+): (.+)$", file.read_text(encoding="utf8")):
            flags[name] = reason.strip()
    (kernel / "workarounds.toml").write_text(
        "".join(f'{json.dumps(name)} = {json.dumps(reason)}\n' for name, reason in sorted(flags.items())),
        encoding="utf8")
    run = ["python3", "harness/run.py", "--kernel", "garnet", "--jobs", str(args.jobs)]
    subprocess.run(run, check=True, cwd=out)
    results = json.loads((out/"results/garnet.json").read_text(encoding="utf8"))
    rows = results["cases"]
    info = {"upstream": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=upstream, text=True).strip(),
            "sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
            "outcomes": Counter(row["outcome"] for row in rows),
            "cases": {o: sorted(r["case"] for r in rows if r["outcome"] == o)
                      for o in sorted(set(r["outcome"] for r in rows))},
            "probes": Counter(p["outcome"] for row in rows for p in row.get("probes", [])),
            "workarounds": sorted(set(flags).intersection(r["case"] for r in rows if r["outcome"]=="pass"))}
    (out/"summary.json").write_text(json.dumps(info, indent=2)+"\n", encoding="utf8")
    print(json.dumps({key: info[key] for key in ("upstream", "sha256", "outcomes", "probes")}, indent=2))


if __name__ == "__main__":
    main()

