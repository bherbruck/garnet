"""Check pinned Zero-To-CAD STEP files on Linux. Writes aggregate JSON only."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

MANIFEST = "b912b994f03a81c8e9758751661b51e75a02ecff02ef72454f2094429f6d1b07"
TYPES = ["MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS", "SHELL_BASED_SURFACE_MODEL"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def invoke(*args):
    try:
        proc = subprocess.run(args, timeout=30, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    if proc.returncode == 0:
        return "ok", proc.stdout
    reason = re.sub(r"#\d+", "#", " ".join(proc.stderr.split()))
    if proc.returncode != 1 or not reason.startswith("STEP "):
        raise RuntimeError(f"Unexpected exit {proc.returncode}: {reason}")
    return reason, ""


def exercise(exe, tmp, case, data):
    src, out = tmp / "input.step", tmp / "output.step"
    src.write_bytes(data)
    # The lexical census classifies the source independently of native inspection.
    plain = re.sub(rb"'(?:[^']|'')*'|/\*.*?\*/", b"", data, flags=re.S)
    entities = Counter(t.decode() for t in re.findall(rb"#\s*\d+\s*=\s*(\w+)\s*\(", plain))
    kinds = [t for t in TYPES if entities[t]]
    if len(kinds) != 1 or entities["ADVANCED_FACE"] != case["num_faces"]:
        raise ValueError(f"Unexpected source structure in {case['file']}")
    info, text = invoke(exe, "--inspect", src)
    checks = {}
    if info == "ok":
        counts = {k: int(v) for k, v in re.findall(r"(\w+): (-?\d+)", text)}
        checks["faces"] = counts["faces"]
        checks["solids"] = counts["solids"]
        checks["face_mismatch"] = int(counts["faces"] != case["num_faces"])
        checks["solid_mismatch"] = int(counts["solids"] != entities[TYPES[0]] + entities[TYPES[1]])
    transfer, text = invoke(exe, src, out)
    if out.is_file() != (transfer == "ok"):
        raise RuntimeError(f"Output/exit mismatch in {case['file']}")
    reread = None
    if transfer == "ok":
        status, again = invoke(exe, out)
        reread = "changed" if status == "ok" and text != again else status
        out.unlink()
    return kinds[0], info, transfer, reread, checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="output of sample_zerotocad.py")
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--report", type=Path, default=Path("report.json"))
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    binary = digest(exe.read_bytes())
    raw = (args.folder / "manifest.json").read_bytes()
    if digest(raw) != MANIFEST:
        raise ValueError("Unexpected manifest")
    doc = json.loads(raw)
    cases = doc.pop("cases")
    groups = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases:
            data = (args.folder / "steps" / case["file"]).read_bytes()
            if digest(data) != case["sha256"]:
                raise ValueError(f"Unexpected input {case['file']}")
            kind, info, transfer, reread, checks = exercise(exe, Path(tmp), case, data)
            for key in ("all", kind):
                stats = groups.setdefault(key, dict(files=0, source_faces=0, inspect=Counter(),
                                                    transfer=Counter(), reread=Counter(),
                                                    inspected_counts=Counter()))
                stats["files"] += 1
                stats["source_faces"] += case["num_faces"]
                stats["inspect"][info] += 1
                stats["transfer"][transfer] += 1
                stats["inspected_counts"].update(checks)
                if reread is not None:
                    stats["reread"][reread] += 1
    if binary != digest(exe.read_bytes()):
        raise RuntimeError("Executable changed during run")
    doc.update(manifest_sha256=MANIFEST, executable_sha256=binary, groups=groups)
    args.report.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(groups["all"], indent=2))
    totals = groups["all"]
    if (any("timeout" in totals[k] for k in ("inspect", "transfer"))
            or totals["inspected_counts"]["solid_mismatch"]
            or totals["inspected_counts"]["face_mismatch"]
            or totals["reread"]["ok"] != totals["transfer"]["ok"]):
        raise SystemExit("Unexpected result, inspect report")


if __name__ == "__main__":
    main()
