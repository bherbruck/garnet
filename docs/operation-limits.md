# What the native results cover

[Run summary](benchmarks.md) · [Feature histories](feature-history.md) · [Case browser](scoreboard.html)

A passing grade applies to one recipe, the public inputs and the checks the harness invokes. The reports do not establish unrestricted modeling, Parasolid parity or performance on other machines. A turn, a section or a composition of simpler operations can produce a target solid even when there is no general feature operator for it. The native case report identifies alternate constructions.

## Curvature-continuous setbacks

The equal-radius G2 box corner uses a [convex field](g2-convexity.md) with coefficient 2 and exponent 4. The former local radius increase has been removed. The exact field preserves the specified axial profiles beyond the setback. At setback/radius ratios below about 1.396 the additional term does not guarantee extra retreat of the flat face. These equations do not establish a general solution for arbitrary adjacent trimmed faces.

The [corner audit](verify-corner.json) checks 20 native meshes for oriented edge pairing, vertex uniqueness and topology. It samples support planes, surface residuals, normals and principal curvatures at the joins. Run `python3 tools/verify_corner.py` under Linux with NumPy installed. The sampled tests provide separate evidence from the benchmark grade. The proof concerns the continuous mathematical field.

![The corrected G2 setback in the history viewer](g2-setback.png)

## Editing a housing

The four [housing programs](feature-history.md#housing-histories) keep the base, cutting tools, unions and differences in build order. Each intermediate solid has independently replayed measures. The [preview audit](housing-previews.json) lists triangle count, edge pairing and the volume difference between the approximation and the kernel measure at each step. To regenerate the previews in Linux or WSL, run `python3 -B tools/housing_previews.py` in the Garnet directory, then `python3 -B tools/scoreboard.py`.

* The enclosure is an open shell with mounting posts, blind bores and a wall opening. The pocket must have a flat floor. A post must touch the floor, fit inside the pocket and stay clear of the other posts. A blind hole must fit inside one post. A port must cross one straight segment on each wall and clear both ends of each segment. These conditions let the solver add or subtract signed mass properties exactly. The footprint lost on the floor is replaced by an equal cap, leaving the barrel as the net increase in area.
* A root round on a multi-loop extrusion shortens both linear incident edges by the tangent setback. For unit directions u and v, the setback is the radius times the magnitude of their cross product divided by one plus their dot product. The signed angle controls which side receives the center. Both setbacks must fit, and a new arc preserves the endpoints of every unrelated trim.
* The pillow block carries a radial grease port through a concentric bearing wall. At offset x from the bore center, the cut depth equals the difference of the two circular chord heights. Integrating the resulting rectangles over the drill disk gives signed volume, centroid and second moments. The substitution x = x₀ + a sin θ removes the endpoint singularity from the disk width. Four panels of 16-point Gauss quadrature approximate the integral. The analytical classifier uses the original arch and the cutting cylinder. The preview can decline an edited circular seam through the port opening.
* The motor mount uses a rounded section, transverse bores and a compound slot tool. The grouped cut uses the identity A ∖ (B ∪ C) = (A ∖ B) ∖ C. The solver checks the tool limits and disjointness before applying separate mass deductions. For display, two disjoint extrusions can use their native meshes in one view if their sketch bounds are strictly separated and the summed volume agrees with the union.
* The gearbox preserves the grouping of additions on different walls and subsequent cuts. Its display samples a field. Narrow channels and sharp creases can look different from the analytical model.

The viewer shares exactly coincident coordinates for display. Zooming a saved preview enlarges its existing facets. The primary studio has its own refinement controls. The shape engine may support queries and further edits even where the STEP writer does not support a final composite.

## Contacts and drafts

A truncated cone is the convex hull of its cap disks. The containment check encloses each cap in a ball of the same radius and bounds that ball against the cylinder's axial interval and radial extent. Convexity then guarantees containment of every intermediate section. A zero-radius endpoint can touch the cylinder. The test is sufficient and conservative. A failed bound calls for another solver.

For drafted bores, the integration domain changes wherever a clipping plane crosses an endpoint of a surface ruling. Splitting there prevents a narrow exposed strip from falling between all quadrature samples. The resulting integral is numerical. The [chain notes](chain-integrals.md) give the other approximation limits.

## Exchange and motions

[Helical solids](helical-solids.md) lists the four STEP CSG checks. Open Cascade verified all 12 operands and agreed on 2,048 membership probes with recursive Boolean evaluation. Directly fusing the coincident M8 crest in Open Cascade yielded an invalid result. Applications must support the actual CSG entities and coincident trims to evaluate those files reliably.

[NIST constructions](nist-constructions.md) describes reconstruction from measured dimensions. [Benchy survey](boat-survey.md) explains how supports, measured rails and two-sided orientation samples guide the reconstruction. These models depend on detailed source measurements. The reference topology and triangles are not substituted for the reconstructed faces.

[Native sweeps](native-sweeps.md) documents advanced STEP output and a tumbling-cube reader discrepancy. Some unsettled motions remain field models. In particular, the ring-motion solver brackets local minima of distance to the moving centerline and refines their roll parameters. Opposing rolls have independent minima before applying a Boolean sign rule. The crossed examples use 0.044 mm spacing and the full turn uses 0.042 mm. Thin regions, contact components and topology can vary with resolution. A closed mesh does not certify the continuous boundary or certify that every component was resolved. The tapered thread and moving Benchy also use measured meshes. These ungraded constructions are excluded from the settled percentage.

The [curved study](curved-validation.md) includes difficult randomized profile combinations and failures outside the two public suites. The separate Open Cascade companion is excluded from native totals.

