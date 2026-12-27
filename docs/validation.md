# Validation record

The release build uses Blood 0.0.24 and Clang 18.1.3 under Ubuntu WSL2 on x86-64. The 19 Blood checks passed both on the Windows VM and in the Linux native release. Blood check and lint were clean. Linux executable SHA-256 is `445a85f78ac630c2d97611ebfa2ee41c02f608e757d158e2667b08cb7b6d6c73`.

## CADFS STEP survey

The sample is **every complete STEP member in the first 4 MiB** of the pinned [CADFS archive](https://huggingface.co/datasets/VladPyatov/CADFS/tree/dd76a9b891a6921815fd13c0452afb2d61e5f833/cadfs/dataset) by Pyatov et al., CC BY 4.0. [Full attribution and selected reference measurements](cadfs.md) accompany the [per-file results](survey.csv). The ten selected examples are included in the 246. Archive order can cluster related parts. These rates apply to this sample only.

| Stage | Passed | What passed |
|---|---:|---|
| Advanced topology inspection | 240 / 246 | Supported solid roots, referenced shells, closed loops, paired edge uses, connected vertex fans |
| Solid reconstruction | 12 / 246 | Orthogonal geometry with supported units, bounds and resolution |
| Open Cascade validation after export | 12 / 12 reconstructed | Valid input and output, matching surface area and volume, no remaining solid in either directional difference |

No observed crashes or timeouts. Open Cascade 8.0.1.1 used its own tolerances for Boolean differences. Its agreement is empirical evidence. It cannot establish exact geometric identity, preservation of face names or translator conformance.

| First reported reason for unsuccessful transfer | Files |
|---|---:|
| Coordinate farther than 0.0001 µm from grid | 106 |
| Single-shell transfer requirement | 45 |
| Cylinder, cone or circle | 48 |
| Coordinate outside ±500 mm | 20 |
| More than one length unit | 5 |
| Direction outside Cartesian axes | 4 |
| Unsupported loop record | 4 |
| No supported solid root | 2 |

A single part may need several new capabilities. In particular, removing the grid limit would not automatically recover the 106 parts. Check the original alongside the output when classifying failures.

For a downstream edit, Garnet cut a 12 × 12 mm opening through the 6.35 mm plate in CADFS 00569562. The predicted removal was 914.4 mm³. Open Cascade read the exported result as one valid solid with 294052.752 mm³ and 98726.28 mm². The original bracket example also passed independent checks at 74752 mm³ and 24224 mm². Applying the same punch to the bracket produced 73600 mm³ and 24320 mm².

## Feature histories

A **separate** first 4 MiB from the full-precision CADFS FeatureScript archive contained 2567 complete histories. The static scanner counts programs containing a recognized call once per call name. It found 2421 extrusions (94.3%), 1531 circles (59.6%), 796 arcs (31.0%), 635 fillets (24.7%), 308 chamfers (12.0%) and 284 revolves (11.1%). The circle and arc counts describe sketches. Exactly 1288 programs had only newSketch and extrude among the scanner's context calls. These are lexical counts. The scanner never executes FeatureScript, solves constraints or proves that a particular history can regenerate.

## NIST

All three [NIST](https://www.nist.gov/el/systems-integration-division-73400/mbe-pmi-validation-and-conformance-testing/download-free-cad) inputs passed topology inspection. Full transfer rejected all three at conversion-unit records. Garnet does not claim support for PMI, GD&T, inch conversion or general tolerance interpretation. See the [OCP tolerance and validation measurements](../tools/nist.md).

| File | V | E | Faces in shell | Loops | Euler |
|---|---:|---:|---:|---:|---:|
| FTC-07 AP203 | 362 | 583 | 269 | 345 | −28 |
| FTC-07 AP242 e2 | 582 | 865 | 304 | 353 | −28 |
| STC-07 AP242 e3 | 582 | 865 | 304 | 353 | −28 |

## Reproduction

Run from the project root on Linux or WSL with Python 3.10+ and curl. Use a fresh directory for survey and replay outputs. These scripts request bounded ranges, validate hashes and never evaluate downloaded programs. Generated files stay in the selected cache directories.

```sh
python3 tools/cadfs.py .blood/cadfs
python3 tools/nist.py .blood/nist --fetch-only
python3 tools/replay.py .blood/cadfs .blood/nist .blood/roundtrip
python3 tools/stress.py .blood/survey
python3 tools/histories.py
bin/garnet-linux-x86_64 --cut .blood/cadfs/00569562.step examples/punch.csg .blood/plate.step
```

For independent verification use the same directories with Python and `cadquery-ocp==8.0.1.1.0`. On this machine the Windows Python environment already supplies it. The verification phase works from PowerShell.

```powershell
python tools/verify_step.py
python tools/replay.py .blood/cadfs .blood/nist .blood/roundtrip --verify-only
python tools/stress.py .blood/survey --verify
python tools/nist.py .blood/nist --report .blood/nist-report.md
```
