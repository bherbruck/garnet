"""Regenerate a single curved STEP from an editable Garnet JSON history."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import argparse

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history",type=Path)
    parser.add_argument("step",type=Path)
    parser.add_argument("--stop",type=int,help="last operation to include, 1-based. Zero builds all")
    args = parser.parse_args()
    dest = args.step.resolve()
    if dest.suffix.lower() not in (".step",".stp") or dest == args.history.resolve():
        parser.error("Choose a distinct STEP output")
    history = json.loads(args.history.read_text(encoding="utf-8-sig"))
    if args.stop is not None:
        history["stop"] = args.stop
    engine = (["wsl.exe","--exec"] if os.name == "nt" else []) + ["./bin/garnet-linux-x86_64"]
    (ROOT/".blood").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/".blood") as temp:
        short = Path(temp).resolve().relative_to(ROOT)
        src, plan = short/"history.json", short/"resolved.json"
        (ROOT/src).write_text(json.dumps(history,allow_nan=False),encoding="utf8")
        p = subprocess.run([*engine,"--resolve",src.as_posix(),plan.as_posix()],cwd=ROOT)
        if p.returncode:
            return p.returncode
        from fractions import Fraction
        resolved = json.loads((ROOT/plan).read_text(), parse_float=Fraction)
        standalone = "patches" in resolved
        nets = [resolved] if standalone else [f["net"] for f in resolved["features"] if f["kind"]=="transition"]
        if nets:
            from check_sweep import audit
            for index, net in enumerate(nets,1):
                steps = min(40, 2048 // (len(net["patches"])//3))
                verdict = audit(net, steps)
                if not verdict["passed"]:
                    print(f"Transition {index} failed the full-height polygon check. {verdict}", file=sys.stderr)
                    return 1
        driver = "tools/loft_cad.py" if standalone else "tools/brep.py"
        return subprocess.run([sys.executable,"-B",driver,plan.as_posix(),dest],cwd=ROOT).returncode

if __name__ == "__main__":
    sys.exit(main())
