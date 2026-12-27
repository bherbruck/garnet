"""Static feature inventory only. No FeatureScript is executed or redistributed.

CADFS, Pyatov et al. (CVPR 2026), CC BY 4.0. See docs/cadfs.md for full attribution.
"""
import hashlib
import re
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen
from cadfs import URL

SIZE = 4194304
SHA = "28dfd3afd200dd63b7ad6c8eb36b1eec3fa840cf7bf13143808eb538b05e99eb"

def programs(blob):
    if hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError("Unexpected archive prefix")
    pos = 0
    while pos + 30 <= len(blob):
        sig, _, flags, method, _, _, crc, size, length, n, extra = struct.unpack_from("<4s5H3I2H", blob, pos)
        if sig != b"PK\x03\x04" or flags:
            raise ValueError("Unsupported ZIP header")
        name = blob[pos+30:pos+30+n].decode()
        start = pos + 30 + n + extra
        pos = start + size
        if pos > len(blob):
            break
        if name.endswith(".txt"):
            if method != 8:
                raise ValueError("Unexpected ZIP compression")
            source = zlib.decompress(blob[start:pos], -15)
            if zlib.crc32(source) != crc or len(source) != length:
                raise ValueError(name)
            yield source.decode()

if len(sys.argv) > 1:
    data = Path(sys.argv[1]).read_bytes()
else:
    request = Request(URL.replace("step.zip","featurescript_fp.zip"),
                      headers={"Range": f"bytes=0-{SIZE-1}", "Accept-Encoding":"identity"})
    with urlopen(request, timeout=60) as r:
        if r.status != 206:
            raise ValueError("Expected HTTP range")
        data = r.read(SIZE+1)

features = Counter()
sketches = Counter()
extrusions_only = 0
count = 0
for text in programs(data):
    count += 1
    # Lexical proxies for generated call conventions. Remove comments and quoted literals first.
    text = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', ' ', text, flags=re.S)
    calls = set(re.findall(r"\b(\w+)\s*\(\s*context\s*,", text))
    features.update(calls)
    sketches.update(set(re.findall(r"\b(sk\w+)\s*\(\s*sketch\s*,", text)))
    if calls == {"newSketch","extrude"}:
        extrusions_only += 1
print("Complete histories", count)
print("Only newSketch and extrude among context calls", extrusions_only)
for group in features, sketches:
    for name, n in group.most_common():
        print(name, n, f"{100*n/count:.1f}%")
