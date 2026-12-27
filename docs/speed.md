# Garnet timing and accuracy

On the same workstation, Garnet took about 39% of SpringRep’s time per case on a selected Springcraft workload. **The result is specific to these cases.** Garnet was slower on long and random Boolean chains. Independent measurements also exposed a volume discrepancy on these chains.

## Two local runs in opposite order

The same Springcraft 3.1.1 runner drove Garnet 0.2 and SpringRep 2.6.1 separately on a Ryzen 7 7800X3D under WSL2 with four workers. Both runs passed all 1,804 selected cases. The 1,752 shared timed cases exclude 47 required refusals and five allowed refusals by SpringRep. The table uses geometric mean milliseconds per case, with a 0.001 ms floor as in [Springcraft’s timing rules](https://github.com/springcraft-ai/brep-conformance/blob/main/doc/contract.md#time). It measures calls from the client. The B17 STEP round trip is timed separately. The test excludes display and UI latency.

| Shared cases | Count | Garnet first comparison | SpringRep first comparison | Garnet repeat | SpringRep repeat |
|---|---:|---:|---:|---:|---:|
| All timed | 1,752 | 1.83 | 4.77 | 1.84 | 4.70 |
| Booleans | 525 | 10.34 | 20.86 | 10.40 | 19.97 |
| Long chains | 20 | 326.89 | 146.47 | 320.02 | 151.00 |
| Random chains | 40 | 175.16 | 99.62 | 174.46 | 95.72 |
| G2 setback | 20 | 0.283 | 118.81 | 0.273 | 116.52 |
| Queries | 359 | 0.259 | 0.699 | 0.267 | 0.699 |
| Separate STEP round trips | 1,135 | 1.50 | 3.16 | 1.50 | 3.10 |

SpringRep ran first in the [first comparison](paired-speed.json). Garnet ran first in the [repeat](reverse-speed.json). Whole-run wall times were 16.77 and 16.73 seconds for Garnet and 34.39 and 33.63 seconds for SpringRep. These include additional work and concurrent cases. Garnet’s narrow G2 setback representation uses a symmetric implicit field for an equal-radius rectangular corner. The timed operation does not render a mesh or prove equivalent general-purpose modeling capability. See [G2 validation](verify-corner.json).

## Accuracy limits on Boolean chains

I rebuilt the first operand of each of the 60 chain cases from the original input tree in Open Cascade, validated the solid, and computed its volume by adaptive integration. [All 60 measurements](chain-compare.json) are included. SpringRep and Open Cascade agreed within 0.000007 mm³. Garnet differed from Open Cascade by more than 0.01 mm³ in 20 of 20 long chains and 16 of 40 random chains. The threshold is descriptive, independent of the suite's geometric tolerance.

| Input | Garnet mm³ | SpringRep mm³ | OCCT mm³ |
|---|---:|---:|---:|
| long-chains-4e8a34f95714003e | 7,836.360835 | 7,848.473415 | 7,848.473415 |
| random-chains-164b644cc93a1a1b | 0.685513 | 0.693330 | 0.693331 |

The largest relative difference was 1.13%. These examples demonstrate an error in the measured volume. They do not by themselves isolate a boundary error. The suite checks relationships between results and samples of the geometry. Those checks can pass despite errors in the [numerical integration](chain-integrals.md). Two costly operations stand out in the first 20 long-chain cases. Garnet spent a cumulative 2.38 s on intersections of transformed operands and 2.35 s on transformed distance queries. SpringRep spent 0.95 s and 0.76 s respectively. Prioritize volume accuracy and reuse of transformed computations.

## Full runs and public comparisons

The [main run](springcraft.json.gz) gave 2.21 ms and a [four-worker rerun](isolated95.json.gz) gave 2.57 ms over 4,955 strict timed passes each. Both reached 5,217 passing outcomes. Other jobs, including compilation, overlapped portions of these full runs. The [seven public Springcraft reports](spring-speed.json) came from a different machine. The [official leaderboard](https://springcraft-ai.github.io/brep-conformance/) excludes refusals and uses each kernel's own passing cases. It does not list Garnet.

For BRep Bench, the median across Garnet’s 688 graded cases was 9.83 ms including startup or 8.61 ms after subtracting measured startup. This includes export. The [pairwise report](bench-speed.json) applies the [board timing method](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/docs/board.md) to case IDs both kernels passed. The ratios are geometric means of peer time divided by Garnet time. Ratios above one favor Garnet. The comparison spans machines, timing methods and different case sets. No Parasolid measurement was available.

| Peer | Matched cases | Peer time / Garnet time |
|---|---:|---:|
| LeanCAD | 595 | 3.88 |
| CADRS | 556 | 0.214 |
| SolidCraft | 422 | 9.23 |
| GeomSolver | 352 | 6.35 |
| AnvilCAD | 236 | 0.787 |

Garnet recorded lower adjusted times on 12 of 14 registered comparisons. The count remained 12 after excluding the 285 alternate constructions on Garnet's side. The [benchmark definition](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/SPEC.md) reserves the marker for replacing an unavailable natural feature. Our annotations are conservative and self-declared. For example, 107 identify revolved sections that replace a more general operation. The marker does not affect the grade, and the count is not an inventory of missing features.

## Reproduction

Use [the pinned SpringRep adapter](https://github.com/springcraft-ai/brep-conformance-springrep/tree/85cb562bb85ca872ea63cfc8dfcd6ce261533275) built with `cargo build --release --locked`. Run the 3.1.1 suite with `--threads 4`, `--nist` pointing to the NIST directory, and this family selector.

```text
booleans/overlap/,booleans/sequences/long-chains,booleans/sequences/random-chains,fillets/g2-set-back-corner,fillets/g2-by-center-radius,fillets/g2-curving-most-at-the-middle,fillets/g2-equal-area,fillets/set-back-corner,constructions/extrude,constructions/sweep-along-lines-and-arcs,chamfers/loft-and-sweep-caps,queries/,modify/
```

Run the following from the Garnet folder. The paired raw reports are included. The independent check requires cadquery-ocp.

```sh
python3 tools/paired_speed.py docs/paired-garnet.json.gz docs/paired-springrep.json.gz
python3 tools/paired_speed.py docs/reverse-garnet.json.gz docs/reverse-springrep.json.gz
python3 tools/chain_compare.py docs/paired-garnet.json.gz docs/paired-springrep.json.gz
python3 tools/bench_speed.py --upstream /path/to/brep-bench
python3 tools/spring_speed.py docs/springcraft.json.gz --download
```

