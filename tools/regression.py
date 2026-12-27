"""Compare complete upstream JSON runs by case and parameter-probe identity."""
import argparse
import collections
import gzip
import json
from pathlib import Path

def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as stream:
        cases = json.load(stream)["cases"]
    rows = {}
    def add(key, row):
        if key in rows:
            raise ValueError(f"Duplicate result {key}")
        rows[key] = (row["outcome"], row.get("result"), row.get("family", ""))
    for case in cases:
        key = case.get("case", case.get("id"))
        if not key:
            raise ValueError("Case is missing an ID")
        add(key, case)
        for probe in case.get("probes", []):
            add(f"{key} / {probe['name']}", probe)
    return rows

def compare(before, after):
    old, new = read(before), read(after)
    lost, gained, tier_loss, wrong = [], [], [], []
    for k in sorted(old.keys() | new.keys()):
        a, av, _ = old.get(k, (None, None, None))
        b, bv, _ = new.get(k, (None, None, None))
        if a == "pass" and b != "pass":
            lost.append(k)
        if b == "pass" and a != "pass":
            gained.append(k)
        if a == b == "pass" and av == "1e-7" and bv != av:
            tier_loss.append(k)
        if b in ("fail", "wrong", "timeout", "crash", "error", "invalid", "panic"):
            wrong.append(k)
    return dict(before=len(old), after=len(new), missing=sorted(old.keys()-new.keys()),
                before_pass=sum(a[0]=="pass" for a in old.values()),
                after_pass=sum(a[0]=="pass" for a in new.values()),
                gained=gained, lost=lost, tier_loss=tier_loss, wrong=wrong,
                outcomes=dict(collections.Counter(x[0] for x in new.values())))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    r=compare(args.before,args.after)
    if args.out:
        args.out.write_text(json.dumps(r,indent=2)+"\n", encoding="utf8")
    print({k:len(v) if isinstance(v,list) else v for k,v in r.items()})
    for field in ("lost","tier_loss","missing","wrong"):
        if r[field]:
            print(field,*r[field][:15])
    return int(any(r[k] for k in ("lost","tier_loss","missing","wrong")))

if __name__=="__main__":
    raise SystemExit(main())
