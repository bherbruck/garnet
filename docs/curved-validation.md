# Garnet 0.2 validation

This page documents the earlier curved geometry study. See [current results](benchmarks.md) for the new binary and repeated profile, mesh and STEP checks.

## What ran

Blood 0.0.24, Clang 18.1.3, Ubuntu WSL2 x86-64, Windows Python 3.14.2, cadquery-ocp 8.0.1.1.0, NumPy 2.4.1, VTK 9.6.2 and SciPy 1.18.1. Both the Windows Blood VM and the WSL native release passed 49 checks. Blood check and lint were clean. The original curved study used SHA-256 `e63a01f45682ad139d01ab3e09bfa1f01e502471d42522a381d40197e541e730`. The original orthogonal suite and [bounded proofs](correctness.md) remain in the package.

Blood evaluates profiles and their frames, implicit cuts, unions, blends, contacts and indexed triangulation. The external B-rep implementation is [brep.py](../tools/brep.py), which uses Open Cascade for curves, extrusions, Booleans, chamfers, fillets and curved STEP exchange. Its STEP writer and reader use the same engine. [check.py](../tools/check.py) separately reopens and measures the solids, checks outward orientation and samples distances to native Blood triangles when requested. Neither this check nor the export itself is an independent second B-rep kernel.

## Release results

The distribution includes 25 STEP solids. The [duct study](meshing.md) compares three mesh paths. The [matrix](matrix.md) tests all ordered pairs of eight representative profiles. The analytical [continuity argument](transitions.md) covers the axial joins and a regular subset of organic profiles. The [moving-chord audit](sweep.md) complements it with full-height contact checks. [All 12 tested nets](checks/continuous.json) passed at 128 chords per span. A pass covers the sampled polygon. Some other models passed a coarser check and failed a denser one.

The [CADFS exercise](cadfs-profiles.md) distinguishes direct builds from alternative shape proposals. The [rematching](rematch.md) and [angular](angle-match.md) experiments count unique profile pairs. The STEP [loop extraction test](checks/pluck.json) covers 13 selected contours with a 10 mm extrusion and a separate Gauss–Kronrod volume check. Plane indexing is local to one STEP import.

### Additional solid results

The [full set of individual inspection reports](checks/) includes topology counts and measurement settings. Selected examples follow.

| Model | CAD faces | STEP volume in mm³ |
|---|---:|---:|
| [Four rounded corners and two rims](checks/rounded-s.json) | 26 | 21,558.264 |
| [Rounded S to organic](checks/crown.json) | 26 | 177,896.563 |
| [Four-petal pocket](checks/flower.json) | 31 | 100,149.774 |
| [Hollow duct](checks/duct.json) | 86 | 79,255.844 |
| [Trefoil manifold](checks/trefoil.json) | 81 | 65,232.827 |
| [Sculpted vent](checks/vent.json) | 43 | 155,105.218 |
| [Offset pedestal](checks/bloom-socket.json) | 34 | 207,351.846 |

For the flower pocket an [independent contour integral](checks/flower-volume.json) with offset corrections agreed with OCCT to a relative volume difference of 6.57 × 10⁻⁹ or less. The [Bloom](checks/bloom-export.json) and [Surge](checks/surge-export.json) surfaces passed the sampled G2 criteria across all 20 wall seams per part. Other section combinations can have longitudinal creases or jumps in curvature.

## First solid results

The first seven curved STEP models below reimported as one valid, outward solid. Volume units are mm³. The final column is the larger of two sampled maximum surface discrepancies, in mm. It compares a tessellation of the STEP body with the native field mesh. These samples are estimates, not certified bounds. The R2 model has a separate section integral check.

| Model and raw report | CAD faces | STEP volume | Blood preview volume | Max sampled difference |
|---|---:|---:|---:|---:|
| [S profile R3](checks/s-curve.json) | 14 | 21496.095 | 21471.830 | 0.833 |
| [S profile R2](checks/s-curve-r2.json) | 14 | 21992.384 | - | - |
| [Pedestal](checks/chain.json) | 22 | 156524.232 | 156435.401 | 0.594 |
| [Carved sphere](checks/carved.json) | 114 | 287722.228 | 287729.665 | 0.570 |
| [Carved cube](checks/carved-cube.json) | 117 | 426692.423 | 426360.187 | 0.906 |
| [Joined cutting tools](checks/crossing.json) | 91 | 177385.279 | 177065.398 | 1.270 |
| [Three-axis joint](checks/fused.json) | 53 | 227905.327 | 227830.820 | 0.776 |

Mesh pitch was 0.55 mm for R3, 0.8 mm for the pedestal and 1.25 mm for the other comparisons. The STEP tessellation requested 0.02 mm chordal and 0.12 rad angular deflection. VTK sampled up to 10000 vertices and 10000 triangle centroids per direction with seed 42. Inspect both directional p95 values in each JSON report. Coarse sampling, rounding near acute corners and the non-orthogonal field blend approximation can all contribute to deviations.

The 2 mm rim initially failed validity checking with OCCT's default rational arcs. A bounded, logged retry using quasi-angular arcs succeeded with the same radius and contour selection. [Independent SciPy integration](../tools/check_s_rim.py) uses trimmed offsets of the cubic at analytic circular sections. For R2 and R3 the largest relative volume difference from the built B-rep was 1.07 × 10⁻⁹. The OCCT surface-area estimates were low by 0.025% and 0.021% respectively. See [section calculations](checks/sections.jsonl). No general accuracy bound for other profiles follows.

## Randomized study

The [expanded run](checks/seeded.csv) used seeds 0–31. For each of 128 histories the CLI wrote two plans and two meshes. All 512 invocations succeeded with byte-for-byte matching repeats. Median mesh time was 112.5 ms, p95 was 178.0 ms. Topology remained sensitive to pitch. Inverse seed 5 was the only multi-shell result at this pitch. The build during this benchmark was 90da2b31. The final executable [reproduced all 128 mesh digests](checks/replay.json) after the degree limit and optional refinement changes. For this batch change the reproduction command to `--count 32`.

### Initial eight-seed comparison

The [original three families](checks/cuts-joins.csv) and [inverted cutters](checks/inverse.csv) use seeds 0–7 and four profile tools. This is 32 distinct histories, each evaluated twice for both plan resolution and mesh generation. The sphere, block and inverse share the same physical tool frames, profiles, ordering and dimensions. In the inverse case the first tool becomes the base and drops its stock intersection blend. The fourth family adds tilted members and a boss on a hub.

All 64 native mesh runs passed oriented edge, vertex fan and positive net signed-volume checks. All 32 second meshes matched the first byte-for-byte. Each plan also resolved twice with identical bytes. At 1.25 mm pitch, outputs contained 59444–175696 triangles. The median of 64 end-to-end mesh CLI times was 107.3 ms and interpolated p95 was 120.2 ms. The worst run took 213.9 ms. Timings include launching the Linux process, input parsing, field sampling, triangulation, audit and writing OBJ on a mounted Windows drive. They exclude viewer rendering, separate hash verification, WSL startup from Windows, STEP and contact reports. Other processes were active. These are local measurements, with no Parasolid run.

| Case | Median mesh time, ms | Maximum, ms |
|---|---:|---:|
| Sphere | 109.7 | 213.9 |
| Block | 106.2 | 125.7 |
| Inverted cutters | 110.8 | 120.6 |
| Radial joins | 59.7 | 65.6 |

**Sampling failure to keep.** Inverse seed 5 at 1.25 mm produced two shells and Euler 4. At 1.0 mm and 0.8 mm the result had one shell and Euler 2. A 0.625 mm attempt exceeded the grid limit. The coarsest topology is unstable, even though the mesh is manifold. The editor warns on multiple shells. There is no universal detection of lost thin features or self-intersections.

**First STEP attempt.** All four seed-zero stress histories failed curved STEP export. The sphere, block and inverse stopped at the 1.5 mm seam on tool3. The radial case failed the first rib's rim validity check. [Exact diagnostics](checks/seed0-cad.json) are retained. The 28 other random histories were tested as native previews only. The successful STEP examples are curated parts with different parameters. There is no automatic substitution of faceted geometry for a failed STEP export.

### Joint fillet recovery

A [repeated STEP experiment](checks/retry.json) reparameterizes difficult spline rim arcs and can tighten their approximation tolerances. If sequential seam construction fails after multiple cuts or multiple joins, a bounded retry tracks surviving face ancestry and attempts the requested radii together. A different starting edge on closed contours changes marching order. Ambiguous ownership, missing requested junctions and unexpected contour propagation fail validation. Solving a junction together can change its local corner treatment. The tool emits a warning on retry.

With the first three tools, sphere and box histories through stop 4 and the inverse through stop 3 now pass STEP readback with 127, 148 and 102 faces. The full histories still fail at the fourth tool. The radial case passes the first rim and fails on the first joining seam. **No full seed-zero STEP was recovered.** All four full recipes passed [audited STL export](recovery.md) at 1 mm pitch. Both representations have distinct tolerances and failure conditions.

## Proof scope and repeatability

The new tests exhaust all 256 sign patterns of an interior cube surrounded by zero-valued exterior samples, plus all 16 winding assignments of a tetrahedron at two placements. Mesh checks verify each incident vertex link is one cycle, nondegenerate triangle area and positive net volume with compensated summation. They do not prove global geometric validity. The S distance evaluator was compared at 180 sampled points with an independent polynomial-root calculation during development. Other tests cover profile reuse, bevel datums, invalid references, rim symmetry and rollback.

Run these from the project root in Linux or WSL. Use a fresh empty directory for each batch. The runner retains every output, so reserve about 0.5 GB on a drive with space.

```sh
python3 tools/profiles.py batch --exe bin/garnet-linux-x86_64 --seed 0 --count 8 --repeat 2 --resolve
python3 tools/profiles.py refinement --generate-only --seed 5 --pitch 0.8
bin/garnet-linux-x86_64 --mesh refinement/inverse.json finer.obj
bin/garnet-linux-x86_64 --mesh examples/profiles/carved.json sphere.obj
```

Use the Python environment with OCP installed for the next commands. Rebuilding the gallery evaluates intermediate histories and can take a few minutes.

```powershell
python -B tools/check_s_rim.py
python -B tools/check.py examples/models/carved.step result.json --obj sphere.obj
python -B tools/gallery.py
```

All 27 live presets and 28 offline gallery models were [exercised in Chromium](checks/browser.json). Checks included rollback, a dimension change, an invalid dimension followed by correction, JSON save/reopen, STEP and STL downloads, contact reports and explicit re-alignment. The later notch example was also used to test recovery by subdivision. All offline history snapshots were opened. Next priorities are adaptive sampling near small fillets, preserving the identity of generated face patches, local history rebuilds, and moving general rolling-ball intersection and trimming into Blood.
