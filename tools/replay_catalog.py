"""Rebuild packaged programs on a live kernel and compare each saved solid."""
import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path
from feature_tree import execute, Kernel, ModelError, DEFAULT, ROOT

def check(doc,expected,actual):
    if len(expected)!=len(actual):
        raise ValueError("step count changed")
    for before,after in zip(expected,actual,strict=True):
        if before.keys()!=after.keys() or any(before[k]!=after[k] for k in before if k!="solids"):
            raise ValueError(f"dependencies changed at {before['id']}")
        for left,right in zip(before["solids"],after["solids"],strict=True):
            if left["id"]!=right["id"]:
                raise ValueError(f"output changed at {before['id']}")
            for m in ("volume","area"):
                if not math.isclose(left[m],right[m],rel_tol=1e-11,abs_tol=1e-10):
                    raise ValueError(f"{left['id']} {m} {left[m]} became {right[m]}")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary",type=Path,default=DEFAULT)
    p.add_argument("--family",action="append",help="Repeat to select multiple families")
    p.add_argument("--catalog",type=Path,default=ROOT/"docs/histories.jsonl.gz")
    p.add_argument("--timeline",type=Path,default=ROOT/"docs/timelines.jsonl.gz")
    a=p.parse_args()
    totals=Counter()
    errors=[]
    with Kernel(a.binary) as k, gzip.open(a.catalog,"rt",encoding="utf8") as docs, gzip.open(a.timeline,"rt",encoding="utf8") as times:
        for doc,(key,expected) in zip(map(json.loads,docs),map(json.loads,times),strict=True):
            if key!=doc["case"]:
                raise ValueError(f"catalog and timeline disagree at {key}")
            if a.family and doc["family"] not in a.family:
                continue
            totals["selected"]+=1
            try:
                actual=execute(k,doc)
                check(doc,expected,actual)
            except (ValueError,ModelError) as e:
                errors.append([key,str(e)])
                continue
            totals["rebuilt"]+=1
            totals["steps"]+=len(actual)
            totals["solids"]+=sum(len(row["solids"]) for row in actual)
    print(json.dumps(dict(counts=totals,errors=errors),indent=2))
    return int(bool(errors) or not totals["selected"])

if __name__=="__main__":
    raise SystemExit(main())

