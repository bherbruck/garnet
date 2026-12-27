# Checking moving chords across every height

`tools/check_sweep.py` asks whether a closed polygon sampled around a [transition](transitions.md) stays simple as its vertices move from inlet to outlet. The checker covers the entire axial interval, including isolated touches that a stack of section cuts can miss. **The guarantee ends at the chord polygon.** A curved span can loop between its angular samples, and a coarse chord can also cut through a neighboring region that the curve avoids.

## Reproduce a check

Use Python 3.9 or newer with NumPy. From the project root in PowerShell, resolve the history into control nets, then run the checks.

```powershell
wsl.exe --exec ./bin/garnet-linux-x86_64 --resolve examples/profiles/bloom.json plan.json
python tools/check_sweep.py plan.json
python tools/check_sweep.py plan.json --steps 256
python tools/check_sweep.py --self-test
```

The default is 32 chords per angular span. Setting `--steps 256` uses the same angular grid as the 257-point axial seam tests, sharing adjacent span endpoints. A nonzero exit status signals invalid input or failed validation. The JSON error report for a detected event includes two zero-based chord indices and an enclosing interval for one violating blend fraction. A repeated index denotes a collapsed chord. The witness need not be the earliest collision.

## What the checker assumes

The plan must contain three rings of rational Bézier patches with positive weights, constant collars and the six middle rows arranged as three copies of each end profile. Weights must match across the blend. Each axial row has a common height across every angular span and the heights strictly increase within each ring. The checker validates these conditions before sweeping.

JSON decimals are read as rational numbers. At angular parameter `j / steps`, the Bernstein basis has a common integer denominator which cancels in the rational quotient. The checker evaluates the two endpoint polygons at these parameters. At shared angular seams it uses the starting point of the outgoing span. It rejects angular coordinate discrepancies and axial station gaps above `1e-9` mm and reports both maxima. Any nonzero adjustment limits the result to the polygon with those seam choices. The check does not certify the original input model, the caps, the STEP transfer, or the absence of defects in the smooth surface.

## Why the height test is continuous

For the middle ring, each sampled vertex follows `P(s) = (1 − s) P₀ + s P₁` with `s = 10v³ − 15v⁴ + 6v⁵`. The shared angular denominator gives exactly this pointwise blend. Since `ds/dv = 30v²(1 − v)²`, sweeping `0 ≤ s ≤ 1` covers the entire transition without solving a quintic. A returned fraction is a blend fraction, distinct from physical height. The collars repeat the endpoint polygons.

For nonadjacent moving segments, the checker first detects proper crossings at the initial station. If two initially disjoint segments first meet, at least one endpoint lies on the other segment. An interior transverse crossing persists under a small change in height and therefore cannot be the first contact. Collinear overlap always includes an endpoint. Testing all four endpoint choices thus suffices.

For endpoint `P` and segment `AB`, write `U = A − P` and `V = B − P`. Contact requires

```text
cross(U,V) = 0
dot(U,V) ≤ 0.
```

Both expressions are quadratic or lower in `s`. The checker clears positive denominators, solves the orientation equation and tests the dot product at every real root in the closed interval. At a quadratic root, substitution reduces the sign to that of `a + b √d` with integers `a, b, d`. For opposite signs, comparing `a²` and `b² d` decides the result including equality. The same rule classifies roots relative to both endpoints. No floating-point root tolerance enters this decision. The displayed witness uses outward dyadic bounds of width at most `2⁻⁴⁸`.

When orientation vanishes identically, the dot product extrema occur at the interval ends or at a stationary point. This case covers collinear motion and zero-length chords. For adjacent chords the common endpoint is expected. A positive dot product at collinearity means the two other endpoints lie on the same ray, so the chords overlap. The checker rejects these overlaps, including at the periodic wrap.

For speed, integer coordinate ranks filter pairs in NumPy before the quadratic checks. If all endpoints of one chord lie strictly to the same side of the other along one axis at both end profiles, each linear endpoint difference preserves its sign throughout. Filtering uses one row of candidates at a time. Scratch space grows linearly with chord count at fixed degree, and worst-case pair count grows quadratically.

## Results and negative controls

The six supplied histories passed at both resolutions below. Each table entry gives the number of nonadjacent pairs requiring quadratic checks after filtering, followed by the total number of nonadjacent pairs. Every chord and adjacent pair also received a collapse or overlap check.

| Profile | Spans | 32 chords per span | 256 chords per span |
| --- | ---: | ---: | ---: |
| Bloom | 4 | 0 / 8,000 | 0 / 522,752 |
| Surge | 4 | 0 / 8,000 | 0 / 522,752 |
| Nozzle | 4 | 0 / 8,000 | 0 / 522,752 |
| Ribbon | 8 | 0 / 32,384 | 0 / 2,094,080 |
| Flare | 8 | 0 / 32,384 | 0 / 2,094,080 |
| Crown | 8 | 18 / 32,384 | 21 / 2,094,080 |

Crown had a maximum endpoint adjustment of `2e-16` mm per coordinate. The other five plans had exact angular endpoint agreement. All six had zero axial station gap.

The nine built-in cases exercise an initial crossing, a crossing window only `2⁻⁵⁰` wide that misses all 4,097 equally spaced blend samples, a double root, irrational-root signs, persistent collinearity, simple translation, midpoint collapse, adjacent backtracking and a complete moving notch plan. The notch has simple end sections and an isolated nonadjacent touch at `s = 1/3`. Running `--self-test` checks both the failure type and the enclosing witness interval for this case.
