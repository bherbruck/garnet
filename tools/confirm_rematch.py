"""Recheck saved rematch proposals at a denser angular resolution in Linux or WSL."""

import argparse
import json
import multiprocessing
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import check_sweep


def verify(job):
    exe, path, steps = job
    with tempfile.TemporaryDirectory() as tmp:
        plan = Path(tmp) / "plan.json"
        subprocess.run([exe, "--resolve", path, plan], check=True, timeout=60)
        result = check_sweep.audit(json.loads(plan.read_text(), parse_float=Fraction), steps)
        return {"pair": path.stem, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="existing rematch output folder")
    parser.add_argument("output", type=Path, help="new JSON Lines report file")
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    args = parser.parse_args()
    if not (1 <= args.workers <= 16 and 2 <= args.steps <= 256):
        parser.error("Use 1 to 16 workers and 2 to 256 chords per span")
    paths = sorted(args.folder.glob("????????-????????.json"))
    if not paths:
        parser.error("Expected at least one CADFS proposal")
    failures = 0
    with multiprocessing.Pool(args.workers) as pool, args.output.open("x") as stream:
        for report in pool.imap(verify, [(args.exe.resolve(), path, args.steps) for path in paths]):
            print(json.dumps(report), file=stream, flush=True)
            if not report["passed"]:
                failures += 1
                print(report["pair"], report["reason"])
    print(len(paths) - failures, "of", len(paths), "passed")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
