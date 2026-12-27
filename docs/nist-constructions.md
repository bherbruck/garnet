# NIST reconstruction notes

These constructions use the public-domain [NIST MBE PMI Combined Test Cases](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0). The annotated drawings and AP203 dimensions come from the [NIST CTC Definitions archive](https://www.nist.gov/document/nist-ctc-test-case-definitions). We also consulted the official AP242 dimensions for the revised housing and mating plate. BRep Bench permits offline dimensional measurements for reference shapes. No STEP faces, triangles, entity lists or mass properties are embedded. The native constructors do not open any files.

## CTC-01

Drawing `nist_ctc_01_asme1_rd.pdf` establishes the shape and GD&T. The isometric view leaves some dimensions unstated. We measured nominal feature sizes, positions and recess depths in the accompanying NIST definition `nist_ctc_01_asme1_rd.stp`. The model follows the drawing without the lettering recess on the separate AP203 release.

All dimensions below are in mm. The web is 50 thick and spans x ±400. Its central waist reaches y ±125. Each lug extends another 50 downward and has a 35 diameter through hole centered on x ±325, y ±175. Their 10 radius root rounds meet on a diagonal plane and run out on the 25 radius waist walls. Garnet evaluates that cylinder intersection directly and uses a piecewise polynomial spline for the trim.

The two front drills start at y −125, x ±30 and z −25. Each has 20 diameter, a 45 cylindrical depth and a 118 degree point. The other web bores are 25 diameter at x ±160, y ±45. The left obround has 20 radius ends spaced 80 apart. The right rectangular opening measures 100 by 50 with 10 radius corners. The hexagon has 100 across the flats, a 5 root radius and a 5 by 45 degree chamfer.

The source is in `ctc_plate.blood` with shared milling operations in `ctc_tools.blood`.

## CTC-02

The [NIST PMI STEP release](https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip) supplies the three views in `nist_ctc_02_asme1_rc.pdf`. They specify that untoleranced basic dimensions come from the model. For this casting we measured the nominal features of the matching `nist_ctc_02_asme1_ap242-e2.stp` offline. The AP203 release has a different inner hatch radius and an additional inscription. These measurements follow the AP242 revision. Dimensions below are in mm.

* The rim sits at z 0. In plan the housing steps from half-width 250 to 175 between y 400 and 530. Its length is 780. The walls have 2 degrees of draft and a normal thickness of 40. Both floor and wall rounds have radius 25. The 30 mounting holes use a 5.05 drill radius and a 30 cylindrical depth. The locating pair has radius 6 and depth 25.
* The end pads lie at y −40 and 820, centered at z −140. The outer profile has radius 100. The side bearings at x ±265 center on y 200 and z −185. They have an elliptical profile with semiaxes 120 and 90. All four pads have 3 degrees of normal draft and a 10 radius root blend. The side counterbores step from radius 50 to 26 and then 57.5. The end bores use radii 60, 20, 37.5 and 57.5.
* The mounting feet end at z 40. The soles incline by 5 degrees. Their 3 degree side draft combines with a 10 degree sweep in plan. The rounds have radius 10 with radius 6 at the inside step. The six bolts use 22 diameter holes and 60 diameter spot faces at z −41.
* The lower hatch projects 30 from the underside at z −330. Its perimeter uses 3 degrees of draft and a 10 radius blend. The opening uses an 8 radius floor blend. The seal groove is 8 wide and 8 deep. The access port joins a 70 by 180 rounded rectangle to a concentric circle of radius 60. The 22 hatch drills have radius 4.19 and cylindrical depth 25.

The reconstruction uses signed offsets of the supporting planes. Where three convex rounds meet, the intersection of those offsets is a sphere center. At reentrant corners the center of the moving cutter follows the intersection of an offset plane with an offset cylinder. The bearing pads use the same contact calculation with an offset drafted profile. Circular and elliptic trims use circles and rational quadratics. General contacts are approximated with degree-eight polynomial spans. The inner hatch corner has a tapered runout. Here a quadratic shift of the arc center along the angle bisector keeps both side contacts on their cylindrical blends and ends at a common floor point.

The closed solid has 1,011 faces. Garnet splits the bores and running blends into independently trimmed patches. The implementation is split between `ctc_casting.blood`, `ctc_bearings.blood`, `ctc_mounts.blood` and `ctc_hatch.blood`.

### Rolling-contact construction

The mount solver uses unit plane normals $a,b,c$ with offsets $d_a,d_b,d_c$. A signed radius $r$ distinguishes a convex supporting round from a concave one. For any unit radial vector $n$ swept from $a$ toward $b$ the solver chooses $P$ by solving three linear equations.

$a\cdot P=d_a-r,\quad b\cdot P=d_b-r,\quad c\cdot P=d_c+r-2r(c\cdot n).$

The contact on the supporting cylinder is $P+rn$. The new rolling center $W=P+2rn$ has $c\cdot W=d_c+r$, so the contact $W-rc$ lies on the third plane. Both contacts are exactly $|r|$ from $W$. At the first contact the cylinder and rolling sphere have parallel normals because their centers and contact are collinear. At the other contact the sphere normal is parallel to $c$. As $n$ varies, $P$ travels along the cylinder axis and $n\cdot n'=0$, hence $W'$ is perpendicular to both $n$ and $c$. Every intermediate direction in their span therefore gives a point of the rolling envelope. This establishes tangency for the analytic model. Floating-point evaluation and STEP spline interpolation remain numerical approximations.

## CTC-04

The drawing `nist_ctc_04_asme1_rd.pdf` shows the plate, pockets, drill layouts and tilted mounting pads. Measurements for the stock and milled contours came from the accompanying AP203 dimensions. The [NIST PMI STEP release](https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip) includes `nist_ctc_04_asme1_ap242-e1.stp`. We checked the drilled diameters in that revision separately. It specifies 6.65 and 10.2, where the earlier AP203 definition uses 6.647 and 10.106. The newer part omits the engraving. All values here are in mm.

* The 500 by 780 envelope has a 30 thick flange with radius 25 corners. The two blind locating holes use a 6.05 drill radius. The pattern of 30 through holes has a 7 radius, widening at 45 degrees to 10 over the last 3.
* The large top pockets reach z 14.189. The lower tray extends to z −40 and uses 13 corner and 5 edge radii. Its side pockets have 5 by 45 degree entry chamfers and 5 floor fillets. A 50 wide open slot runs to y 205 and ends in a half-circle.
* The two journal saddles are 80 by 150, with 4 radius corners and 4 radius root blends. Their slots end in a 12.5 radius barrel. Three drills per land are 25 deep before the tip. A 10 diameter cross hole enters from each side.
* The paired pads center on x ±95, end in radius 30 semicircles, and incline by 22 degrees. Stations measured on the tilted plane are 0, 30, 65 and 95. The two middle holes use 20 diameter counterbores and 12 diameter drills. All blind drill points have a 118 degree included angle.

The signed-radius contour operation in `ctc_fixture.blood` solves common tangents analytically. Offsets to either end form circular rims and full quarter rounds. Where the corner radius equals the floor radius, a spherical patch joins a single floor point to the wall arc. The intersections with the inclined plane use rational quadratic quarter ellipses.

## CTC-05

For this part the public NIST drawing and dimensional model are `nist_ctc_05_asme1_rd.pdf` and `nist_ctc_05_asme1_rd.stp`. Dimensions below are in inches. We read the feature dimensions and the engraving's planar sketch from the separate NIST definition. Garnet reconstructs the part in inches, declaring a 25.4 mm conversion factor in STEP.

* The flange is 1 thick with radius 11 and flats at x ±10.375. A blind recess of radius 5 is 4 deep with a 0.375 bevel. Ten holes have radius 0.375 and a 0.75 radius counterbore 0.5 deep.
* The two ribs have a crown of radius 8 centered at z −5.75, flattened at 2.15. The 1.5 wide open slots are milled down to 1.8. Two drills of radius 0.15625 in each slot reach 1.2 before the point.
* The hub has radius 6 with a 0.25 bevel. The fillets have radius 0.25. At each rib the rolling center follows the intersection of two offset cylinders of radii 6.25 and 8.25. Garnet solves the limiting parameters by bisection against the adjacent surfaces. It interpolates the contact curves and rolling surface with degree-eight polynomial splines.
* The upright has a radius 5 back wall, a 2 thick crosspiece inclined 12.5 degrees, and half widths 2.5 and 3.5. Three holes per side have radius 0.21095 and a 1.2 cylindrical land before the 118 degree point. The turned pin of radius 1.25 ends at height 19.
* The NIST emblem is engraved 0.08 deep on the right cheek. Two pockets use a shared line and circular arc cutter path routine. The outer and inner returns of the upper S exceed a half turn, so each has two arcs.

The implementation is in `ctc_shaft.blood`. The inscription is part of the published test geometry. Its presence does not imply NIST endorsement.

