"""Generate the public search index from the two local registry runs."""
from collections import Counter
import gzip
import json
from pathlib import Path
import tomllib

root = Path(__file__).resolve().parents[1]
docs = root / "docs"
flags = tomllib.loads((root / "benchmarks/workarounds.toml").read_text())
bench = json.loads((docs / "native-cases.json").read_text())
with gzip.open(docs / "springcraft-development.json.gz", "rt") as f:
    spring = json.load(f)

data = {"brep": [], "spring": []}
for case in bench["cases"]:
    cid = case["case"]
    probes = case.get("probes", [])
    data["brep"].append(dict(
        id=cid, test=cid, outcome=case["outcome"], flag=flags.get(cid),
        ms=round(case["seconds"] * 1000, 3), measured=case.get("measured"),
        volume=case.get("volume"), area=case.get("area"),
        probes=[(p["name"], p["outcome"]) for p in probes]))
for case in spring["cases"]:
    checks = Counter(c.get("ok") for c in case["checks"])
    data["spring"].append(dict(
        id=case["id"], test=case["test"], outcome=case["outcome"], result=case["result"],
        ms=round(case["time_ms"], 3), passed=checks[True], failed=checks[False],
        unrun=[c["clause"] for c in case["checks"] if c.get("ok") is None]))
for name, rows in data.items():
    print(name, Counter(r["outcome"] for r in rows))
    assert len({r["id"] for r in rows}) == len(rows)
    rows.sort(key=lambda r: (r["test"], r["id"]))
(docs / "benchmark-index.json").write_text(json.dumps(data, separators=(",", ":"), allow_nan=False)+"\n")
