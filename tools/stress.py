"""Survey every complete STEP member of the first 4 MiB of the pinned CADFS archive.

Data by Pyatov et al., CVPR 2026, CC BY 4.0. See docs/cadfs.md for attribution.
Run under WSL, then run --verify with OCP to check every accepted transfer.
"""
import argparse
import csv
import hashlib
import re
import struct
import subprocess
import zlib
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen
from cadfs import URL
from replay import validate, verify

SIZE = 4194304
SHA = "0dd98895ade4a1d7d6ba04a9f6a8c7ab8bce839aebd27d1082833468ff692b45"

def members(cache):
    if cache.exists():
        data = cache.read_bytes()
    else:
        with urlopen(Request(URL, headers={"Range": f"bytes=0-{SIZE-1}", "Accept-Encoding":"identity"}), timeout=60) as reply:
            validate(reply.status == 206, "Range request not supported")
            data = reply.read(SIZE+1)
    validate(hashlib.sha256(data).hexdigest() == SHA, "CADFS archive prefix digest mismatch")
    if not cache.exists():
        cache.write_bytes(data)
    i = 0
    while i + 30 <= len(data):
        sig, _, flags, method, _, _, crc, n, length, name_length, extra = struct.unpack_from("<4s5H3I2H", data, i)
        validate(sig == b"PK\x03\x04" and not flags, "Unexpected ZIP header")
        start = i + 30 + name_length + extra
        if start+n > len(data):
            break
        name = data[i+30:i+30+name_length].decode()
        if name.endswith(".step"):
            validate(method == 8 and re.fullmatch(r"step/\d{4}/\d{8}\.step", name), name)
            content = zlib.decompress(data[start:start+n], -15)
            validate(len(content) == length and zlib.crc32(content) == crc, name)
            yield Path(name).stem, content
        i = start+n

def invoke(*cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    if p.returncode == 0:
        return "ok", p.stdout
    if p.returncode != 1:
        return f"exit {p.returncode}", ""
    return re.sub(r"STEP #\d+ - ", "", p.stderr.strip()).replace("\n"," "), ""

def survey(args):
    args.folder.mkdir(parents=True, exist_ok=True)
    dest = args.folder / "survey.csv"
    with dest.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id","sha256","topology","transfer","volume_mm3","area_mm2"])
        for key, data in members(args.folder / "prefix.zip"):
            src = args.folder / (key + ".step")
            out = args.folder / (key + ".stp")
            validate(not out.exists(), f"Stale output {out}")
            with src.open("xb") as source:
                source.write(data)
            topo, _ = invoke(args.exe, "--inspect", src)
            status, text = invoke(args.exe, src, out)
            match = re.search(r"volume (\S+) mm\^3\s+\|\s+area (\S+) mm\^2", text)
            validate((status == "ok") == out.exists() == bool(match), key)
            writer.writerow([key,hashlib.sha256(data).hexdigest(),topo,status,*(match.groups() if match else ("",""))])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        survey(args)
    with (args.folder / "survey.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    print(len(rows), "members")
    for name in ["topology","transfer"]:
        print(name, Counter(r[name] for r in rows))
    if args.verify:
        for row in rows:
            if row["transfer"] == "ok":
                stem = args.folder / row["id"]
                validate(hashlib.sha256(stem.with_suffix(".step").read_bytes()).hexdigest() == row["sha256"], row["id"])
                verify(stem.with_suffix(".step"), stem.with_suffix(".stp"),
                       (0,float(row["volume_mm3"]),float(row["area_mm2"])))

if __name__ == "__main__":
    main()
