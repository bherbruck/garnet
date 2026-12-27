"""Exercise both native STEP paths on pinned fixtures and a CADFS archive prefix.

Run on Linux with a built Garnet CLI. See docs/readbench.md for source checkouts,
pinning, dataset credit and the optional OCCT mass comparison on Windows.
"""
import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen
import zlib

REPOS = {
    "springrep": ("springcraft-ai/springrep", "b0c767c5e85cfd3091510fb0f6a57a26e2c81c8a"),
    "brep-conformance": ("springcraft-ai/brep-conformance", "de0905e7dd0e8b45256702013d571794457d4fcd"),
    "brep-bench": ("bmander/brep-bench", "b4b2c7ddeac51a93896a29ec6d9980aa25549e94"),
}
REVISION = "dd76a9b891a6921815fd13c0452afb2d61e5f833"
URL = f"https://huggingface.co/datasets/VladPyatov/CADFS/resolve/{REVISION}/cadfs/dataset/step.zip"
PREFIX = 67108864
PREFIX_SHA256 = "0f976c535758394b278362c2cb677b459ab2b2b3d9d20ee913be500a26ac586a"
MANIFEST = "c1abcbe4c503cab2221786c1e6380c98b7ec3cc532127a7e3a50e3c6ff5f615b"
COLUMNS = ("id suite path bytes sha256 roots inspect inspect_ms solids shells faces loops "
           "edges vertices euler transfer transfer_ms volume_mm3 area_mm2 reread").split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cadfs(cache):
    if cache.exists():
        data = cache.read_bytes()
    else:
        request = Request(URL, headers={"Range": f"bytes=0-{PREFIX-1}", "Accept-Encoding":"identity"})
        with urlopen(request, timeout=120) as response:
            if response.status != 206:
                raise ValueError("CADFS server must support HTTP range requests")
            data = response.read(PREFIX+1)
    if len(data) != PREFIX or digest(data) != PREFIX_SHA256:
        raise ValueError("Unexpected CADFS prefix")
    if not cache.exists():
        with cache.open("xb") as out:
            out.write(data)
    pos = 0
    while pos+30 <= len(data):
        sig, _, flags, method, _, _, crc, size, raw_size, n, extra = struct.unpack_from("<4s5H3I2H", data, pos)
        if sig != b"PK\x03\x04" or flags or method not in (0,8):
            raise ValueError(f"Unexpected ZIP record at {pos}")
        start = pos+30+n+extra
        if start+size > len(data):
            break
        path = data[pos+30:pos+30+n].decode()
        if path.endswith(".step"):
            if not re.fullmatch(r"step/\d{4}/\d{8}\.step",path):
                raise ValueError(path)
            content = zlib.decompress(data[start:start+size], -15)
            if len(content) != raw_size or zlib.crc32(content) != crc:
                raise ValueError(f"Corrupt archive member {path}")
            yield "cadfs", path, content
        pos = start+size


def corpus(folder, cache):
    # Read tracked bytes from pinned Git objects, independent of checkout EOL settings.
    for suite, (_, revision) in REPOS.items():
        git = ["git", "-C", str(folder / suite)]
        names = subprocess.check_output([*git, "ls-tree", "-r", "--name-only", revision])
        for name in names.decode().splitlines():
            if name.lower().endswith((".stp", ".step")):
                yield suite, name, subprocess.check_output([*git, "cat-file", "blob", revision+":"+name])
    nist = folder / "brep-conformance" / "nist"
    for name in sorted(nist.glob("ap*/*.stp")):
        yield "nist", name.relative_to(nist).as_posix(), name.read_bytes()
    yield from cadfs(cache)


def invoke(*cmd):
    started = time.perf_counter()
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=30)
        if p.returncode == 0:
            status = "ok"
        else:
            reason = " ".join(p.stderr.decode(errors="replace").split())
            status = f"exit {p.returncode}: {reason}"
        stdout = p.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired:
        status, stdout = "timeout", ""
    return status, stdout, round(1000*(time.perf_counter()-started),3)


def exercise(exe, tmp, outputs, index, suite, name, data):
    # This independent root census is lexical. It is not a shape validator.
    unquoted = re.sub(rb"'(?:[^']|'')*'|/\*.*?\*/", b"", data, flags=re.S)
    roots = len(re.findall(rb"#\s*\d+\s*=\s*(?:MANIFOLD_SOLID_BREP|BREP_WITH_VOIDS)\s*\(", unquoted))
    src = tmp / "input.step"
    src.write_bytes(data)
    row = dict(id=index, suite=suite, path=name, bytes=len(data), sha256=digest(data), roots=roots)
    status, text, cost = invoke(exe, "--inspect", src)
    row.update(inspect=status, inspect_ms=cost)
    if status == "ok":
        counts = dict(re.findall(r"(\w+): (-?\d+)", text))
        if set(counts) != set(COLUMNS[8:15]):
            raise ValueError(f"unexpected native inspection output {text}")
        row.update(counts)
    out = tmp / f"{index}.step"
    status, text, cost = invoke(exe, src, out)
    row.update(transfer=status, transfer_ms=cost)
    if (status == "ok") != out.is_file():
        raise ValueError(f"output/exit discrepancy for {name}")
    if status == "ok":
        match = re.search(r"volume (\S+) mm\^3\s+\|\s+area (\S+) mm\^2", text)
        if not match:
            raise ValueError(f"unexpected native transfer output {text}")
        checked, again, _ = invoke(exe, out)
        row.update(volume_mm3=match[1], area_mm2=match[2],
                   reread="ok" if checked == "ok" and again == text else checked if checked != "ok" else "changed")
        for suffix, content in (("input",data), ("output",out.read_bytes())):
            with (outputs / f"{index}-{suffix}.step").open("xb") as file:
                file.write(content)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new folder for CSV and accepted STEP pairs")
    parser.add_argument("--repos", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True, help="64 MiB CADFS prefix, fetched if missing")
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--scratch", type=Path, help="temporary data parent, e.g. /dev/shm")
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    binary = digest(exe.read_bytes())
    manifest = hashlib.sha256()
    args.output.mkdir()
    rows = []
    with tempfile.TemporaryDirectory(dir=args.scratch) as temp, \
            (args.output / "readbench.csv").open("x",newline="",encoding="utf-8") as log:
        writer = csv.DictWriter(log,fieldnames=COLUMNS)
        writer.writeheader()
        for index,(suite,name,data) in enumerate(corpus(args.repos, args.cache),1):
            row = exercise(exe, Path(temp), args.output, index, suite, name, data)
            writer.writerow(row)
            manifest.update(f"{suite}/{name} {row['sha256']}\n".encode())
            rows.append(row)
            if index % 250 == 0:
                log.flush()
                print(index, "cases", flush=True)
    print("Executable SHA-256", binary)
    print("Corpus SHA-256", manifest.hexdigest())
    for key in ("suite","inspect","transfer","reread"):
        print(key, Counter(re.sub(r"#\d+", "#",r.get(key,"")) for r in rows))
    disagreements = sum(r["inspect"]=="ok" and int(r["solids"])!=r["roots"] for r in rows)
    if disagreements or binary != digest(exe.read_bytes()):
        raise ValueError(f"root census disagreements {disagreements}, check executable identity")
    if manifest.hexdigest()!=MANIFEST:
        raise ValueError("corpus differs from published inputs")
    if any(r.get("reread","ok")!="ok" or any(not (r[k]=="ok" or r[k].startswith("exit 1: STEP"))
                                              for k in ("inspect","transfer")) for r in rows):
        raise SystemExit("unexpected result, inspect CSV")


if __name__ == "__main__":
    main()
