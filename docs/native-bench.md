# Running Garnet on brep-bench

This is a local assessment against [brep-bench at b4b2c7d](https://github.com/bmander/brep-bench/tree/b4b2c7ddeac51a93896a29ec6d9980aa25549e94). The runner and all solid construction and export code are written in Blood. Python stages the upstream harness, which grades the files with its own readers and Rust mass measurer. The runner takes the case identifier and public or probe inputs from the harness. No expected measures or previous scores are inputs to the solids. Benchy uses a [reference survey](boat-survey.md) of measured supports and oriented curves.

## Local run

Blood 0.0.24 native build, Linux under WSL. The harness ran all 705 named cases. Unsettled constructions without reference measurements remain ungraded. The tumbling Benchy case requires the Benchy integration model. The companion metrics and preview triangulation do not contribute to these grades.

| Result | Public cases | Additional public probes |
| --- | ---: | ---: |
| Pass | 688 | 587 |
| Refused | 0 | 0 |
| Built, no grade | 17 | 0 |
| Wrong or crashed | 0 | 0 |
| Locked | 0 | 0 |

The 688 passes include 603 advanced STEP models, 81 faceted STEP models and 4 closed STL models. The source flags 285 passing recipes as alternative constructions. Parameter probes are scored separately.

The [summary](native-summary.json) identifies the combined executable by SHA-256 and lists every workaround. [Raw grades](native-cases.json) include probe inputs, STEP properties and refusal reasons. [Browse the results](scoreboard.html) to compare the two backends. The harness can reuse measurements for identical STEP output. These runs were concurrent with other work, so their timings should not be used to rank kernel speed.

[All ungraded cases](coverage-gaps.md) are tracked separately. The settled score was 688 of 688.

## Reproduce

Use Linux or WSL with Git, Python 3.11+, Cargo with Rust 2024 edition support, and the Blood 0.0.24 SDK. From the Garnet source directory, choose a fresh output directory on a Linux filesystem that allows running programs.

```sh
git clone https://github.com/bmander/brep-bench.git ../brep-bench
git -C ../brep-bench checkout b4b2c7ddeac51a93896a29ec6d9980aa25549e94
blood build garnet.main -o /tmp/garnet-bench
python3 tools/bench.py ../brep-bench --binary /tmp/garnet-bench --out /tmp/garnet-run
```

The wrapper copies the upstream cases and harness verbatim into the new directory and registers Garnet there. Check `summary.json` for the binary hash, case IDs by outcome, public probe totals and cases using workarounds. The upstream file `results/garnet.json` gives the detailed measurements, probe results, errors and refusals. No private random seed was used for this assessment. Keep public cases and their supplementary probes separate when comparing results.

To inspect a single artifact, provide both output paths. A successful STEP export creates only the STEP file. Use fresh paths to avoid accidentally inspecting an older model.

```sh
/tmp/garnet-bench --bench boolean/pin-fin-heat-sink /tmp/fins.stl /tmp/fins.step
/tmp/garnet-bench --bench primitives/extruded-l-aslant /tmp/l.stl /tmp/l.step
/tmp/garnet-bench --bench primitives/torus /tmp/ring.stl /tmp/ring.step
```

## Construction paths

* `bench_orthogonal.blood` builds integer micrometre CSG programs, including the crossed bank of cuts in the pin-fin heat sink. A completely enclosed cavity needs multiple shells, so `shell/box-hollowed` supplies the harness with an oriented STL and independent native mass properties.
* `bench_placed.blood` uses floating-point placements, compatible box Booleans and orthogonal sketches with holes. This handles the sub-micrometre and oblique extrusion examples. The planar exporters use STEP FACETED_BREP, with each planar polygon on its own supporting plane.
* `bench_hull.blood` constructs convex support polygons for up to 64 input points. The hull rejects inconsistent edge incidences or Euler counts. It treats distances within 10⁻¹¹ of its working span as unresolved. A linear sweep of a convex polytope is the convex hull of both endpoint copies. Half-space clips and equal-distance chamfers rebuild the hull from the surviving vertices and edge intersections.
* `plate.blood` and `plate_cases.blood` validate disjoint bores and slots in a through-cut stock. The 10,000-hole case passed with a 10,006-face solid. Upright rounds include full side consumption. The equal-radius cylinder intersection uses four analytic half-ellipses at arbitrary crossing angles, with separate trims for a union.
* `revolution*.blood` constructs axial profiles and writes analytic surfaces. A turned section can give the requested geometry for some rounds, offsets and Boolean cases without exercising a general feature implementation. The wrapper collects source annotations into `kernels/garnet/workarounds.toml`. This also flags shells made by subtraction, selected drafts from support planes and the two-section polygonal loft made by convex hull.

* Direct edits operate on a picked face or a set of neighboring supports, retrim the surviving lines and arcs and reconstruct the solid. The drilled plate writer supports tilted cylindrical holes with elliptical openings. Circular arrangements can produce disconnected material islands.
* The loft and sweep writers use rational control nets. Curved rails and screw envelopes may use high-degree polynomial approximations. The tabulated mass and area checks do not certify the maximum surface error.

## Interpretation

This single executable groups recipes by construction method. It reports unimplemented cases as explicit refusals. The passing static Benchy unlocked its ungraded sweep. Its local timing includes process startup. The runner uses no warm-start protocol. This is an engineering measurement, from a local run, without independent grading by the maintainers. A passing construction establishes only the measured checks for that particular case. In particular, workarounds do not establish general filleting, shelling or arbitrary curved Boolean capability.

