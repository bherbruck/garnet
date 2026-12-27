# Native constructive histories

The default session tries a specialized operation first. If that cannot handle the geometry, Garnet can reconstruct an ordered expression from the original operands in the [feature document](feature-history.md). The expression accepts 2 to 64 primitive leaves. A prefix may be an expression and the next tool must be a box, sphere, cylinder, torus or supported cone. A reversed subtraction keeps tool minus prefix. Unknown or unsupported shapes can still fail.

## Why the surface sign works

Choose a point away from trim intersections on one operand. Move from just outside to just inside its surface. Membership in every other primitive stays constant. On this neighborhood the Boolean history is a map of one bit. There are four such maps, namely the two constants, identity and negation. The difference between its values at 1 and 0 is respectively zero, zero, one and minus one. This difference selects exactly the exposed surface, reversing orientation for a cavity.

The difference for a composition is the product of the differences. For any maps f and g of one bit, if f is constant the result is immediate. Otherwise f either preserves the ordered pair (0, 1) or reverses it. In the first case the difference is that of g. In the second it is its negative. Induction gives the rule for arbitrary history length. [The exact checker](../tools/verify_chain.py) enumerates the local cases, including both subtraction orders, all possible prefixes and all suffixes. The proof assumes distinct surfaces except on sets of area zero. Coincident sheets require a separate incidence rule.

## Volume, centroid and inertia

Let x be the position relative to a nearby reference point, n the outward unit normal, and P a homogeneous monomial of degree k. The product rule gives div(xP) = 3P + x · grad(P) = (3+k)P. By the divergence theorem, the integral of P over a bounded solid with a piecewise smooth boundary equals the surface integral of P(x)(x · n)/(3+k). The three denominators are 3 for volume, 4 for first moments and 5 for second moments. Translation to the centroid gives the central second moment matrix Q. Inertia for unit density is trace(Q)I − Q.

The [Blood integrator](../src/chain/chain_body.blood) applies these formulas at quadrature samples. For the equal-weight two-point Gauss rule on the unit interval, nodes (1 ± 1/√3)/2 integrate each polynomial of degree at most three exactly. Translation and scaling preserve this result on any subinterval. A periodic grid integrates the low Fourier modes of a complete circle exactly in real arithmetic. Trim indicators introduce discontinuities and binary64 rounds each operation. The proof establishes the identities and leaves the global numerical error unbounded. Small features, thin walls and nearly tangent intersections need independent checks.

## Integration choices

[Projected bounds](../src/chain/chain_prune.blood) can prove that a tool contains no point on a given sheet. Its membership there is the constant false. Union and forward subtraction by that tool preserve the prefix. Intersection and reversed subtraction erase it. A later union can still restore occupied material. This shortcut applies locally to one sheet.

Small [box and cylinder chains](../src/chain/chain_ruling.blood) split each straight generator at its boundary events and integrate across the remaining dimension adaptively. [Sphere and torus pairs](../src/chain/chain_annulus.blood) use clipped angular intervals with meridional tangency cuts. Other histories sample analytic surfaces directly. Passing Boolean conservation checks can establish consistency even when the individual trim integrals are approximate.

A full [revolved sleeve](../src/chain/chain_sleeve.blood) can retain circular cavities as toroidal subtraction tools. A through bore extends beyond both ends to avoid duplicate cap surfaces. For inner radius a and outer radius b, sampling ρ² = a² + v(b² − a²) gives ρ dρ = (b² − a²) dv / 2. Sampling this parameter integrates the annular domain without stepping across the central opening.

## Exchange and display

STEP stores a CSG tree of explicit manifold solids and Boolean operators. Some CAD applications read individual operands without evaluating that tree. The preview extracts an isosurface on a finite grid. Its triangle count and chosen pitch do not certify a global chord error. Ray queries instead integrate the boundary events on the original surfaces. A section uses numerical chord integration. [Separation from a primitive](../src/chain/chain_distance.blood) searches progressively smaller spatial cells. It keeps up to 256 candidates at each level. A finite answer has a witness, but pruning the candidate list can miss a better one. Arbitrary imported surfaces remain incomplete.

Run `python3 -B tools/verify_chain.py` from the Garnet directory to reproduce the algebra check. This verifies the formulas independently. It does not formally verify their compiled implementation.
