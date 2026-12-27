# Recover an approximate STL from a feature history

If a rolling fillet or seam blend stops STEP construction, the native Blood field evaluator may still produce a usable triangle mesh. Save the history as JSON. Run from the project root with Python 3.10 or later on Windows with WSL, or use python3 on Linux. This utility uses only the Python standard library and the bundled Linux Garnet executable.

~~~powershell
python -B tools/mesh_recovery.py examples/profiles/sphere.json sphere.stl --target 1.0 --report sphere-check.json
~~~

Use a new output name or an STL you intend to replace. The command prints JSON and optionally saves the same data with --report. The input history remains unchanged. Select millimetres when importing the STL into a slicer because STL does not specify units. Keep the JSON for later edits. This path never invokes the STEP exporter.

## Read the diagnostic report

- **target_mm** defaults to the history pitch, or 1 mm if missing. The native range is 0.01 through 100 mm. Smaller pitches usually cost more time and memory. Pitch controls grid spacing for sampled fields and axial step for standalone lofts. It does not bound surface error.
- **steps** lists attempts at 1.5625, 1.25 and 1 times the target, clipped to 100 mm with duplicate levels removed. Each execution gets 60 seconds. A failed coarse diagnostic is retained. A failed target stops export and preserves the old STL. The exporter never silently substitutes a coarser mesh.
- **warnings** identifies changes in shell count or Euler characteristic, absolute volume changes over 1% between successive successful levels, multiple shells and other inspection concerns. Check these before slicing. A successful export may carry warnings. Unchanged Euler and volume do not rule out disappearing holes or bridges.
- **components** lists each connected STL shell, its signed volume, Euler characteristic and axis-aligned bounds. A cavity wall is a separate shell. **volume_mm3**, **area_mm2** and **triangles** describe the actual STL. **float32_volume_change_pct** compares its volume to the final native mesh. Hashes identify the input bytes and STL bytes.
- **status** is ok or failed. Failures return a nonzero exit code. If the grid exceeds native resource limits, explicitly increase the target pitch. For rounding failures, move the model closer to the origin or change the sampling pitch.

## Checks and limitations

Every successful native run audits the indexed triangles. At the requested pitch the converter rounds coordinates to float32, rejects merged vertices and collapsed or flipped triangles, then recomputes normals. It rereads the staged binary STL, welds exactly equal coordinates and checks one directed cycle of incident faces per vertex. This verifies opposite edge pairing and catches isolated pinches. It compares counts with the native mesh and requires finite positive net signed volume. A negative shell must fit inside the bounding box of a positive shell. Inspect cavity nesting separately.

Temporary history and OBJ files stay under .blood/recovery. The validated STL is published by a same-filesystem atomic rename. When the output is on a different filesystem, the staged STL is created next to the destination. The optional report is published separately.

The result approximates a field, including non-orthogonal blends. These checks establish combinatorial closure and orientation consistency. They cannot guarantee absence of geometric self-intersections, proper nesting, minimum wall thickness, supportability, material strength or an exact radius. Inspect layer previews and dimensions before making a physical part.

## Reproduced cases

All four seed-zero stress histories that failed the original curved STEP exercise passed STL checks at a 1 mm target. Each had one shell and unchanged Euler characteristic across the three pitches. These measurements describe the independent field representation.

| Input in examples/profiles | Triangles | Euler | STL volume, mm³ |
|---|---:|---:|---:|
| sphere.json | 237244 | −12 | 184920.000 |
| box.json | 261600 | −12 | 210684.427 |
| inverse.json | 210360 | 2 | 90015.613 |
| radial.json | 95448 | 2 | 47742.158 |

The following commands reproduce a sensitivity check. Choose a fresh directory for the generated histories.

~~~powershell
python -B tools/profiles.py refinement --generate-only --seed 5 --pitch 0.8
python -B tools/mesh_recovery.py refinement/inverse.json seed5.stl --target 0.8 --report seed5.json
~~~

This case reported two shells at 1.25 mm and one shell at 1.0 and 0.8 mm. A second run targeting 0.625 mm exceeded the native grid limit. The previous STL hash remained unchanged. A separate seed-zero sphere with 12 cutters showed topology changes at both refinement steps, even though the 1 mm STL passed its local manifold checks.
