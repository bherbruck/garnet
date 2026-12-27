"""Exercise editable handles on every accepted native STEP transfer."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess


def ask(process, cmd, **args):
    process.stdin.write(json.dumps(dict(cmd=cmd, **args)) + "\n")
    process.stdin.flush()
    reply = json.loads(process.stdout.readline())
    if "ok" not in reply:
        raise ValueError(f"{cmd}: {reply}")
    return reply["ok"]


def exercise(process, source, row):
    if hashlib.sha256(source).hexdigest() != row["sha256"]:
        raise ValueError("wrong source")
    adv = ask(process, "read_step", text=source.decode("utf-8"))
    text = ask(process, "write_step", s=adv)
    placed = ask(process, "read_step", text=text)
    result = {}
    for stage, handle in (("import",adv),("reread",placed)):
        for prop, units in (("volume","mm3"),("area","mm2")):
            value = ask(process, prop, s=handle)
            result[f"{stage}_{units}"] = value
            if not math.isclose(value, float(row[f"{prop}_{units}"]), rel_tol=1e-10, abs_tol=1e-8):
                raise ValueError(f"{stage} {prop} changed")
    # Subtracting the reimported shape should leave no material.
    empty = ask(process, "difference", a=adv, b=placed)
    result["difference_mm3"] = ask(process, "volume", s=empty)
    if result["difference_mm3"] != 0:
        raise ValueError("nonempty difference")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    args = parser.parse_args()
    failures = total = 0
    columns = "id passed import_mm3 import_mm2 reread_mm3 reread_mm2 difference_mm3 error".split()
    with (args.folder / "readbench.csv").open(encoding="utf-8",newline="") as src, \
            (args.folder / "readbench.session.csv").open("x",encoding="utf-8",newline="") as dest, \
            subprocess.Popen([args.exe.resolve(), "--conformance"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        writer = csv.DictWriter(dest,fieldnames=columns)
        writer.writeheader()
        if "read_step" not in ask(process,"hello")["supports"]:
            raise ValueError("build lacks read_step")
        for row in csv.DictReader(src):
            if row["transfer"] != "ok":
                continue
            total += 1
            idx = row["id"]
            data = (args.folder / f"{idx}-input.step").read_bytes()
            try:
                result = dict(passed=True, **exercise(process,data,row))
            except ValueError as exc:
                result = dict(passed=False, error=str(exc))
                failures += 1
                print(idx, str(exc))
            writer.writerow(dict(id=idx, **result))
            dest.flush()
            ask(process, "reset")
        process.stdin.close()
        if process.wait(timeout=10):
            raise ValueError("unexpected CLI process exit")
    print(total, "session round trips,", failures, "failures")
    return int(failures != 0 or total == 0)


if __name__ == "__main__":
    raise SystemExit(main())

