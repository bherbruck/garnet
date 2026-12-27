# Garnet kernel results

[Search the public results](https://bherbruck.github.io/garnet/) · [BRep Bench draft #424](https://github.com/bmander/brep-bench/pull/424) · [Springcraft registry PR #248](https://github.com/springcraft-ai/brep-conformance/pull/248)

Garnet 0.3.0 at [4a28d52](https://github.com/bherbruck/garnet/tree/4a28d523ad9b32fcde9552d6af6f8e925ee1b776) produced the current BRep Bench, Springcraft, selected Springrep, predicate and G2 corner results. The two registry builds and local build produced the same executable. The [BRep Bench runner](https://github.com/bherbruck/brep-bench/tree/d25c3dd2dab977acd055f4475f90d3b2a5208bf6/kernels/garnet) and [Springcraft registry](https://github.com/bherbruck/brep-conformance/blob/bd938a67a691fa6be0fa526832f9d107db97f024/kernels.json) pin that revision. Supporting 0.2 studies, including timed comparisons, STEP reader coverage, replay and companion results, retain their earlier measurements with normalized Garnet labels.

[Local history browser](http://127.0.0.1:8743/bench) · [Open the Springcraft report](springcraft.html) · [Run native commands](native-session.md)

[Graded and ungraded cases](coverage-gaps.md) · [Editable feature histories](feature-history.md)

[Open the local 3D gallery](http://127.0.0.1:8743/gallery) · [Modeling and exchange limits](operation-limits.md)

[Timing comparisons and Boolean chain discrepancies](speed.md)

[Current finite proofs](proofs.md) · [CADEvolve and Zero-To-CAD](dataset-checks.md)

## What passed

The native executable passed **688 of 688 settled BRep Bench models**, with 17 of the 17 unsettled constructions built. The latter have no upstream reference measurements. The two Springcraft runs each passed every case, including expected refusals.

The [clause audit](check-counts.json) records 85,488 successful release checks, no failed checks and 52 checks that did not run. The optional query path could not perform 32 Q11 and 20 Q13 blend checks. No previously passing case lost a successful clause count or an accuracy tier.

The Linux executable was assessed locally in WSL. Public tests only. The upstream submissions are pending independent review.

| Suite | Pass | Other outcomes |
|---|---:|---|
| [BRep Bench](native-bench.md), 705 named cases | 688 | 0 refused, 17 ungraded, 0 locked |
| [BRep Bench extra probes](native-cases.json), 587 inputs | 587 | 0 refused |
| [Springcraft B-rep conformance 3.1.1](springcraft.html), 5,217 cases | 5,217 | 4,955 at 10⁻⁷, 249 required refusals, 13 allowed refusals |
| [Springcraft development snapshot](springcraft-development.html), 5,281 cases | 5,281 | 5,019 at 10⁻⁷, 249 required refusals, 13 allowed refusals |
| [Selected Springrep assertions](spring-checks.json) | 27 / 27 | Partial port of 14 Rust test functions |
| [Staged geometric predicates](predbench.md) | 4,000 / 4,000 | 1,010,712 additional stress comparisons passed |

The development snapshot overlaps the release. Do not add their counts. BRep Bench has 688 settled and 17 unsettled cases. The native runner used the harness's public parameters and grading with [285 flagged workarounds](native-summary.json). A workaround can use an equivalent direct construction, such as turning a known section to make a round. A successful recipe cannot establish general support for the requested feature. See [the raw BRep Bench file](native-cases.json).

The separate [Open Cascade companion](companion-bench.md) passed 546 of 688 settled cases using upstream Open Cascade recipes, Garnet validation and STEP handling. It also returned 26 wrong answers across all 705 slots. Its passes are excluded from the native column. Neither path has established parity with Parasolid.

## Springcraft breakdown

The [published suite](https://github.com/springcraft-ai/brep-conformance/tree/a3d86dc4fd5d0bc3cbc825b92bcbac8c15006269) ran 401 distinct test paths across 445 generator families with seed 1, including the 33 NIST inputs. Of the 5,217 passes, 4,955 reached the 10⁻⁷ mm tier. The suite required rejection in 249 passes and allowed it at a limit in 13. Unsupported and refused cases remain in the denominator. Neither suite reported a wrong result, crash or timeout. The unrun blend checks are listed separately above.

| Area | Cases | Pass | Unsupported | Refused |
|---|---:|---:|---:|---:|
| Booleans | 1,494 | 1,494 | 0 | 0 |
| Constructions | 589 | 589 | 0 | 0 |
| Fillets | 1,348 | 1,348 | 0 | 0 |
| Chamfers | 420 | 420 | 0 | 0 |
| Modify | 772 | 772 | 0 | 0 |
| Queries | 359 | 359 | 0 | 0 |
| STEP | 179 | 179 | 0 | 0 |
| Parts | 56 | 56 | 0 | 0 |

An independent replay rebuilt **4,809 histories** containing 47,105 modeling operations. See [the replay guide](feature-history.md), [feature catalog](histories.jsonl.gz) and [replay report](histories.json).

The [case comparison](regression.json) checks for missing identities, lost baseline passes, wrong results and accuracy changes against the original 1,253 Springcraft passes and 206 BRep Bench cases plus 237 probes. Coverage remains incomplete for interacting blends, freeform sweeps, arbitrary sequences and complex trims. A score at a tolerance tier applies only to the checks that ran.

The [reader audit](readbench.md) is a separate assessment. It covers 4,532 distinct STEP files, with 4,503 topology reports and 220 geometry transfers via the orthogonal reader. That subset cannot stand in for the 179 dedicated exchange cases. The [partial Springrep port](../tools/spring_checks.py) replays measurement and validity assertions against Blood. It does not execute Springrep's Rust suite against Garnet. Naming, meshing and face-count assertions from that suite remain outside this port.

## Independent checks on visible geometry

The [pipe cross audit](verify-pipe.json) tests both open passages and samples the wall against the finite-cylinder construction. The [G2 setback audit](verify-corner.json) tests the corner separately from the conformance harness. See the [convexity argument](g2-convexity.md) and [limitations](operation-limits.md). The [gallery manifest](gallery-sources.json) records the hash of each source model after STL packing.

## Regression checks

[Case comparisons](upgrade.json) cover earlier releases and recent engineering builds. No baseline pass was lost and no previous 10⁻⁷ mm pass slipped to a lower tier. All [192 tests in the earlier Blood regression run](regression.json) and [64 ordered profile pairs](matrix.md) passed. The [512 seeded invocations](checks/seeded-latest.csv) reproduced the [earlier plans and meshes](checks/seeded.csv) byte for byte. [36 section comparisons](sections-check.json) agreed to within 9 × 10⁻¹⁵ mm². The Open Cascade companion independently validated [74 STEP exports](feature-step-audit.json) and [13 contour re-extrusions](recheck-pluck.json). No companion passes contribute to the native score.

The new binary also replayed [all 4,809 programs from the previous catalog](previous-replays.json) without changing those inputs. The [comparison](history-comparison.json) tracks new programs and changes in the upstream operation traces. Each replay checks intermediate solids and reads their area and volume. The [rounded S](feature-history.md#rounded-s) adds an independent calculation of the rim fillet on three parameter sets. A [tumbling cube readback](native-sweeps.md#tumbling-cube-readback) revealed a reader discrepancy of about 2.4 parts per million despite passing the benchmark.

An independent [chain volume comparison](chain-compare.json) found discrepancies over 0.01 mm³ for 36 of 60 input solids. The default session passed [60 of 60 long and random Boolean chains](boolean-replay.json). The replay catalog reconstructed 60 of them from 2,604 native operations. See [chain integration](chain-integrals.md), [NIST constructions](nist-constructions.md), [machining](machining.md), [sweep construction](native-sweeps.md) and [path sweeps](path-sweeps.md) for numerical limits. Some STEP assemblies require a reader that evaluates Boolean operations. Some blends currently support only measurements and classification.

## Reproduce the measurements

Use a fresh checkout of the upstream project and Rust 1.99.0 on Linux. Run the commands from Garnet. The suite and adapter use a text pipe, with no geometry library linked into the adapter. The application under test supplies the geometry. The [session guide](native-session.md) describes the supported domains.

```sh
git clone https://github.com/springcraft-ai/brep-conformance ../conformance
git -C ../conformance checkout a3d86dc4fd5d0bc3cbc825b92bcbac8c15006269
(cd ../conformance && cargo build --release --locked -p brep-conformance)
python3 ../conformance/nist/fetch.py
../conformance/target/release/brep-conformance --adapter "./bin/garnet-linux-x86_64 --conformance" --nist ../conformance/nist --threads 5 --out results.json --html results.html
python3 -B tools/spring_checks.py --out spring.json
python3 -B tools/conformance_sections.py ./bin/garnet-linux-x86_64
```

Use [de0905e](https://github.com/springcraft-ai/brep-conformance/tree/de0905e7dd0e8b45256702013d571794457d4fcd) to reproduce the development run. Both report the same release number internally. The raw reports [release](springcraft.json.gz) and [development](springcraft-development.json.gz) retain per-case outcomes. The upstream HTML reports and case browser work offline. To regenerate the browser from the supplied grades run `python3 -B tools/scoreboard.py`.

[BRep Bench license](BRep-Bench-MIT.txt) · [B-rep conformance license](BRep-Conformance-MIT.txt) · [Springrep license](Springrep-MIT.txt) · [Springrep test source](https://github.com/springcraft-ai/springrep/blob/b0c767c5e85cfd3091510fb0f6a57a26e2c81c8a/tests/booleans.rs)

