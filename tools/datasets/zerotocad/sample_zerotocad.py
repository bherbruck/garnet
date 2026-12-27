"""Extract the smallest pinned Zero-To-CAD-100k test shard with pyarrow.
Usage: python sample_zerotocad.py sample
Only STEP bytes, UUIDs, and face counts are read. No dataset code runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import pyarrow.parquet as pq

REPO = "ADSKAILab/Zero-To-CAD-100k"
REV = "48bcf0a8c6fbfb47a27f5662007c24dff8d754ae"
SHARD = "data/test/89_93ae18509d914a69bf2646431db2c6ab_000023_000000-0.parquet"
SHA = "b75585a2cf29b02b67f026df84952531777695c608c058de1ff3aca526cbbd40"
URL = f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/{SHARD}"
SIZE = 58610664


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    base = parser.parse_args().folder
    cache = base / "shard.parquet"
    target = base / "steps"
    target.mkdir(parents=True, exist_ok=True)
    if cache.exists():
        blob = cache.read_bytes()
    else:
        with urlopen(URL, timeout=120) as response:
            blob = response.read(SIZE + 1)
    if len(blob) != SIZE or hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError("Unexpected shard size or SHA-256")
    if not cache.exists():
        with cache.open("xb") as f:
            f.write(blob)
    rows = pq.ParquetFile(cache).read(columns=["uuid", "num_faces", "step_file"]).to_pylist()
    cases = []
    for i, row in enumerate(rows):
        step = row["step_file"]
        if not step.startswith(b"ISO-10303-21;") or not step.rstrip().endswith(b"END-ISO-10303-21;"):
            raise ValueError(f"Bad STEP wrapper for row {i}")
        name = f"ztc_{i:04}.step"
        path = target / name
        if path.exists():
            if path.read_bytes() != step:
                raise ValueError(f"Existing {name} differs from the pinned sample")
        else:
            with path.open("xb") as f:
                f.write(step)
        cases.append(dict(row=i, file=name, uuid=row["uuid"], bytes=len(step),
                          num_faces=row["num_faces"], sha256=hashlib.sha256(step).hexdigest()))
    if len(cases) != 138 or len({x["uuid"] for x in cases}) != 138:
        raise ValueError("Unexpected row count or duplicate UUID")
    doc = dict(dataset=REPO, revision=REV, split="test", shard=SHARD,
               shard_sha256=SHA, license="Apache-2.0", cases=cases)
    (base / "manifest.json").write_bytes((json.dumps(doc, indent=2) + "\n").encode())
    print(len(cases), "STEP files verified")


if __name__ == "__main__":
    main()
