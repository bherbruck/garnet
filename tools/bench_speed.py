"""Compare archived BRep Bench observations, with no kernel runs.

Run from Garnet: python tools/bench_speed.py --upstream ../brep-bench
Ratios above one mean Garnet took less time. These are cross-run observations.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def quantile(values, q):
    # board.js uses nearest rank, including the lower median for even counts.
    return sorted(values)[max(0, math.ceil(q*len(values))-1)]


def distribution(times, ids):
    result = {}
    for metric in ("adjusted", "raw"):
        values = [times[k][metric] for k in ids if times[k][metric] is not None]
        if not values:
            result[metric] = dict(n=0)
            continue
        result[metric] = dict(n=len(values), median_seconds=quantile(values,0.5),
                              p90_seconds=quantile(values,0.9), total_seconds=math.fsum(values),
                              min_seconds=min(values), max_seconds=max(values))
    return result


def load(data, names):
    # harness/site.py keeps only the rows referenced by today's case IDs.
    all_rows = {r["case"]: r for r in data["cases"]}
    if len(all_rows) != len(data["cases"]):
        raise ValueError("Duplicate case ID")
    rows = {k: v for k, v in all_rows.items() if k in names and v["outcome"] != "missing"}
    paused = any(r.get("own_seconds") is not None for r in rows.values())
    startup = data.get("startup") or {}
    measured = bool(startup)
    start = (startup.get("seconds") if measured else
             min((r["seconds"] for r in rows.values() if r.get("seconds") is not None), default=None))
    times = {}
    for key, row in rows.items():
        if row["outcome"] != "pass":
            continue
        raw = row.get("seconds")
        own = row.get("own_seconds")
        places = row.get("time_places", 3)
        # board.js load(): the own array is present for every case or for
        # none. Do not estimate absent values once this runner has paused.
        if paused:
            warm = own
        else:
            warm = None if raw is None else max(0, raw - (start or 0))
        if own is not None:
            floor = 1e-9 if places >= 9 else 1e-6
        else:
            floor = 1e-4 if measured and 10**-places <= 1e-4 else 1e-3
        times[key] = dict(raw=raw, adjusted=warm, floor=floor)
    info = dict(version=data.get("version"), run=data.get("run"), host=data.get("host"),
                startup_seconds=start, startup_measured=measured, paused=paused,
                current_passes=len(times), reported_passes=data["tally"].get("pass", 0),
                unmatched_ids=sorted(set(all_rows)-names))
    return times, info


def compare(garnet, peer, ids, metric):
    # performance.js versus(): both costs use the less precise floor.
    lhs, rhs, ratios, floors = [], [], [], []
    clipped = 0
    for k in sorted(ids):
        a, b = garnet[k][metric], peer[k][metric]
        if a is None or b is None:
            continue
        f = max(garnet[k]["floor"], peer[k]["floor"])
        lhs.append(a)
        rhs.append(b)
        floors.append(f)
        ratios.append(max(b, f) / max(a, f))
        clipped += min(a, b) < f
    if not ratios:
        return dict(n=0)
    return dict(n=len(lhs), peer_over_garnet=math.exp(sum(map(math.log, ratios))/len(ratios)),
                garnet_median_seconds=quantile(lhs,0.5), peer_median_seconds=quantile(rhs,0.5),
                garnet_total_seconds=math.fsum(lhs), peer_total_seconds=math.fsum(rhs),
                garnet_faster=sum(q > 1 for q in ratios), tied=ratios.count(1),
                peer_faster=sum(q < 1 for q in ratios), floor_seconds=dict(Counter(floors)),
                pairs_clipped=clipped)


def report(upstream):
    native = read(DOCS/"native-cases.json")
    summary = read(DOCS/"native-summary.json")
    names = {p.relative_to(upstream/"cases").with_suffix("").as_posix()
             for p in (upstream/"cases").rglob("*.md")}
    if names != {r["case"] for r in native["cases"]}:
        raise ValueError("Expected the same upstream case IDs as the archived Garnet run")
    registered = {r["name"] for r in read(upstream/"kernels.json")["kernels"]}
    garnet, local = load(native, names)
    alternative = set(summary["workarounds"])
    if len(alternative) != len(summary["workarounds"]):
        raise ValueError("Duplicate alternative ID")
    if set(garnet) != set(summary["cases"]["pass"]) or not alternative <= set(garnet):
        raise ValueError("Case IDs or workaround manifest do not match the run")
    peers = {}
    for path in sorted((upstream/"results").glob("*.json")):
        raw = read(path)
        name = raw.get("kernel", raw.get("adapter"))
        if not name or name in peers:
            raise ValueError(f"Missing or duplicate kernel: {path}")
        peer, info = load(raw, names)
        info["registered"] = name in registered
        info["file"] = path.name
        info["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        shared = set(peer) & set(garnet)
        for label, ids in (("all", shared), ("without_garnet_alternatives", shared-alternative)):
            info[label] = dict(shared_passes=len(ids), adjusted=compare(garnet,peer,ids,"adjusted"),
                               raw=compare(garnet,peer,ids,"raw"))
        peers[name] = info
    local.update(alternative_passes=len(alternative), unflagged_passes=len(garnet)-len(alternative),
                 all=distribution(garnet, garnet),
                 without_garnet_alternatives=distribution(garnet, set(garnet)-alternative),
                 native_cases_sha256=hashlib.sha256((DOCS/"native-cases.json").read_bytes()).hexdigest(),
                 binary_sha256=summary["sha256"])
    return dict(upstream=summary["upstream"], garnet=local, peers=peers,
                method=[
                    "Exact current case ID and PASS for both kernels only. No probes, secret sets or ungraded builds.",
                    "Apply harness/site.py and harness/web/board.js to compute adjusted time. Use own_seconds when recorded, otherwise subtract measured startup or the minimum current non-missing time and clamp to zero. In paused result sets omit cases missing own_seconds from adjusted times.",
                    "Use harness/web/performance.js versus() geometric mean of peer divided by Garnet seconds with the coarser floor on both times in each pair. Above 1 means Garnet took less time. Unfloored values for sums and nearest-rank quantiles. For even samples the median is the lower middle value.",
                    "Raw includes runner startup. The second subgroup excludes only IDs in native-summary.json workarounds.",
                    "Different hardware, concurrent workloads, timing precision, runner implementations and output formats preclude a controlled speed ranking. Rows marked registered=false are archived files outside the official board."])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream", type=Path, default=ROOT.parent/"brep-bench")
    p.add_argument("--out", type=Path, default=DOCS/"bench-speed.json")
    args = p.parse_args()
    data = report(args.upstream)
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf8")
    print("kernel registered  adjusted-n ratio  raw-n ratio  adjusted-unflagged-n ratio")
    for name, info in data["peers"].items():
        print(name, info["registered"], end=" ")
        for row in (info["all"]["adjusted"], info["all"]["raw"],
                    info["without_garnet_alternatives"]["adjusted"]):
            print(row["n"], round(row.get("peer_over_garnet",0),4),end=" ")
        print()


if __name__ == "__main__":
    main()

