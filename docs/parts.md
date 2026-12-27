# Parts and assemblies

[Open Parts studio](https://bherbruck.github.io/garnet/parts.html) in a WebGL 2 browser with DecompressionStream. Drag to orbit, Shift-drag to pan and scroll to zoom. Choose a stage to see a saved rebuild or press play. In an assembly, click a body to select it, hide neighbouring parts or use **Explode assembly**. The single-file viewer works offline. The default **Shaded with edges** mode highlights creases and silhouettes. **Edges only** removes hidden lines. **Wireframe** includes occluded outlines. W cycles the modes. The viewer keeps the part in GPU memory while you orbit, pan and zoom. Press **R** or choose **Refine view** for a one-time, per-pixel inspection of the current angle. Press **R** again or move the camera to return to the cached geometry. Curved profiles use sampled chords. Hidden lines use up to four depth layers, so deep stacks may hide some edges.

Choose **Browse 1,017** to search the 17 original examples and 40 additional families with 25 geometric variants each. Try the [six-spoke wheel](https://bherbruck.github.io/garnet/parts.html#design/44), [return pipe](https://bherbruck.github.io/garnet/parts.html#design/415) or [vented fairing](https://bherbruck.github.io/garnet/parts.html#design/1017). The address identifies the original configuration. Download the history to preserve a modified configuration.

Use **Fillets & chamfers** to choose an existing finish and change its size. Select a body to reveal controls on supported assemblies. A change updates the final preview and its downloadable history. The saved stages and STEP files represent the original model. An edited mount must be rebuilt to regenerate STEP. Changes live in the current tab. Download the JSON to keep them.

**Combine bodies** lets you place a second field body at a world offset, join or subtract it, and set the joint fillet or bevel. Apply additional operations or update the last one. Download the combined history and run `bin/garnet-linux-x86_64 --combine-parts combination.json result.obj`. Native rebuilds check the mesh. A rendered preview alone cannot guarantee contact, valid radii or a connected result. The browser accepts up to 256 primitives and 27,000 contour samples. Combining the analytic mount and vise histories is unsupported.

On opening a generated design, the mesher chooses a grid from the part's dimensions. Long, narrow shapes receive more samples along their longest axis. During edits, a WebAssembly worker group builds a dual contour preview of the changed solid. Neighbouring tiles share a two-cell overlap and assign each triangle to one tile. The view retains the latest complete geometry while the next edit runs. Orbit and zoom reuse GPU buffers. For supported constructions the fragment shader evaluates the field gradient at each raster sample for lighting and edge detection. Complex programs use vertex normals. The shaded and edge modes use the drawing buffer at its current resolution throughout an edit.

The interactive mesh approximates fine details, which can be visible at high magnification. Refinement uses ray casting and only runs on request. It leaves the mesh and feature history intact. Edge detection uses normal and depth changes, so it can omit tangent boundaries or include small geometric discontinuities. These are display edges, not selectable topological curves.

The view program is in [tools/parts/surface](../tools/parts/surface). Rebuild its freestanding WebAssembly module with `bash tools/parts/surface/build.sh` using Clang and wasm-ld or rust-lld. The geometry kernel and native history resolver are Blood.

| Design | What to try |
|---|---|
| [Rook intake](../examples/parts/rook.json) | Play 11 stages of a 41-entry history. Change the chamfer to move the socket, loft and lip together. The tower is drilled before it joins the base. |
| [Riptide impeller](../examples/parts/impeller.json) | Change one Bézier outline to update seven tilted blades. Each local notch cuts its own blade. Finish the welded wheel with a keyed bore and seven rounded vents. |
| [Quacklight](../tools/parts/lamp.py) | Explode 14 bodies or change the three joint angles with the generator's `--pose 8 -14 10` option. |
| [Twin-rail vise](../tools/parts/vise.py) | Isolate the helical flight and bronze insert. Its 36 mm nominal travel takes 3.6 turns at 10 mm lead. The jaw returns manually. |
| [Kraken manifold](../examples/parts/kraken.json) | Compare the casting and the common chamber with eight outlet sockets, one feed and four mounting holes. |
| [Bearing mount](../examples/parts/mount.json) | Extrude a sketch, join the boss, drill five holes and fillet the boss rim. The final analytic solid is available as STEP. |
| [Whirligig](../examples/parts/hybrid.json) | Join the impeller and manifold, blend the shoulder, ream through both bodies and round the opening. The resulting wheel is fixed. |

## Rebuild from source

Build the current main branch using the [README](../README.md). The new history operations require a fresh binary. Run these commands from the repository root. The gallery builder uses Python 3.11 or later and NumPy.

~~~sh
G=bin/garnet-linux-x86_64
$G --resolve examples/parts/rook.json /tmp/plan.json
$G --probe examples/parts/rook.json /tmp/signs.json
$G --refine examples/parts/rook.json /tmp/rook.obj
python3 tools/feature_tree.py examples/parts/mount.json --binary "$G" --out /tmp/mount --save-steps
python3 tools/parts/build.py --exe "$G" --seed 42 --out /tmp/parts
python3 tools/parts/rook.py --exe "$G" --out /tmp/sweep --seed 0 --stress 128
~~~

Open `/tmp/parts/parts.html`. Its history downloads use three formats. Documents with `features` use `--mesh` or `--refine`. The bearing mount has named `nodes` for `tools/feature_tree.py`. Vise bodies use arrays of native session requests. Replay those as one JSON object per line through `--conformance`. The Python generators place components and check their fits. Garnet constructs the solids.

## Build the full library

Use Linux or WSL with a C compiler, Python, NumPy and Pillow with WebP support. The first command resolves and meshes every variant, writes 1,000 editable histories and renders thumbnails. The last command is an optional preview check using Node.js.

~~~sh
python3 -B tools/parts/library.py --exe "$G" --out /tmp/library --jobs 8
python3 -B tools/parts_viewer.py /tmp/parts/manifest.json --exe "$G" --library /tmp/library/library.json --out /tmp/parts/parts.html
node tools/parts/surface/check-live.cjs tools/parts/surface/view.wasm /tmp/library/library.json auto
~~~

The [native checks](library-checks.csv) list the requested pitch, measured area and volume, expected genus, shell count, Euler characteristic and hashes for each configuration. Design 18 in the viewer is file 0001 in the generated library. The other files follow in order. All 1,000 configurations yielded distinct native meshes and resolved surface programs. The WebAssembly check verifies finite vertices, unit normals and valid indices on every default preview. It also compares the complete triangle records for one model per family in single-worker and eight-worker modes. These checks apply to the supplied configurations at the indicated resolution. An arbitrary edit can remove a wall or change connectivity.

## Check camera interaction

With Chrome, Playwright for Python and NumPy installed, run the following commands against the built page.

~~~sh
python3 tools/parts/check_orbit.py /tmp/parts/parts.html
python3 tools/parts/check_zoom.py /tmp/parts/parts.html
~~~

The orbit check tracks worker messages and WebGL uploads through camera movements and pauses, then checks one edit and a manual refinement. The zoom check compares the cached intake shoulder against a ray-cast reference at seven magnifications.

## Sketch and combine

* A `sketch` places a `section` on an earlier feature's construction frame using `anchor` and `face`. It can also copy a `profile` by name and apply `profile_scale`. Local `at`, `axis` and `ref` set position and orientation. The plane follows support edits even if a later cut splits the face.
* An `extrude` uses `sketch` and spans from `-back` to `height` along the normal. Both lengths are nonnegative. An outward-facing bore usually needs a long `back` and a short positive overrun. The first solid defaults to `mode` of `base`, later ones to `join`. Use `cut` to remove stock.
* A `loft` connects `sketch` to `to` on distinct parallel planes. Its top datum preserves the upper plane's offset and rotation. Each end has a straight collar occupying 5% of the height. Profile matching preserves rational spans. Angular seams can have tangent jumps.
* A `begin` starts a component with its own base. Work on it using local cuts and joins. A named `combine` adds it to the parent or subtracts it with `mode` of `cut`. A later `finish` can reference that combination for a `seam` fillet or a `bevel`. Components can be repeated sequentially. Nesting is unsupported. A positive `stop` inside a component previews its union with the parent.
* `--probe` evaluates the supplied `probes` array of up to 65,536 world points. Negative means material, positive means air. Magnitudes are field values and may differ from shortest distances. See the [history reference](history.md) for limits.

## What the checks establish

The seed 42 gallery has 56 independently audited bodies. The assembly screen finds 202 separated mesh pairs and nine contact candidates at the intended vise seats. No pair was classified as overlapping. The lamp has nominal 0.10 mm bond allowances. The vise allows room for retaining compound. Adhesives, wiring, fasteners, load ratings and full-motion collision checks are outside this model.

The native intake sweep checks material signs, connectivity and Euler characteristic on seeds 0 through 127. Its saved stages also check the direction of volume changes. The independent triangle check traces five segments per passage through the intake and combined casting. These samples do not certify a minimum wall thickness, self-intersection freedom or arbitrary part families.

The analytic mount requires a fully supported cylindrical boss, an uninterrupted top rim and disjoint through-bores that clear the rim. The freeform builds use sampled implicit solids. Blending oblique fields approximates a rolling-ball fillet. Grid pitch can change topology, so the generators check expected shell counts and handles. The combined part uses 0.85 mm pitch. Its shared passage gives 26 handles and an Euler characteristic of −50. General trimmed B-rep export for these field histories remains open.
