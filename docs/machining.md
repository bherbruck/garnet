# Native machining envelopes

The machining API is `garnet.machining`. Use `raster_cut` for parallel ball milling, `finish_globe` for a radial finishing program, `carry_cut` for the leaning cutter, `upright_cut` for a planar path that can cross itself, and `wheel_cut` for a ring. Its public operations build a `ChartBody` with volume and area in millimetres cubed and squared, plus an oriented STL approximation. They integrate the boundary before triangulating it. Garnet has no STEP serializer for these trimmed contact surfaces. The benchmark adapter reports that limitation as `step_error` and uses the harness's STL route. These results do not establish general STEP or general five-axis tool-motion support.

## Geometric arguments

* **Parallel passes.** For a pass at transverse offset `d`, the lower hemisphere of a radius `r` tool has a longitudinal section of radius `sqrt(r² − d²)`. Along a straight move of slope `m`, the minimizing longitudinal centre lies at `x − m sqrt((r² − d²)/(1 + m²))`, clamped to the segment. Taking the minimum over the intersecting segments gives the exposed surface. The derivative in transverse distance has a strict sign away from the centreline. When adjacent passes win on their own lines, their intersection is unique and bisection finds the ridge. The normal's vertical component gives the surface Jacobian. Pass spacing and height checks restrict this construction to complete coverage and unobstructed strips.
* **Globe finishing.** A radial finishing pass puts the ball centre on a sphere of radius `R + r`. On a fixed outward ray the nearest intersection belongs to the centre with the greatest directional cosine. Orthogonal projection, clamped to the travel interval, gives the nearest meridian point. The nearest latitude ring can be selected by angle. For regular, identical radial seats the solver finds the intersection of each cylindrical rim with that scalloped surface. It subtracts the surface that the cylinder covers and adds the seat wall, annulus, drill cylinder and pointed end. The implementation assumes identical, equally spaced seats, separated from one another, with the seat floor below the finishing surface and the blank fully cleared by the tools.
* **Leaning bull-nose mill.** In the frame of a planar curve parameterized by arc length, a stationary tool point at local coordinates `(x,y,z)` moves with velocity `(1 − κy, κx, 0)` where `κ` is signed curvature. Contact occurs where the tool normal is perpendicular to that velocity. Solving the equation on the torus and cylinder gives the moving boundary. The two terminal positions supply the remaining exposed surfaces. Applying the divergence theorem to `(0,0,z)` gives the cut volume because the original top plane has zero flux. This operation assumes a simple, regular channel, shallow enough to leave its floor and ends inside the block. The local curvature checks do not prove global injectivity.
* **Upright mill on a looping cubic.** For a planar curve `C`, the point `C(t) + ρN` remains closest to `C(t)` until another curve point is equally close. For the competitor `C(t+w)`, write the chord as `w(A + wB + w²D)`. The first equidistant radius minimizes `|A + wB + w²D|² / (2 N·(B+wD))` over positive denominators. Calling this ratio `Q/L`, the numerator of its derivative has derivative `Q″L`. Splitting at the roots of the quadratic `Q″` brackets all isolated minima. The cutter integrates each ray only to its nearest-point limit or to the tool radius, whichever is smaller. The signed area density in normal coordinates is `1 − κρ` per unit arc length. This removes both double-counting at the crossing and offset folds at tight turns. The solver requires both terminal semicircles to be exposed. Its display mesh uses a separate chordal distance field and splits triangles at the vertical wall.
* **Wheel on a spline.** The torus is expressed in the tangent, left-normal and vertical directions of the moving frame. Write θ for the angle from vertically down towards the tangent in the wheel plane, ψ for the tube angle towards the left normal, R for the major radius and κ for signed curvature. The normal component of the rigid velocity factors as `sin(θ)(cos(ψ) + κR sin(ψ))`. The bottom contact, two side sheets and the two terminal frames give candidate boundaries. The solver rejects local maxima of distance and searches for intervening cutter positions that hide a patch. It tessellates the cavity independently on a tetrahedral grid. Closely spaced competing extrema can evade the sampled visibility search. Straight paths with coincident side sheets are outside this operation.

These arguments describe the geometric reductions. Floating-point roots, numerical quadrature, finite-difference surface derivatives and mesh resolution still introduce error. The sampled guards and the mesh volume check are not certified error bounds.

## Focused checks

Run `blood test --engine vm machining_tests.blood` and `blood test --engine vm machining_wtest.blood` for the circular-section integral, sphere contacts, moving-frame tangency and a parabolic nearest-point limit, plus stationarity of wheel contacts. The following checks use the upstream BRep Bench STL reader and grader on the native export. “Built” is the verdict for an unsettled model, with no accepted measurement target.

| Case | Verdict | Triangles | Unmatched edges | Degenerates |
| --- | --- | ---: | ---: | ---: |
| `cnc/ball-end-surface-raster` | Pass | 67,784 | 0 | 0 |
| `cnc/five-axis-dome` | Pass | 61,776 | 0 | 0 |
| `swept/bull-nose-carried-along-a-spline` | Pass | 23,584 | 0 | 0 |
| `swept/bull-nose-along-a-looping-spline` | Built | 49,352 | 0 | 0 |
| `swept/ring-carried-along-a-spline` | Built | 142,106 | 0 | 0 |

An independent check of the looping cubic sampled the path at 2,048 chords. At each of 192 quadrature nodes through the cutter's bottom round, Shapely 2.1.2 buffered that line by the local tool radius. The resulting planar areas and boundary lengths give a separate evaluation of volume and area. The differences were below 0.00009 mm³ and 0.00047 mm² respectively. These are numerical comparisons against another approximation.

Reproduce the independent check from Garnet's root in a Linux or WSL shell with Python, NumPy and Shapely 2 installed. Use a fresh output directory.

```sh
work=$(mktemp -d)
bin/garnet-linux-x86_64 --bench swept/bull-nose-along-a-looping-spline \
  "$work/groove.stl" "$work/groove.step" > "$work/groove.json"
python3 tools/check_loop_offsets.py "$work/groove.json"
```

On the wheel, increasing the visibility sampling from 192 to 256 centreline intervals and refining both contact quadratures changed volume by 0.00016 mm³ and area by 0.077 mm². Neither unsettled example has an externally accepted target.

The case inputs are the [BRep Bench](https://github.com/bmander/brep-bench/tree/b4b2c7d/cases) descriptions. See [the benchmark guide](native-bench.md) for the runner and [the licence](BRep-Bench-MIT.txt) for upstream terms.

