# Modeling in Garnet

Build from a named feature history, extract a planar loop or join unlike profiles. Blood resolves supports and linked sketches, constructs rational transition patches, evaluates implicit solids and produces audited meshes. A separate Open Cascade companion constructs curved boundary representations, exports STEP, reopens the files and checks the results. The two evaluators can disagree. The [validation report](curved-validation.md) includes failures and measured discrepancies.

[Parts studio](https://bherbruck.github.io/garnet/parts.html) · [Build parts](parts.md) · [Open the offline gallery](../gallery/studio.html) · [Live editor](../tools/Start%20Garnet.cmd) · [History format](history.md) · [Blood sources](../src/field/history.blood) · [Earlier orthogonal kernel](v0.1.md)

![Hollow transition with linked flanges](duct.png)

## Feature histories

In the [live history browser](http://127.0.0.1:8743/bench#history), pick a step and edit its dimensions. **Rebuild through here** regenerates the preceding features and the selected step. **STEP** exports the current solid where supported. **JSON** saves the editable history. For example, try [the first round](http://127.0.0.1:8743/bench#history/chain-top-loop-after-corners-2e5720bd7405f7c3/002-fillet) or [a cut at a tangent bore](http://127.0.0.1:8743/bench#history/touching-curved-profiles-aac09ee1f9c24e1d/007-difference).

[Edit the rounded S](http://127.0.0.1:8743/bench#history/Rounded%20S/round) to see the native measurements change with height and fillet radius. The [profile gallery](http://127.0.0.1:8743/#rounded-s) provides a separate visual model.

The [offline catalog](scoreboard.html#history) includes per-step measurements. See [remaining benchmark cases](coverage-gaps.md) for the limits of the current build.

## Native benchmarks and adaptive viewing

[Rebuild a native feature history](feature-history.md) · [Benchmark results and limitations](benchmarks.md) · [Springcraft report](springcraft.html) · [BRep Bench](native-bench.md) · [STEP coverage](readbench.md) · [Exact predicate tests](predbench.md)

Zoom the [live duct](http://127.0.0.1:8743/#duct) or the [offline duct](../gallery/studio.html#duct). Use **Wireframe** to see refinement, or click **Adaptive** to compare the underlying triangles. [How zoom works](meshing.md#adaptive-detail) explains the geometry and display limits.

The native Blood kernel now exposes a JSON session for placed solids, revolved sections, selected Booleans, edge treatments, STEP and measurements. See [the native workflow](native-session.md) and try the [rounded plate](../examples/rounded-plate.step), [slot plate](../examples/slot-plate.step), [intersecting cylinders](../examples/steinmetz-common.step) or [joined cylinders](../examples/steinmetz-union.step). These operations are available through the command line. The live history editor retains its own command set.

## Start with the duct

Open [the duct](http://127.0.0.1:8743/#duct) while Garnet is running. Its outer transition goes from a circle to an offset lobed profile. Two flanges reuse scaled copies of its end profiles. A second transition cuts through the core. Six drilled holes intersect the lower flange.

Switch between **Preview**, **Refine** and **CAD surface**. Refine improves the native mesh without changing its connectivity. The CAD view uses a curvature-adapted tessellation and opens immediately for the included duct. Editing goes back to the fast native preview. See the [side-by-side measurements](meshing.md), [duct STL](../examples/meshes/duct.stl), [STEP](../examples/models/duct.step) and [editable history](../examples/profiles/duct.json).

## Results at a glance

- [All 64 ordered profile pairings](matrix.md) passed mesh and STEP checks on fixed examples. These include sharp and filleted S profiles, circle, ellipse, rectangle, rounded rectangle, a harmonic outline and a custom rational loop.
- [The mathematical derivation](transitions.md) covers axial G2 continuity and the conditions for smooth, simple walls. A [second checker](sweep.md) uses exact rational arithmetic to detect polygon contacts between height samples.
- [1,240 mixed CADFS pairs](cadfs-profiles.md) gave 1,024 direct mesh passes and 181 additional proposals using seam changes, [matched subdivisions](rematch.md) and [tangent direction](angle-match.md). The proposed walls differ from the initial walls. 35 pairs remain unresolved. These are mesh trials. The 25 curved STEP examples are a separate set.
- [Seeded cuts and joins](curved-validation.md) cover 128 histories. All built reproducible native meshes. Four difficult full histories tested for STEP still fail at intersections. [Checked STL](recovery.md) gives a separate approximate export path.

## Try the history

On this Windows workstation double-click **Start Garnet.cmd**. It runs a loopback-only local server with Windows Python, opens the editor and invokes the bundled Linux executable through WSL. Keep the terminal open while editing. Ctrl+C stops it. No cloud service is involved.

1. Choose **Machined pedestal**. Roll back to the pin extrusion, change the pin diameter from 13 to 12 mm, then select **Show final**. The angled boss reuses that profile.
2. Change the 15 mm bevel to 16 mm. The inclined boss and bore move with its support plane. Use **Save JSON** to keep edits.
3. Choose **Intersecting ports**, **Cube with crossing channels** and **Joined cutting tools**. Compare the same three tools as cuts in two different stocks and as positive material with no stock.
4. Choose **Seeded sphere cuts**, **Seeded block cuts** and **Inverted cutters** for a tougher four-tool example. **Check blends** downloads candidate overlap regions with feature names and witness coordinates. **Save triangle OBJ** saves the displayed approximation. **Save STEP** requests a separate B-rep rebuild and can fail on difficult fillets.

The offline gallery opens directly in a WebGL 2 browser. It has 28 models and 51 history snapshots, including 13 versions of the pedestal. The live modeler has 27 presets. Select a feature, choose an operation and click **Add**. Appending from an earlier step keeps subsequent operations. Use the profile selector to link sketches, the position controls to change datums, or **New** to start a fresh part. Save JSON before reloading. Unsaved edits live only in the tab.

## Reuse existing STEP geometry

List planar faces, extract one outer boundary or individual hole and create a new extrusion along the face normal. The [extractor](../tools/pluck.py) supports lines, conics and convertible Bézier or B-spline segments up to degree 20. Select one loop at a time. Use `--loop 1` for the first inner wire. Planar indices are local to an import. Check the listing after changing the file. [Thirteen tested loops](checks/pluck.json) passed mesh and STEP extrusion checks. For named cap-based edits on existing horizontal ends, see [the cap editor](history.md#editing-existing-caps-through-open-cascade).

~~~powershell
python -B tools/pluck.py examples/models/trefoil.step --list
python -B tools/pluck.py examples/models/trefoil.step bottom contour.json --history raised.json --height 12
python -B tools/export.py raised.json raised.step
~~~

## Curved STEP solids

| Editable recipe | Download | Construction |
|---|---|---|
| [Corner-rounded S](../examples/profiles/rounded-s.json) | [STEP](../examples/models/rounded-s.step) | Four 3 mm planar rounds followed by 2 mm top and bottom rounds |
| [Ribbon](../examples/profiles/ribbon.json) | [STEP](../examples/models/ribbon.step) | Circle to filleted S |
| [Surge](../examples/profiles/surge.json) | [STEP](../examples/models/surge.step) | Two asymmetric, offset, curvature-continuous organic sections |
| [Trefoil manifold](../examples/profiles/trefoil.json) | [STEP](../examples/models/trefoil.step) | Ten features including repeated elliptical ports and a radial bore |
| [Hollow duct](../examples/profiles/duct.json) | [STEP](../examples/models/duct.step) | Transition shell, two linked flanges, transition cutter and six holes |
| [Sculpted vent](../examples/profiles/vent.json) | [STEP](../examples/models/vent.step) | Oblique changing profile through a sphere, blended at the openings |
| [Bloom coupling](../examples/edits/bloom-edits.json) | [STEP](../examples/models/bloom-through.step) | Extend an imported cap and add six counterbores |
| [Twin-port nozzle](../examples/edits/nozzle-edits.json) | [STEP](../examples/models/nozzle-full.step) | Ten cap-level operations on the rectangular-to-elliptical nozzle |
| [S curve, R3](../examples/profiles/s-curve.json) | [STEP](../examples/models/s-curve.step) | Two cubic Bézier rails and two straight ends, 14 mm extrusion, 3 mm rim fillets |
| [S curve, R2](../examples/profiles/s-curve-r2.json) | [STEP](../examples/models/s-curve-r2.step) | The same extrusion with 2 mm rim fillets |
| [Machined pedestal](../examples/profiles/chain.json) | [STEP](../examples/models/chain.step) | Repeat a named profile on a 45° bevel, blend, bore and soften the lip |
| [Sphere](../examples/profiles/carved.json) | [STEP](../examples/models/carved.step) | S channel, rectangle and inclined bore with seam fillets |
| [Cube](../examples/profiles/carved-cube.json) | [STEP](../examples/models/carved-cube.step) | The same three cuts in an 80 mm cube |
| [Joined cutters](../examples/profiles/crossing.json) | [STEP](../examples/models/crossing.step) | Those three tools joined without stock |
| [Three-axis joint](../examples/profiles/fused.json) | [STEP](../examples/models/fused.step) | Cylinder, inclined rectangular brace and angled round bar |

## Commands

Run in the project root. Preview requires Windows Python 3.10+ and Ubuntu WSL2, or Python on Linux x86-64. STEP export requires `cadquery-ocp==8.0.1.1.0` in the Python environment that runs the server. Transition checking and rematching also require NumPy. The optional CAD surface mode for changed geometry uses Gmsh 5.0.0. The analysis scripts additionally use VTK and SciPy. The offline gallery is self-contained.

```powershell
python -B tools/live.py --open
python -B tools/export.py examples/profiles/chain.json edited.step
python -B tools/export.py examples/profiles/chain.json bevel.step --stop 8
wsl.exe --exec ./bin/garnet-linux-x86_64 --mesh examples/profiles/chain.json preview.obj
wsl.exe --exec ./bin/garnet-linux-x86_64 --resolve examples/profiles/crossing.json plan.json
wsl.exe --exec ./bin/garnet-linux-x86_64 --contacts examples/profiles/inverse.json contacts.json
```

On Linux omit `wsl.exe --exec`, use `python3`, and run `chmod +x bin/garnet-linux-x86_64` if the archive extractor dropped the executable bit. Choose new destination paths. Successful exports replace existing destinations.

## Scope

The original [orthogonal solid kernel](v0.1.md) remains available. Its integer CSG, STEP reader, OBJ format and limits are distinct from the new millimetre-based history and triangle format. Use `--inspect` to read supported advanced topology. General curved STEP re-import into editable Blood geometry is open work. Keep the JSON alongside STEP.

The [full set of CAD examples](../examples/models/) includes adapted first-sketch contours from [CADFS by Pyatov et al.](https://huggingface.co/datasets/VladPyatov/CADFS#license), CC BY 4.0. See [author credits and transformations](cadfs-profiles.md#reproducible-sample).

The native field evaluator approximates non-orthogonal fillets and samples at the requested pitch. Thin details and connectivity can change under refinement. Named supports are construction datums. Interactive viewport face picking, stable generated-edge names, general trimmed NURBS intersections, and guaranteed constant-radius rolling-ball solutions in Blood remain open. Operate on trusted inputs. There has been no head-to-head Parasolid benchmark.
