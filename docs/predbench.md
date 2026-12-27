# Exact predicate benchmark

The native Blood run returned the expected result for **1,014,712 queries**. Of these, 4,000 are published cases. The remaining 1,010,712 exercise exact transformations, difficult boundaries and the existing micrometre grid. The [machine-readable report](predbench.json) records each group, its query digest, the executable, script and source hashes, and any counterexamples.

## Published fixtures

We used all four files from [GeoRust robust, revision 654f34c](https://github.com/georust/robust/tree/654f34cb8cdb3ae21bf59ef3472f92652942cd74/fixtures). [GeoRust credits](https://github.com/georust/robust/blob/654f34cb8cdb3ae21bf59ef3472f92652942cd74/src/tests.rs#L1-L3) Aleksandar Nanevski, Guy Blelloch and Robert Harper’s [Automatic Generation of Staged Geometric Predicates](https://www.cs.cmu.edu/~blelloch/papers/icfp01.pdf), via Vladimir Agafonkin’s [robust-predicates](https://github.com/mourner/robust-predicates/tree/main/test/fixtures). We selected the repository’s [MIT license](https://github.com/georust/robust/blob/654f34cb8cdb3ae21bf59ef3472f92652942cd74/LICENSE-MIT). The driver downloads the license into the fixture directory and checks all five files by SHA-256. The project distributes the runner and measurements. The source files stay in the local cache.

| Published family | Queries | Wrong signs, Garnet | Wrong signs, ordinary binary64 |
| --- | ---: | ---: | ---: |
| 2D orientation | 1,000 | 0 | 2 |
| 3D orientation | 1,000 | 0 | 4 |
| In-circle | 1,000 | 0 | 38 |
| In-sphere | 1,000 | 0 | 27 |
| Total | 4,000 | 0 | 71 |

The comparison column uses a straightforward Python floating-point determinant after translating the last point to the origin. It illustrates cancellation and rounding in that particular formula. It makes no performance or accuracy claim about GeoRust, Parasolid, or any other kernel. Each published sign was also independently recomputed with exact integers before testing Garnet. The harness preserves the original decimal coordinate tokens for these inputs.

## Additional checks

| Group | Queries | Expected result |
| --- | ---: | --- |
| Power-of-two rescaling | 384,000 | Each published tuple at 96 scales from 2⁻⁹⁰³ to 2⁹⁰². Positive scaling preserves signs. Swapping the first two rows on alternate cases negates them. |
| Boundary perturbations | 65,536 | Collinear, coplanar, cocircular and cospherical input families, either exact or displaced by one adjacent binary64 value. |
| Mixed exponents | 4,096 | Random finite bit patterns plus signed zeros, the smallest subnormal and largest finite magnitudes. |
| Near-line lattice | 262,144 | The first point ranges over 512 × 512 representable positions near (0.5, 0.5). With fixed points (12, 12) and (24, 24), the determinant is 12(y − x). Ordinary binary64 missed 23,528 signs. |
| Integer grid | 262,144 | All triples formed by assigning each of six coordinates one of −500000, −499999, −2, −1, 0, 1, 499999 or 500000. Compare twice the area against the shoelace formula. |
| Integer near-collinearity | 32,768 | Products near 10¹² differing by one, with alternating orientation. |
| Integer domain guards | 24 | Each coordinate just beyond either bound and at both signed 64-bit extremes, expecting rejection. |

The [Python driver](../tools/predbench.py) converts each finite float to its exact integer ratio. It clears denominators, translates the last point to the origin, forms any required squared lengths, and evaluates a smaller integer determinant by fraction-free Bareiss elimination. This reference checks the published, boundary and mixed-exponent families. The other families have direct expected values or known transformation laws. A full run includes 719,776 binary64 sign requests and 294,936 queries to the existing bounded integer predicate.

## Using the native predicates

Each accepted query returns one output line. The [batch reader](../src/robust/predbench_io.blood) accepts decimal coordinates or `bits=N` for the unsigned decimal representation of a binary64 bit pattern, using one space between tokens. The file limit is 16 MiB. Malformed or non-finite inputs reject the entire batch. The integer-only `grid` operation returns signed twice-area in µm² or `out` for coordinates outside the grid.

```sh
printf '%s\n' 'orient2d 0 0 1 0 0 1' 'incircle 1 0 0 1 -1 0 0 -1' > predicates.txt
./bin/garnet-linux-x86_64 --predicates predicates.txt
```

The expected lines are 1 and 0. In Blood, call `garnet.robust.sign(.Orient2d, [0.0, 0.0, 1.0, 0.0, 0.0, 1.0])?`. The four choices are `.Orient2d`, `.Orient3d`, `.Incircle`, and `.Insphere`. Supply the coordinates of each point together, in row order. Orientation uses the determinant of rows (x, y, 1) or (x, y, z, 1). Circle and sphere tests insert squared length before the final 1. Positive defining orientation gives a positive result for an interior point. The sign reverses if two defining points are exchanged. A zero determinant alone does not distinguish a valid boundary point from degenerate defining data.

## Why the fixed storage suffices

[The native implementation](../src/robust/predbench.blood) expands the determinant by columns. For finite binary64, write each coordinate as ±m × 2^(s−1074), where 0 ≤ m < 2⁵³ and 0 ≤ s ≤ 2045. This representation includes subnormals. All monomials of a given determinant share degree d, so the common positive factor 2^(−1074d) has no effect on the sign.

* The degree is at most five. Each mantissa product is less than 2²⁶⁵ and needs at most eleven base-2²⁶ digits. One multiplication column sums at most three pairs of digits and a carry. With B = 2²⁶ and incoming carry below 3B, the sum is below 3B² and the next carry is below 3B. A 64-bit unsigned intermediate suffices.
* A term starts at bin floor(Σs/26), at most 393. Adding at most eleven digits uses indices through 403. Each digit shifts left by at most 25 more bits. The largest expansion contains 5! × 3 = 360 signed terms, each contributing less than 2⁵¹ in magnitude to any single bin.
* Normalization uses nonnegative base-B remainders, carrying the signed quotient into the next bin. An incoming carry bounded by 720 × 2²⁵ stays within that bound after adding a bin and dividing by B. Both signed accumulation and the normalization subtraction fit in 64 bits. After 405 bins the sign follows from the carry and whether any remainder is nonzero. The Blood width test checks the extremal product sizes and the carry inequality.

Exactness here concerns the sign of a determinant of the supplied binary64 values. Decimal input is first rounded to binary64. The implementation relies on bit conversion, integer evaluation and compiler correctness. The width argument and numerical comparisons do not constitute a machine-checked proof of the whole program. This is an opt-in predicate API. Existing floating-point spline, mesh and loft operations retain their own numerical checks.

## Reproduce

From the project root in Linux or WSL, with Python 3.10 or later and the native Garnet binary, run the following command. It uses the Python standard library and a fresh output file.

```sh
python3 -B tools/predbench.py .blood/pred-fixtures .blood/pred-results.json
```

Append `--offline` to reuse the verified cache without network requests. Supply `--exe PATH` to check another build. The command exits nonzero for any mismatch, incorrect output count, failed integrity check or native process error.
