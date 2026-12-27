# Garnet companion on brep-bench

This run measures the **Python and Open CASCADE companion**. The [upstream OCCT recipes](https://github.com/bmander/brep-bench/tree/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/kernels/occt) construct the shapes. Garnet contributes solid validation, STEP writing and a readback check. The recipes bypass Garnet's Blood modeler and feature history. These results give no native Blood score or comparison with Parasolid.

## Public results

[The case report](companion-bench.json) includes each case and public probe, its upstream grade and reason, the STEP verdict and the reported measures. The `measured` field follows the harness, which defaults to `exact` when no measurements are available. Check the outcome and presence of volume and area before using it. All counts use [specification 1.23](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/SPEC.md). The harness used the public inputs only.

The companion passed **546 of 688 settled cases (79.4%)**. Among those passes, **531** came from the independent reader measuring an exported STEP B-rep. The remaining 15 used fallback measurements. Garnet declined to publish STEP for 11 of those passes and the independent tool could not measure 4 other files.

| Input | Total | Pass | Built | Wrong | Refused | Crashed | Timeout | Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All public cases | 705 | 546 | 1 | 26 | 106 | 8 | 1 | 17 |
| Settled cases | 688 | 546 | 0 | 26 | 91 | 8 | 1 | 16 |
| Unsettled cases | 17 | 0 | 1 | 0 | 15 | 0 | 0 | 1 |
| Additional probes | 587 | 475 | 0 | 24 | 86 | 1 | 1 | 0 |

Settled and unsettled rows partition the public cases. A `built` result has no settled reference and earns no pass. The 587 probes vary parameters in 33 case families. 15 families passed their public case and every probe. Of the 475 probe passes, 474 used an independently measured STEP B-rep.

The harness found 16 cases without an OCCT recipe and locked `swept/tumbling-benchy` because `integration/benchy` failed its reference check. The public timeout was `scale/plate-drilled-with-ten-thousand-holes`. The probe timeout occurred during fallback meshing at the lower pitch boundary of `sweep/pipe-along-a-helix`.

Of the 106 public refusals, 82 originate in upstream recipes and 24 in Garnet's solid checks. Across all public cases the STEP writer declined 11 exports. These export refusals are tracked separately because a fallback can still receive a grade.

### Three reproducible failures

* `offset/elliptic-cylinder-shrunk-past-its-curvature` fails BRepCheck. Garnet refuses the shape before writing any file.
* `geometry/lemon` passes by fallback. The area changes from 76.53638 to 745.24903 on OCCT STEP readback, so Garnet withholds the STEP file. Counting this as a successful STEP round trip would hide a failure.
* `fillet/tee-of-two-cylinders` passes Garnet's readback check. The independent Rust reader measures 4786.212261 in volume, outside the case tolerance against [the reference of 4786.206212](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/cases/fillet/tee-of-two-cylinders.md). A stable round trip can preserve a wrong answer.

Isolated reruns reproduced all three failure modes.

## What the harness checks

1. The [adapter](../tools/companion_bench.py) loads the original OCCT implementation by case ID. The harness supplies parameters through `BREP_BENCH_PARAMS`. Only the harness reads reference answers for grading.
2. [Garnet's companion](../tools/brep.py) requires one solid with no extra faces, a successful BRepCheck and finite positive area and volume. A failed check returns a refusal.
3. Garnet writes a manifold solid B-rep to a temporary STEP file. It reads it back through OCCT, repeats validation and compares both measures with the original, using relative tolerance `1e-6` and absolute tolerance `1e-7`. Only a successful readback publishes the file.
4. The [published harness](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/harness/run.py) inspects STEP structure and independently measures the file using its Rust tool. If Garnet declines to publish STEP, the adapter reports the error, OCCT measures and an STL. When the Rust tool cannot evaluate a file, the harness can request those measures and triangles in a separate run. The STEP verdict describes the file's structure. A passing measurement alone cannot establish topology or geometric equivalence.

## Reproduce

Use a fresh checkout on Linux or WSL with Python 3.12, Git and Rust with Cargo. Run from the Garnet root. Installation copies the upstream recipes, helpers and workaround annotations inside the checkout, adds the two Garnet scripts and registers the runner in `kernels.json`.

```sh
garnet="$PWD"
git clone https://github.com/bmander/brep-bench.git bench-occt
cd bench-occt
git checkout b4b2c7ddeac51a93896a29ec6d9980aa25549e94
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install cadquery-ocp-novtk==8.0.1.2.0
python3 "$garnet/tools/companion_bench.py" --install .
unset BREP_BENCH_SEED
python3 harness/run.py --kernel garnet-occt --timeout 120 --jobs 2
```

This produces `results/garnet-occt.json` in the checkout. The recorded run used eight concurrent, disjoint `--plan` runs in separate clean trees with the same options. Each report row records its plan number. The gated challenge shared a plan with its prerequisite. Overlapping processes make timings unsuitable for comparison, so the report omits them. The per-file mass timeout was the upstream default of 30 seconds. This run used OCP 8.0.1.2 on Linux. The separate Windows export examples use a different OCP build.

Check a fresh run's grade distribution from the checkout root.

```sh
python3 - <<'PY'
from collections import Counter
import json
from pathlib import Path

cases = json.loads(Path("results/garnet-occt.json").read_text())["cases"]
probes = [p for r in cases for p in r.get("probes", [])]
for name, rows in [("cases", cases), ("probes", probes)]:
    print(name, len(rows), Counter(r["outcome"] for r in rows))
    print("passing measurements", Counter(r["measured"] for r in rows if r["outcome"] == "pass"))
PY
```
