# Transition surfaces and continuity

A transition joins two closed profiles with an inlet, a changing middle section and an outlet. The straight sections keep their respective profiles. The middle interpolates **corresponding points** on the profiles. Choosing which points correspond is a geometric design decision. In particular, changing the starting span of just one loop can introduce twist.

For smooth, aligned organic profiles, the construction below gives a regular wall with geometric curvature continuity in both directions. For arbitrary paired spans, the axial joins still have the same continuity wherever the wall is regular. An angular join can be sharp. The planar end caps meet the wall along rims and are outside the smoothness claim.

## Check a resolved plan

From PowerShell in the project root, resolve the example with the WSL build. Then run the independent checker with Python 3 and NumPy.

```sh
wsl.exe --exec ./bin/garnet-linux-x86_64 --resolve examples/profiles/bloom.json plan.json
python tools/check_transition.py plan.json
```

The checker reads the resolved control net. For each of three consecutive rings there are `N` patches in counterclockwise order, with `N >= 2`. Each patch has six axial rows of angular controls, each with one more pole than the angular degree. Each control stores Cartesian `x`, `y`, `z` in millimetres and a separate positive weight `w`.

The JSON report gives the largest discrepancies at 257 samples per seam, including both endpoints. The checker visits all `2N` axial joins and all `3N` angular joins, including the last-to-first wrap. It also checks regularity on a 33 by 33 grid per patch. A failed check returns a nonzero exit status.

| Metric | What the checker compares | Default tolerance |
| --- | --- | --- |
| Position | Euclidean distance in mm | `1e-10 L` |
| Unit normal | Distance between oriented unit vectors | `1e-9` |
| Normal curvature | Largest discrepancy over unit tangent directions, in inverse mm | `1e-7 / L` |

Here `L` is the diagonal of the Cartesian control bounds in mm. The checker differentiates the homogeneous Bézier polynomial analytically, then applies the quotient rule. It expresses the second fundamental form in world coordinates using the dual tangent basis. On a shared tangent plane the largest absolute eigenvalue of the difference gives the maximum normal curvature mismatch, including mixed directions.

For profiles with intentional angular creases or curvature jumps use `python tools/check_transition.py plan.json --corners`. In this mode every angular join must still meet the position tolerance. The checker reports the angular normal and curvature jumps without using them to decide the result. All three axial criteria remain mandatory. These numerical samples can reveal a construction error but cannot exclude a singularity, gap or intersection between samples.

## Why the blend is pointwise

Let `u` traverse a pair of corresponding planar spans with rational representations `A = P / p` and `B = Q / q`. The numerators are vectors. Positive Bézier weights keep the denominators positive. With the common denominator `D = p q`, the numerators become `P q` and `Q p`. The product degree is at most the sum of the two span degrees. Garnet uses the largest sum across paired spans, with a minimum of ten. Degree elevation multiplies the homogeneous coordinates by a Bernstein representation of the constant one, preserving the represented functions. A quadratic conic paired with a degree-ten organic span gives degree twelve. Two organic spans give degree twenty, even when their original denominators coincide.

For local axial parameter `v` between zero and one, assign the first three rows to A and the last three to B, using the same angular weights in every row. Let `h > 0` be the interval length. Row `j` has height `z0 + j h / 5`. Summing the last three quintic Bernstein basis functions gives

```text
s(v) = 10v³ − 15v⁴ + 6v⁵
F(u,v) = ((1 − s(v)) A(u) + s(v) B(u), z0 + h v).
```

The common denominator factors out because the axial basis sums to one. This proves the exact pointwise formula in real arithmetic. Blending rows with unrelated weights would change the interpolation fraction. Arithmetic on stored floating-point coefficients introduces rounding.

## Axial joins

The derivatives `s′ = 30v²(1 − v)²` and `s″ = 60v(1 − v)(1 − 2v)` vanish at both ends. Also `s(0) = 0` and `s(1) = 1`. In physical height coordinates the planar first and second axial derivatives contain factors `s′ / h` and `s″ / h²`. The mixed derivative contains `s′ / h`. All vanish at each join, just as on the adjoining straight section. The pure angular derivatives agree because the corresponding end profile agrees as a function of `u`.

Consequently both sides have matching derivatives through order two in a common height coordinate, even for unequal interval lengths. This implies G2 at regular points. At a sharp angular edge the argument applies to each incident side separately.

## Angular joins and regularity

Matching endpoint positions on both profiles guarantee positional closure of the blend. Matching derivatives through order two in a **common** regular angular parameter suffice for G2. Two smooth curves can have different changes of parameter across their respective span boundaries. Blending such curves at equal local parameters can lose tangent or curvature continuity. A rectangle has sharp corners, and a line meeting a circular fillet tangentially still has a curvature jump.

For a stronger guarantee consider two organic profiles with the same angular correspondence and aligned axes. Each uses

```text
r(θ) = 1 + lobes cos(3θ) + skew sin(2θ) + square cos(4θ)
A(θ) = center + (rx r(θ) cos θ, ry r(θ) sin θ)
rx = length / 2,    ry = width / 2.
```

Zero coefficients include ellipses and, with equal radii, circles. On a rational quadratic unit-circle span write `cos θ = X/W` and `sin θ = Y/W`. The multiple-angle identities express `r` over `W⁴` with numerator degree at most eight. Multiplying by either circle coordinate gives a denominator `W⁵` and degree at most ten for each individual profile. Matching seams and the same rational angular map let both profiles use the same smooth angle across span boundaries, including the periodic wrap.

The circle parameter is regular on each quarter arc. For example, on the first quadrant the angular speed of the standard rational quadratic is `√2 / W`, positive throughout. Rigid rotations preserve this speed.

Suppose each profile has positive radii and satisfies

```text
4 |lobes| + 3 |skew| + 5 |square| < 1.
```

The triangle inequality gives `r − |r′| ≥ 1 − 4 |lobes| − 3 |skew| − 5 |square| > 0`. Fix a height and subtract its interpolated center. The blended planar vector has form `C = (a cos θ, b sin θ)`, where `a` blends the two values of `rx r` and `b` blends the two values of `ry r`. Since `0 ≤ s ≤ 1`, positive radii and the same inequality give `a > |a′|` and `b > |b′|`. Hence

```text
det(C, C′) = a b + (a b′ − b a′) sin θ cos θ
           ≥ a b − (a |b′| + b |a′|) / 2
           > 0.
```

Thus the tangent never vanishes and the polar angle increases strictly. Positive `a` and `b` keep the vector in the same quadrant as the unit circle, so each section winds exactly once and is simple. Distinct heights cannot intersect. The nonzero angular derivative lies in the section plane while the axial derivative has nonzero height component. Their cross product is nonzero, proving regularity of the wall.

This sufficient condition covers different aspect ratios and offsets. It assumes matched angles, positive axial lengths and the stated coefficient bounds. Arbitrary custom loops, twists and mismatched seams require separate checks for vanishing tangents and self-intersections. Even two simple end loops can collapse midway when opposite points are paired.
