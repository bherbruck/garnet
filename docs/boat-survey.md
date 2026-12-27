# A hull from section and surface measurements

The metrology source is Daniel Norée’s [#3DBenchy](https://www.printables.com/model/1263390), the public domain CC0 1.0 STEP release exported from FreeCAD on 2025-01-31. The decompressed SHA-256 is `ff85d2279654a50521949262228863c51e74d27a86e7b1ffb4fa8a81ec8db73f`. BRep Bench distributes this file under `cases/integration/benchy.step.gz`. Its SPEC section on reference shapes permits numeric measurements including control nets. It prohibits importing the original faces or triangles, or reading the model at runtime.

## What crosses the boundary

Run this from the Garnet source directory to repeat the **offline** survey. The initial run used Python 3.14.2, NumPy 2.4.1 and SciPy 1.18.1. Matrix arithmetic in other builds can change the last digit. The program takes only a STEP source, compressed or plain, and a numeric table destination.

```sh
python tools/measure_boat.py ../brep-bench/cases/integration/benchy.step.gz src/vessel/hull_stations.blood
```

The generated module has two independently sorted tables in millimetres. Each row is a variable-length series of decimal measurements. String literals are chunked for the compiler. Newlines separate records. The script preserves local side and orientation information. It inspects incident faces to decide which two sides to probe and which way their normals point. In particular this is a dense survey of the original curve network, not an independent redesign from the length and beam alone.

* The first table contains untrimmed supports. Type 1–4 denotes a cylinder, sphere, torus or cone with location, axis, radial direction, radius and, where applicable, minor radius or semi-angle. Type 5 has extrusion direction followed by a sampled spline profile. Type 6 has two spline bases, a rational flag and a rectangular grid of measurements. Coincident rows are coalesced. Planes have no rows.
* A spline basis records degree, station count and repeated interior knots in a normalized active domain. Measurements at the Greville averages are XYZ for polynomial data and homogeneous XYZW for rational data. The probe script evaluates these from the source, decoupling the survey from the original pole arrays.
* The second table contains 3,752 rails. Each has a type, two endpoint locations and its measured geometry. Lines have midpoint and tangent, conics have a frame and radii, splines have one basis and XYZ stations. Two probes follow, for forward and reverse travel. Each probe stores just a support class, position on the untrimmed sheet and outward normal. Sampling away from tangencies distinguishes equal first derivatives on different supports.
* No source identifiers, indices into the other table, parametric trim curves, face records, loop membership, traversal sequence, triangles or mass properties are in these rows. The generated file is substantial. The full survey is counted in `modules.toml`.

## What Blood reconstructs

`garnet.vessel.survey_step` is the native entry point for trusted measurements and a Garnet AP214 preamble. It solves banded collocation systems along each spline axis in homogeneous coordinates. It associates each oriented rail with a support by position and normal, using analytic projection, control-hull bounds and local least squares for curved sheets. It recovers planes directly from gauge offsets. The kernel welds endpoints, follows oriented edges by shared support and vertex, continues across periodic seams and nests holes by winding and projected containment. Loops are rotated to begin with a long chord for stable inversion. It exports the resulting manifold shell using analytic, extrusion and rational or polynomial B-spline geometry. The file declares 0.001 mm uncertainty, matching the measurement source.

This reconstruction assumes a manifold shell with nonbranching continuations or explicit seam rails. It can reject ambiguous or unclosed regions. Its sampled nesting test assumes distinct loops with a suitable planar projection. It does not certify arbitrary noisy scans, exact face coincidence or global absence of self-intersection.

## Independent checks

After building Garnet, run the unaltered upstream harness via `tools/bench.py`. To inspect just the native output, use

```sh
bin/garnet-linux-x86_64 --bench integration/benchy /tmp/ship.stl /tmp/ship.step
python ../brep-bench/harness/step.py /tmp/ship.step
../brep-bench/harness/mass/target/release/mass /tmp/ship.step
```

A focused Linux build using Blood 0.0.24 produced one closed AP214 solid with 2,453 vertices, 3,752 edges, 1,479 loops, 1,385 faces and zero unpaired edges. BRep Bench’s independent Rust measurer reported 15,550.92447 mm³ and 9,432.39198 mm². Its `grade_step` passed all four checks including centroid and inertia. Open Cascade 8.0.1.1 transferred a single solid with 1,385 faces and passed `BRepCheck_Analyzer`. Its integrated volume and area were 15,550.97199 mm³ and 9,432.39141 mm². The small disagreement between readers is material for precision work. On this source, edge and surface geometry can differ by several micrometres.


## Tumbling the reconstructed body

The challenge uses the same support and rail measurements, fitted control nets, inferred trim loops and shell as the static case. The public Blood operation `garnet.vessel.sweep_survey` takes a survey, a pivot, four Bézier points, three world-axis turn angles and two grid pitches. Its construction and publication read no STEP or STL input.

1. Subdivide oriented loops into fans in the supporting surface's parameter chart. Reuse the measured rail samples around their boundaries. Accumulate signed vertical crossings to obtain a winding field, including cancellations from inner loops and concave regions. A grid column with inconsistent winding at infinity is discarded. Axial passes estimate signed distance in a narrow band around the boundary.
2. Carry the pivot along the specified cubic with simultaneous roll, pitch and yaw. Invert the resulting poses at the output grid. Bound the motion sampling interval using the control polygon speed and an enclosing radius times the sum of the angular rates. Clip each world scanline against the bracket's local box.
3. Approximate the continuous minimum of the moving field over each short time interval. Interpolate the inverse trajectory by a chord and the trilinear field values by a quadratic, including interior minima, with finer intervals near contact. This addresses motion between successive poses. It does not certify exact contact times.
4. Keep the largest connected material component, extract the zero contour with Garnet's tetrahedral subdivision, and check oriented edge pairings, vertex links and signed volume before emission. The runner declares mesh measurement and explains the absence of an analytic STEP representation for this sweep.

The 0.35 mm source raster estimated the stationary hull volume as 15,519 mm³ in a focused run. The moving approximation can miss narrow cavities and thin details. Its topology and area depend on the sampling pitches. The upstream challenge is **unsettled**. A closed result earns “built” and does not establish a reference-grade answer or agreement to 2×10⁻⁵.

## Repeating the motion and the post-run audit

The native executable accepts a mesh path and an optional STEP path. The motion case emits only the mesh. Run the post-run audit independently of the runner. It takes the generated files and uses the upstream readers and grading functions. It assumes successful generation. The full harness also checks the runner protocol, time and prerequisite.

```sh
bin/garnet-linux-x86_64 --bench swept/tumbling-benchy /tmp/tumble.stl /tmp/tumble.step
python3 tools/audit_boat.py ../brep-bench /tmp/ship.step --tumble /tmp/tumble.stl
```

Pass `--mass FILE` to point at a separately built upstream mass reader. Pass `--occt` in an environment with OCP to repeat the independent transfer and validity check. The Rust reader can include a diagnostic `by_surface` field for the alternative convention of orienting loops relative to underlying surfaces. This model orients loops relative to the directed faces, and the primary measurement uses that convention.

| Output pitch | Triangles | Estimated volume in mm³ | Estimated area in mm² |
| --- | ---: | ---: | ---: |
| 1.25 mm, development run before detached-component removal | 249,844 | 334,989.54 | 48,337.99 |
| 1.00 mm, published configuration | 393,372 | 335,283.19 | 48,525.69 |

The first result comes from the internal mesh audit. The second comes from the upstream STL reader, which found no degenerate triangles or unmatched edges. The difference is a sensitivity check only, since the component filter also changed. It is considerably larger than the challenge’s tolerance for agreement between independent solvers. The published mesh has 13 boundary shells including interior regions. Their persistence under finer spatial resolution is unverified.

