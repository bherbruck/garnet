"""Compare existing Springcraft 3.1.1 JSON reports without running any kernel.

Usage: python tools/spring_speed.py /path/to/v94.json --reports /path/to/r02
The reports directory should contain the seven pinned JSON files below.
Use --download to read missing public reports from Springcraft in memory.
For a new local run, provide the new report and use --out to preserve this study.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
VERSION = "3.1.1"
RUN = "51198782783-1"
COMMIT = "a3d86dc4fd5d0bc3cbc825b92bcbac8c15006269"
SITE_COMMIT = "de0905e7dd0e8b45256702013d571794457d4fcd"
BASE = "https://cdn.springcraft.ai/brep-conformance/reports/" + RUN + "/"
PINS = {
    "anvil-brep": "5b992705cdad4118",
    "arris": "3eef02b9629cd183",
    "cad-kernel": "2fe07d259dafa69e",
    "next.BREP": "8178f79b8aadf66e",
    "opencascade": "9b1af7bec55b0f7e",
    "solidcraft": "c527ee7eb35ed220",
    "springrep": "93dabe8f1e7a779d",
}
PASSES = ("1e-7", "refused-as-required", "refused-as-allowed")
CASE, STEP = "time_ms", "step_ms"


def read_report(path, url=None):
    if path.is_file():
        raw = path.read_bytes()
    elif url:
        with urllib.request.urlopen(url, timeout=90) as stream:
            raw = stream.read()
    else:
        raise FileNotFoundError(f"{path} is missing. Supply the report or use --download for public files")
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.decompress(raw)
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def quantile(ordered, q):
    i = (len(ordered) - 1) * q
    lo = math.floor(i)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (i - lo)


def geomean(ordered):
    total = 0.0
    for value in ordered:
        total += math.log(max(value, 0.001))
    return math.exp(total / len(ordered))


def stats(values):
    v = sorted(values)
    if not v:
        return None
    if any(t < 0 or not math.isfinite(t) for t in v):
        raise ValueError("invalid elapsed time")
    return dict(count=len(v), geomean_ms=geomean(v), q1_ms=quantile(v, .25),
                median_ms=quantile(v, .5), q3_ms=quantile(v, .75),
                p95_ms=quantile(v, .95), worst_ms=v[-1], sum_ms=math.fsum(v))


def profile(rows):
    return dict(case=stats(c[CASE] for c in rows),
                step=stats(c[STEP] for c in rows if c.get(STEP) is not None))


def strict(report):
    return {c["id"]: c for c in report["cases"]
            if c["result"] == "1e-7" and c.get(CASE) is not None}


def by_key(rows):
    index = {c["id"]: c for c in rows}
    if len(index) != len(rows):
        raise ValueError("duplicate case identifiers")
    return index


def overview(name, report, sha, url=None):
    rows = strict(report)
    counts = Counter(c["result"] for c in report["cases"])
    full = profile(list(rows.values()))
    run = report.get("run", report)
    env = report["environment"]
    machine = env.get("machine") or {}
    if url:
        published = report["summary"]
        for stat in ("geomean", "median"):
            k = stat + "_ms"
            if not math.isclose(full["case"][k], published["time_" + k], rel_tol=1e-11):
                raise ValueError(f"published {stat} mismatch for {name}")
    metadata = dict(kernel=name, version=report["kernel"]["version"], sha256=sha,
                    environment={k: env.get(k) for k in ("os", "arch", "cores", "threads")},
                    verified_by_springcraft=bool(run.get("verified", False)),
                    wall_ms=run.get("wall_ms"), cases=len(report["cases"]),
                    headline_passes=sum(counts[k] for k in PASSES),
                    grades=dict(sorted(counts.items())), **full)
    if url:
        metadata.update(url=url, adapter=report.get("adapter"))
        metadata["environment"].update({k: machine.get(k) for k in (
            "instance_type", "cpu_model", "ami_id", "kernel")})
    return metadata


def paired(garnet, other, ids, field, detailed=False):
    keys = [i for i in ids if garnet[i].get(field) is not None and other[i].get(field) is not None]
    if not keys:
        return None
    left = stats(garnet[i][field] for i in keys)
    right = stats(other[i][field] for i in keys)
    lower = sum(garnet[i][field] < other[i][field] for i in keys)
    higher = sum(garnet[i][field] > other[i][field] for i in keys)
    comparison = dict(count=len(keys),
                      garnet_geomean_ms=left["geomean_ms"], public_geomean_ms=right["geomean_ms"],
                      public_over_garnet=right["geomean_ms"] / left["geomean_ms"],
                      garnet_median_ms=left["median_ms"], public_median_ms=right["median_ms"],
                      garnet_p95_ms=left["p95_ms"], public_p95_ms=right["p95_ms"],
                      garnet_lower=lower, garnet_higher=higher, ties=len(keys) - lower - higher)
    if detailed:
        comparison.update(garnet_sum_ms=left["sum_ms"], public_sum_ms=right["sum_ms"],
                          garnet_minus_public_sum_ms=left["sum_ms"] - right["sum_ms"])
    return comparison


def comparison(garnet, other, ids):
    return dict(case=paired(garnet, other, ids, CASE, True),
                step=paired(garnet, other, ids, STEP, True))


def groups(rows, key):
    out = defaultdict(list)
    for row in rows:
        out[row[key]].append(row)
    return sorted(out.items())


def top_cases(rows, spring, field, order, limit=15):
    cases = []
    for c in rows:
        t = c.get(field)
        if t is None:
            continue
        u = spring.get(c["id"], {}).get(field)
        if order != "garnet_ms" and (u is None or u >= t):
            continue
        cases.append(dict(id=c["id"], test=c["test"], garnet_ms=t, springrep_ms=u,
                          delta_ms=t-u if u is not None else None,
                          garnet_over_springrep=t/u if u else None))
    return sorted((x for x in cases if x[order] is not None),
                  key=lambda x:(-x[order], x["id"]))[:limit]


def slow_tests(garnet, spring, ids, field):
    rows = []
    for test, members in groups([garnet[i] for i in ids], "test"):
        sel = [c["id"] for c in members]
        pair = paired(garnet, spring, sel, field, True)
        if pair and pair["garnet_minus_public_sum_ms"] > 0:
            rows.append(dict(test=test, **pair))
    return sorted(rows, key=lambda x: -x["garnet_minus_public_sum_ms"])[:15]


def evaluate(local_path, folder, download):
    raw, sha = read_report(local_path)
    if raw["suite"] != VERSION or raw["contract"] != VERSION or raw["kernel"]["name"] != "Garnet":
        raise ValueError("expected a raw Garnet 3.1.1 results file")
    all_local = by_key(raw["cases"])
    garnet = strict(raw)
    summaries = [overview("Garnet", raw, sha)]
    pairs = {}
    times = {"Garnet": garnet}
    common = set(garnet)
    spring = None
    for name, pin in PINS.items():
        filename = f"{name}-{pin}.json"
        url = BASE + filename
        report, digest = read_report(folder / filename, url if download else None)
        if not digest.startswith(pin) or report["run"]["id"] != RUN or not report["run"]["complete"]:
            raise ValueError(f"public report does not match pinned complete run for {name}")
        if report["suite"]["version"] != VERSION or report["suite"]["commit"] != COMMIT:
            raise ValueError(f"wrong suite for {name}")
        public = by_key(report["cases"])
        if public.keys() != all_local.keys():
            raise ValueError(f"case set differs for {name}")
        for ident, c in public.items():
            local = all_local[ident]
            if local["test"] != c["test"] or local.setdefault("operation", c["operation"]) != c["operation"]:
                raise ValueError(f"case definition differs for {ident}")
        summaries.append(overview(name, report, digest, url))
        other = strict(report)
        ids = sorted(garnet.keys() & other.keys())
        pairs[name] = comparison(garnet, other, ids)
        common.intersection_update(other)
        times[name] = {i: {CASE: other[i][CASE], STEP: other[i].get(STEP)} for i in common}
        if name == "springrep":
            spring = other
    ids = sorted(garnet.keys() & spring.keys())
    local_rows = list(garnet.values())
    operation = {}
    for op, rows in groups(local_rows, "operation"):
        shared_ids = [r["id"] for r in rows if r["id"] in spring]
        operation[op] = dict(garnet=profile(rows), shared_springrep=comparison(garnet, spring, shared_ids))
    slow = {}
    for field, label in ((CASE, "case"), (STEP, "step")):
        slow[label] = dict(longest_garnet=top_cases(local_rows, spring, field, "garnet_ms"),
                           largest_absolute_gap=top_cases(local_rows, spring, field, "delta_ms"),
                           largest_ratio=top_cases(local_rows, spring, field, "garnet_over_springrep"),
                           largest_total_gap_by_test=slow_tests(garnet, spring, ids, field))
    step_common = sorted(i for i in common if all(v[i].get(STEP) is not None for v in times.values()))
    shared = {name: dict(case=stats(rows[i][CASE] for i in sorted(common)),
                         step=stats(rows[i][STEP] for i in step_common))
              for name, rows in times.items()}
    return dict(
        scope="Garnet local results alongside Springcraft public reports from a different machine. "
              "The timing ratios describe recorded observations only. They cannot establish a "
              "same-machine speedup, an official leaderboard rank or a comparison with Parasolid.",
        suite=VERSION, pinned_public_run=RUN, public_suite_commit=COMMIT, local_report=local_path.name,
        method=dict(
            site_source=f"https://github.com/springcraft-ai/brep-conformance/blob/{SITE_COMMIT}/site/src/data/results.ts",
            headline="1e-7 plus refusals required or allowed. Refusals are excluded from all timing tables.",
            case="Site caseTime on result 1e-7 with time_ms present. Cases exclude B17 STEP time.",
            step="B17 round trips among those eligible timed cases with step_ms present. "
                 "The operation named step is a distinct group of test cases.",
            summary="Geometric mean with 0.001 ms floor per timing. Quantiles linearly interpolate "
                    "sorted, unfloored times at (count - 1) times q. P95 and worst supplement site statistics.",
            pairs="Each pair uses only timed 1e-7 case IDs common to both. STEP pairs require "
                  "step_ms in both. The public_over_garnet ratio divides the two geometric means.",
            slow="Positive gaps are larger recorded Garnet times. Single-case ratios use raw positive "
                 "denominators. Total gaps by test sum signed paired differences and reflect case count.",
            sums="Summed case timings overlap under concurrency and are distinct from wall-clock runtime.",
            all_eight="Each row uses the identical intersection of timed passes across all eight kernels. "
                      "STEP additionally requires that all eight recorded a STEP time.",
            operation="Official flat-report operation labels joined to local case IDs and checked across all reports."),
        own_passed=summaries, shared_with_garnet=pairs, all_eight_shared_case_count=len(common),
        all_eight_shared_step_count=len(step_common), all_eight_shared=shared,
        by_operation=operation, springrep_slow_cases=slow)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path)
    parser.add_argument("--reports", type=Path, help="Directory of public flat reports, default next to local")
    parser.add_argument("--download", action="store_true", help="Read missing public reports from the pinned CDN URLs")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "spring-speed.json")
    args = parser.parse_args()
    result = evaluate(args.local, args.reports or args.local.parent, args.download)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf8")
    for row in result["own_passed"]:
        print(row["kernel"], row["headline_passes"], row["case"]["count"], row["case"]["geomean_ms"])
    print("Shared with springrep", result["shared_with_garnet"]["springrep"])


if __name__ == "__main__":
    main()
