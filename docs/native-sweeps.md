# Native forming, sweeps and free-form intersections

Garnet constructs these shapes directly in Blood. The APIs below are in `garnet.revolution`. They write millimetre STEP solids with shared edge curves. They are independent of the optional Open CASCADE bridge. The local assessment uses a separate STEP reader and mass integrator, and selected round trips were also checked with Open CASCADE.

## Bend a sheet

`FoldedSheet.new()` creates a formed-state builder. Each straight panel has a right-handed orthonormal `AxisMap`, thickness and local XY outline. A `SheetVertex` describes the segment from that vertex to the next. The last vertex connects to the first. Positive `arc` runs counterclockwise about `center`, negative clockwise and zero means a line. Orient outer loops counterclockwise and holes clockwise when viewed along the positive panel normal toward the sheet. The material extends along local positive z.

A straight segment with `join` set omits its thickness wall. Add the adjoining panel or bend along that edge. `bend` takes two points on the bend axis, two outward radial directions from the axis toward the panel tangency points, the inside radius and the thickness. It uses the smaller included angle and builds the inner and outer circular surfaces. `step()` consumes the builder and checks that every trim edge has two opposed uses.

```blood
let sheet=FoldedSheet.new()
let x=V{x:1.0}
let y=V{y:1.0}
let z=V{z:1.0}
let foot=AxisMap{o:V{},x,y,z}
let upright=AxisMap{o:V{x:10.0},x:y,y:z,z:x}
let a:Vec<SheetVertex>=[
    SheetVertex{p:V{}}, SheetVertex{p:V{x:8.0},join:true},
    SheetVertex{p:V{x:8.0,y:10.0}}, SheetVertex{p:V{y:10.0}}
]
let b:Vec<SheetVertex>=[
    SheetVertex{p:V{y:3.0},join:true}, SheetVertex{p:V{x:10.0,y:3.0}},
    SheetVertex{p:V{x:10.0,y:8.0}}, SheetVertex{p:V{y:8.0}}
]
sheet.panel(foot,1.0,a,[])?
sheet.bend(V{x:8.0,z:3.0},V{x:8.0,y:10.0,z:3.0},V{z:-1.0},x,2.0,1.0)?
sheet.panel(upright,1.0,b,[])?
let step=sheet.step()?
```

The caller supplies panel dimensions and tangent boundaries in the final frame. Bend allowance, flat-pattern development, springback and collision detection remain separate tasks. Supply one connected nonintersecting shell and avoid duplicate edges. Paired edges alone do not prove global solid validity.

The examples in [bench_enclosure.blood](../src/revolution/bench/bench_enclosure.blood) use one design with two dimension sets and different front/rear recess details. Design dimensions were measured on the [Aetheris metric enclosure](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/cases/integration/ctc-03-metric-enclosure.md) and the [NIST CTC 03 reference](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/cases/integration/nist-ctc-03.md). The deck, opposed webs, two mounting feet, side panels and service tab are pierced, then connected with seven bends. Both enclosures are generated from dimensions. No reference file is required at runtime.

## Screw motion

`screw_cut(tool, position)` sweeps a radial cutter completely across a round bar. `ThreadTool` uses distances in millimetres, a positive lead in millimetres per full turn, and a right-handed screw. Pass `.None` for a bar on the z axis. The optional `AxisMap` is a rigid placement. The angle of a point on the cutter after carrying it to the plane z = 0 is

\[
\phi=\operatorname{atan2}(y,x)-(z+z_0)/k, \qquad k=\mathrm{lead}/(2\pi).
\]

A further rotation by \(Z/k\) gives the section at height \(Z\). On a regular cutter surface with normal \(n\), the characteristic satisfies \(n\cdot(-y,x,k)=0\). This follows by differentiating the screw map with respect to its angle. On a sharp edge the limiting contact can instead lie between the incident normals. The evaluator splits the contact trace when its generator changes. The drum uses the end face, the rim and the cylindrical side in sequence.

```blood
let square=ThreadTool{
    kind:"square",root:4.0,outer:5.0,half:1.0,
    reach:1.5,lead:6.0,height:20.0
}
let step=screw_cut(square,.None)?
```

For this tool the limiting side point at radius \(r\) is on the flat tip while \(\sqrt{r^2-\mathrm{root}^2}\le\mathrm{reach}\). Farther out it is on the longitudinal edge. The limiting phase gives the flank and its mirror. The remaining arc of the stock closes the section. For a sufficiently fine square thread the two neighboring cuts meet before the stock radius and define the sharp crest.

Other supported tool kinds are `cone`, `drum`, `slot`, `ball`, `torus`, `spheroid`, `wheel` and `spline`. See [the cutter definitions](../src/revolution/bench/bench_thread.blood) for complete inputs. These solvers assume symmetric cutters and the stated sequence of active contact branches. They do not certify arbitrary combinations of dimensions, multiple active branches, undercuts or changes in topology. The spline tool uses the five relevant control points of a two-span uniform cubic section. The stopped cut and growing lead examples use separate sweep maps.

## Continuous compound rotations

The [tumbling sweep solver](../src/revolution/tumble/tumble.blood) implements the cube and three torus motions in the `swept` family. To reproduce individual shapes, call the Garnet executable with `--bench` and the case name, followed by an unused STL path and the STEP destination.

```sh
./garnet --bench swept/tumbling-cube unused.stl cube.step
./garnet --bench swept/tumbling-torus-half-turn unused.stl half.step
./garnet --bench swept/tumbling-torus-thin unused.stl thin.step
./garnet --bench swept/tumbling-torus-crossed-forward unused.stl crossed.step
```

The [cube construction](../src/revolution/tumble/tumble_cube.blood) uses the moving edges as ruled surfaces. Where the relative velocity is tangent to a cube face, the contact line on that face sweeps another patch. To trim these patches, consider two generating lines \(a+\lambda x\) and \(b+\mu y\) at different roll angles. Their intersection requires \((b-a)\cdot(x\times y)=0\). The solver continues the root in the roll difference, recovers both line parameters, and checks that the resulting points coincide in space. This also handles a crease where one edge strip intersects itself. Plane trims close the sweep at its first and last poses.

The cube passed the upstream STEP grade. A separate import into Open CASCADE produced a valid solid and measured about 2.5 parts per million more volume and area than the upstream reader. The largest imported edge tolerance was about 0.0000124 mm. Treat the upstream result as specific to that reader.

For the [tori](../src/revolution/tumble/tumble_math.blood), the swept solid consists of points within the tube radius of the moving center circle. At an interior roll, a closest point on that circle has displacement perpendicular to both the circle tangent and its velocity. These two conditions give the two candidate contact normals wherever the projected velocity is nonzero. The solver removes hidden sheets at double contacts. In local torus coordinates \(p(t)\) relative to the torus center, the unit-major-radius implicit polynomial is

\[
F(t)=(\|p(t)\|^2-1-r^2)^2+4p_z(t)^2-4r^2 .
\]

A contact at \(t\) has \(F(t)=F'(t)=0\). To find another at \(t+d\), the solver sets two integrals to zero. Integration by parts gives

\[
\frac{F(t+d)}{d^2}=\int_0^1(1-s)F''(t+sd)\,ds,\qquad
\frac{F'(t+d)-2F(t+d)/d}{d^2}=\int_0^1s(1-s)F'''(t+sd)\,ds .
\]

The right sides have finite limits even at \(d=0\), where the contact pair coalesces. The implementation evaluates them using Gaussian quadrature and traces the roots by Newton iteration. The [crossed-forward solver](../src/revolution/tumble/tumble_cross.blood) also locates the isolated zero of projected velocity. It uses directional limits there, joining the two sheets along a shared arc instead of dividing by zero.

These constructions solve the continuous motions with numerical surface interpolation. The active contact sequences, root brackets, and placements of patch boundaries are specific to these four motions. The identities explain the contact calculation but do not prove global coverage or certify the interpolation tolerance for other motions.

## Tumbling cube readback

[The two reader reports](cube-readback.json) describe the same STEP export. Open Cascade 8.0.1.1 read one valid outward solid with 24 faces. Its volume was 11.0993452442 mm³ and area was 35.1653667743 mm². The harness mass reader measured 11.0993192841 mm³ and 35.1652821892 mm². The differences were about 2.34 and 2.41 parts per million respectively. The harness accepted the overall values, while its additional surface breakdown reported a trim issue on face #1238. Treat this as an unresolved interchange discrepancy.

### Unsettled compound rotations

The [nearly perpendicular motion](../src/revolution/tumble/tumble_near.blood) returns to its starting wire plane after one full observer turn. The center circles at the two ends are offset within the plane. The solver joins both moving sheets to the visible portions of the stationary end tori. It continues each long intersection in roll near the ends and in azimuth elsewhere. Two short seams join the end caps to each other and the moving sheets to each other. The closed inner shell is reversed inside an ISO 10303 `BREP_WITH_VOIDS` solid. Both tube radii use the same construction.

In the [original wide-tube motion](../src/revolution/tumble/tumble_wide.blood), most of the inward offset lies inside the union. Two patches remain near the starting and stopping poses. The solver follows their intersections with the corresponding stationary tori. At zero roll difference the equation for the seam endpoint reduces to the vanishing second derivative of the torus polynomial.

```sh
./garnet --bench swept/tumbling-torus unused.stl wide.step
./garnet --bench swept/tumbling-torus-near-orthogonal unused.stl near.step
./garnet --bench swept/tumbling-torus-near-orthogonal-thick unused.stl thick.step
```

These three instances are unsettled in the upstream case set. The independent STEP readers measured the generated solids and checked their topology. Their agreement checks how the exported geometry is interpreted. It does not settle the cases or establish a globally certified error bound.

## Hypoid tooth-space generation

The [pinion cutter](../src/revolution/hypoid/hypoid_math.blood) turns about the line through \((0,12,0)\) parallel to \(x\), then about \(z\) by \(7/15\) of that roll. The tooth starts at azimuth \(\arcsin(24/(75-5\sqrt5))\). The blank and the cutter dimensions come from the [case description](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/cases/swept/hypoid-gear-cut-by-its-pinion.md).

At each roll, the relative velocity of a point on the cutter is affine in its coordinates. Setting its component normal to a flank to zero selects a line on that plane. Each finite edge is also a line. Intersecting either line with the blank station \(S=(2\rho+z)/\sqrt5\) reduces to a quadratic. This gives a candidate boundary curve at fixed \(S\).

To decide where to change curves, the [event solver](../src/revolution/hypoid/hypoid_events.blood) follows contacts at different roll angles. Let \(F(t)\) be the signed distance up to scale of the first contact point from a moving flank. It already satisfies \(F(t)=0\). A second, tangential contact at \(t+d\) requires both \(F(t+d)=0\) and \(F'(t+d)=0\). The solver eliminates the zero-gap root by continuing in the two residuals

\[
\frac{F(t+d)}{d},\qquad
\frac{F'(t+d)-F(t+d)/d}{d}.
\]

Their limits are \(F'(t)\) and \(F''(t)/2\). At a finite stop the equation for the end plane takes the place of tangency. The [section builder](../src/revolution/hypoid/hypoid_profile.blood) uses 13 changes of contact sequence across the blank, including the short return of the back edge at the far end. The [solid builder](../src/revolution/hypoid/hypoid.blood) checks section closure before sharing patch boundaries and trimming the terminal faces. The branch selection and root brackets are specific to the stated blank, tool and motion.

Run `./garnet --bench swept/hypoid-gear-cut-by-its-pinion unused.stl hypoid.step` to export the tooth space cut into the full blank.

## Surface accuracy and checks

[The tensor patch writer](../src/revolution/screw/screw_patch.blood) interpolates smooth contact maps in a degree-ten Bernstein basis on each span. Shared edges refer to the same STEP curve with opposite orientations. Native plane, circle, cylindrical, conical and rational surfaces are also used where supplied by the construction. The polynomial maps approximate transcendental motion. Span counts are chosen for the supported input ranges. There is no universal geometric error certificate for other sizes or lead ratios.

[The Utah teapot](../src/revolution/bench/bench_teapot.blood) builds Martin Newell's bicubic patches with Frank Crow's bottom from the control points in the [case description](https://github.com/bmander/brep-bench/blob/b4b2c7ddeac51a93896a29ec6d9980aa25549e94/cases/integration/utah-teapot.md). The ring sections retain the specified cubic curves. The solver inverts their monotone height and azimuth maps, brackets the spout and handle contacts on the adjacent patches, and shares interpolated traces between the trimmed surfaces. This technique assumes a single crossing per generator. It is specific to this class of intersecting patches.

Run `blood test --engine vm forming_tests.blood` to exercise the open seam rejection, a folded bracket and the screw contact equation. See [Running Garnet on brep-bench](native-bench.md) for reproduction of the independent measurements and the wider status of the suite. A pass confirms the checks in that harness for the stated instance. Additional topology, tolerance and robustness tests are needed before relying on any new parameter regime.

