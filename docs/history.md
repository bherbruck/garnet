# Editing a Garnet history

The editable model is a JSON object containing an ordered `features` array. Lengths are millimetres. `pitch` selects the preview lattice spacing, default 1 mm. `stop` is the number of history entries to evaluate. Zero or omission evaluates all entries. IDs must be unique. References name earlier sketches or solid features. A finish can also target the seam of a named combination.

## Minimal pattern

```json
{
  "pitch": 0.8,
  "features": [
    {"id":"stock","op":"base","kind":"box","length":80,"width":50,"height":30},
    {"id":"bevel","op":"finish","kind":"chamfer","anchor":"stock","chamfer":14},
    {"id":"boss","op":"join","kind":"circle","length":12,"height":18,
     "anchor":"stock","face":"chamfer","at":{"x":0,"y":0,"z":7}},
    {"id":"root","op":"finish","kind":"seam","anchor":"boss","blend":1.5},
    {"id":"rim","op":"finish","kind":"rim","anchor":"boss","edge":"top","rim":1}
  ]
}
```

Select a profile with `"profile":"boss"` on a later cut or join to inherit its sketch dimensions. The new extrusion has its own height, location and edge finishes. For a complete example see [chain.json](../examples/profiles/chain.json).

## Operations and frames

| Key | Meaning |
|---|---|
| `op` | For primitive tools start with `base`, then use `cut` or `join`. For linked sections see [Parts and assemblies](parts.md). A `finish` edits its owner's construction. |
| `kind` | `box` extrudes a rectangle, `circle` a disk, `spline` a closed cubic S strip. `sphere` is a solid primitive. |
| `length` | Full local x span or full diameter for circles and spheres |
| `width` | Full rectangle width or vertical spacing between the spline rails |
| `height` | Full extrusion depth, symmetric about the local origin |
| `amplitude` | Signed y displacement of the two middle Bézier control poles, in opposite directions |
| `anchor`, `face` | Earlier feature ID and its construction datum. Defaults to the world frame when both are omitted. |
| `at` | Local coordinates of the new solid's centre relative to the datum |
| `axis`, `ref` | Local extrusion direction and approximate local x axis, default +Z and +X. Enter each as an object with numeric x, y and z. |
| `rim`, `edge` | Pre-Boolean fillet of cap perimeter edges. Choose `both`, `top` or `bottom`. |
| `chamfer` | Equal distances along +X and +Z faces of a box, on their common edge. A bottom rim can coexist if its radius plus the chamfer is less than the height. |
| `bevel` | Chamfer the joining or cutting seam. Choose a bevel or a blend on each seam. |
| `blend` | Fillet of the joining or cutting seam at the feature's insertion point |

The orthonormal frame uses normalized axis z, y = normalize(z × ref), x = y × z. Parallel or vanishing directions fail. At a top datum, pick z displacement equal to half the new height minus desired penetration. For an 18 mm high boss, 7 mm displacement gives 2 mm overlap.

Datums are `center`, `top`, `bottom`, `right` (+X), `left` (−X), `front` (−Y), `back` (+Y) and `chamfer`. A curved support offers a tangent frame at its nominal mid-point or pole. A chamfer of size d on a box of length L and height H has a local centre ((L−d)/2, 0, (H−d)/2), normal (1,0,1)/√2 and local x parallel to the original +Y. This makes a new boss follow a change to d.

## Editing semantics

`finish` with kind `corner`, `rim`, `seam`, `bevel` or `chamfer` sets the corresponding radius or distance on its named `anchor`. Last assignment for each attribute wins within the active prefix. A zero value suppresses that finish. Rebuilding replays the modified owner and its downstream dependants. Rim and chamfer operations act on the original extrusion. Seam rounding and bevels act immediately after that feature's Boolean. A later finish cannot arbitrarily select an edge left by several subsequent cuts.

Construction datums persist even when a face has split or disappeared. The native preview permits disconnected components. The companion requires a connected, positive-volume result and rejects a no-op or invalid Boolean. There is no automatic nearest-face retargeting.

## S-curve and rounded fields

The lower and upper rails use control x positions −L/2, −L/6, L/6, L/2 and y values (0,A,−A,0) translated by ±W/2. Their end points close with two segments. With u = 2x/L the centreline is 3A(u³−u)/4. Parallel translation makes the unrounded planar area LW. Central inversion exchanges the rails and preserves signed distance. The native solver isolates critical points of the squared distance on each rail using Bernstein subdivision and safeguarded Newton iteration. The numerical solver has no certified floating-point error bound.

A locally orthogonal intersection uses the distance to the product of two intervals shifted inward by r and then offset outward by r. In the active quadrant, (a+r)² + (b+r)² = r². The circular section meets each straight segment tangentially. General non-orthogonal seams use the same field combination as a preview approximation. They need a separate rolling-ball solution for CAD.

## Diagnostics and cost

`--contacts` evaluates the active bands of earlier and later finishes at sampled mesh vertices. Each pair gets a count, an axis-aligned bounding box and a witness in mm. Multiple disconnected regions for one pair share that box. A sample can be near a hidden intermediate surface. Missing pairs can result from insufficient sampling. Use the output to locate candidates for inspection.

History is limited to 128 entries, pitch 0.01–100 mm, extents up to 10000 mm per local dimension, 8192 grid points per axis, eight million grid samples and 80 million sample-feature visits, including full-grid combination passes. Individual tools only visit a padded bounding window. Contact reports have a separate 60 million vertex-feature limit. The editor limits request size to 200000 bytes and output size to 48 MB. Reduce complexity or increase pitch when a guard trips.
## Round all the S corners

[The rounded S](../examples/profiles/rounded-s.json) uses `corner: 3` at the four vertical junctions and `rim: 2` on both cap loops. For separate history entries, choose finish kind `corner` and supply the planar radius in `corner`. An ordinary linked spline inherits this radius unless it has its own nonzero corner. The direct CAD evaluator rounds the four axial edges before dressing the end loops. The native preview trims the cubics and inserts rational circular arcs, then uses 48 chords per curved span for signed distances.

For a lower rail tangent of slope m, the interior unit normal is (−m,1) / √(1+m²). For a wall at x = σL/2, σ = ±1, the fillet center must be at x = σ(L/2−r). Equating this coordinate to the x coordinate of the rail shifted by r times its normal yields the one-variable equation in [scorners.blood](../src/loft/scorners.blood). Central inversion gives the other rail. Tangent continuity is G1. The curvature of a circular arc generally differs from that of the adjoining line or cubic. Large radii can consume a straight end or exceed local curvature limits.

## Profiles and transitions

[Hollow lobed duct](../examples/profiles/duct.json) is a ten-operation example. Try changing the outer upper section and reloading the final step. The upper flange references that outlet. The inner cutter has its own dimensions and must stay inside the skin if the design requires a continuous wall.

* `kind: "loft"` is a single, standalone base. Its inlet begins at z = 0. The preview triangulates indexed section rings and closes each concave cap with ear clipping. Pitch sets the axial spacing in the changing section, subject to a minimum of eight intervals. Straight collars use one ruled strip each.
* `kind: "transition"` uses the same controls as a base, join or cut in a longer feature history. Its origin is halfway between the caps. The native preview samples the changing cross-section on the usual field lattice. Its planar field gives the sign of material, with approximate 3D distances on sloped walls. Its top and bottom datums lie on the extrusion axis even when the section has an offset. It accepts a Boolean seam blend. Apply cap finishes to a linked extrusion or use the separate cap editor below.
* Each takes `lower` and `upper` profile objects, positive `neck` and `collar` straight lengths (default 10 mm each), and a positive `height` for the changing part. Total height is their sum. The resolved Boolean tool stores this total in its height. A standalone plan stores a three-ring array of patches.
* `kind: "custom"` extrudes one loop specified by `section` using the same profile objects. It also accepts a raw `spans` array when there is no section. See the [weighted pocket](../examples/profiles/flower.json) and [trefoil](../examples/profiles/trefoil.json). This supports cuts, joins, rim selection and seam blending. Custom and transition datums are center, top and bottom.
* To extract the end of an earlier transition, set `profile` to its ID and `port` to `lower` or `upper` (default). The result is a new extrusion with a linked profile. A positive `profile_scale` multiplies linked sketch coordinates, including profile offsets, about their local origin. The new extrusion depth and its rim and seam settings are independent. Bottom attachment reverses the y direction in the datum, so check the orientation of asymmetric profiles.

| Profile kind | Fields in the section |
|---|---|
| circle | Positive diameter in length or explicit positive radius, which takes priority |
| ellipse | Full length and width |
| box | Full length and width |
| rounded | Rectangle dimensions and positive corner radius up to the smaller half dimension |
| spline | Length, width, signed amplitude and optional planar corner radius in radius |
| organic | Length and width before harmonic modulation, plus lobes, skew and square. [Regularity bound](transitions.md) |
| custom | One closed loop with 1–64 ordered spans. Each span has 2–21 Cartesian control points with x, y and optional positive weight w |

A section may include `dx`, `dy` and a zero-based `seam` span index. The first circle arc traverses the bottom, matching the first edge of a rectangle. Custom endpoints must coincide exactly. Winding is estimated with chords and reversed if needed. Each loop should be simple and have no holes. A separate cutter can create a hole. Illustrative rational span syntax is `{"points":[{"x":3,"y":0},{"x":3,"y":3,"w":0.7071067811865476},{"x":0,"y":3}]}`.

The paired polynomial degrees may add up to at most 20. The matcher subdivides unequal span counts at their shared partition. Adjacent span endpoints remain in order. The smooth step in height has zero first and second derivatives at both collars. [Continuity derivation](transitions.md) explains which longitudinal boundaries can remain sharp. Only some section pairs have full wall G2 continuity.

### When correspondence folds

Blood tests each moving chord polygon for potential contacts throughout the height using floating-point quadratic roots, with 33 additional sampled rings. It uses up to 40 angular steps per matched span, fewer for large profiles, and one chord between two affine linear spans. The higher-level STEP command runs a separate [exact rational check](sweep.md) on angular samples of the exported net, including linear spans. It needs NumPy. Results concern the polygon at the chosen angular resolution. Neither check certifies the smooth geometry between chords.

A failed standalone loft can show **Find alternate seams**. The editor tries up to 24 other span correspondences, then up to 30 matched subdivisions. A subdivision proposal replaces the sections with explicit custom spans and gives a sampled endpoint error. A proposal explains the changed indices before **Apply alignment**. Undo restores the old values. The two outlines stay fixed, but a different correspondence changes the intermediate sections and can change volume. [CADFS trial results](cadfs-profiles.md) include cases in which even alternate seams could not make the sampled shape valid.

## Editing existing caps through Open Cascade

The separate [cap editor](../tools/loft_features.py) can start from an existing STEP solid with unambiguous horizontal inlet and outlet faces, or a resolved loft net. It reads named edit lists outside the native timeline. It supports profile extension with scaling about an area centroid, rim fillets, blended cylindrical bosses, through or blind bores, counterbores and circular patterns. Anchors retain their construction planes. New operations look up faces on the current solid. Use `--stop N` to replay a prefix.

~~~powershell
python -B tools/loft_features.py examples/models/bloom.step coupling.step --features examples/edits/bloom-edits.json
python -B tools/loft_features.py examples/models/nozzle.step twin.step --features examples/edits/nozzle-edits.json
~~~

