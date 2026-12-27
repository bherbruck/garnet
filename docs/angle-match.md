# Matching by tangent direction

The [first subdivision search](rematch.md) brought the original 1,102 mesh candidates to 1,199 of 1,240. We tried a second method on all 41 outstanding pairs, including the pair rejected by the denser sweep. **Five further pairs passed** both sweep densities and the native mesh checks, bringing this branch to 1,204. Three of the five also passed the separate arc-length search. Counting each pair once across all searches gives **1,205 of 1,240**, with 35 unresolved.

These are proposed transitions between extracted first-sketch outlines from [CADFS by Pyatov and colleagues](cadfs-profiles.md#reproducible-sample), used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The proposed walls change how the two outlines join. Review the result for design intent.

| Lower profile | Upper profile | Matched spans | Maximum sampled end deviation, mm | Also passed arc-length search |
| --- | --- | ---: | ---: | --- |
| 00853850 | 00854379 | 20 | 7.20e−13 | Yes |
| 00857872 | 00851127 | 16 | 2.06e−12 | Yes |
| 00853515 | 00859642 | 17 | 2.14e−14 | No |
| 00855490 | 00856402 | 32 | 1.14e−13 | Yes |
| 00856402 | 00858748 | 32 | 1.14e−13 | No |

The [batch CSV](checks/cadfs-angle.csv) records the first rejection when a search tries several candidates. The [audit JSON](checks/cadfs-angle.json) includes the original span and parameter ranges, source hashes, mesh metrics, and both sweep results for every acceptance.

## Why angles help

If corresponding directed edges are exactly opposite, one chord is a negative multiple of the other. Linear interpolation between them must pass through zero length. Even matching landmarks perfectly can leave this defect in a narrow recess.

The [matcher](../tools/angle_match.py) estimates tangent direction using 128 chords per original span and unwraps the angles as it travels around each loop. It tries three partitions with nominal turn thresholds of π, 1 and 0.5 radians. For each cyclic start on the second loop, dynamic programming advances along one or both contours. The cost accumulates squared differences of mean directions plus 0.1 per additional cell. Angle differences at or above π minus 1e−6 radians are excluded. This is a search heuristic. Averages can miss a local direction reversal and can also exclude good paths.

When one piece corresponds to several on its partner, their estimated chord lengths raised to powers of 1, 0, 0.5, 1.5 or 2 determine how to divide the parameter interval. Homogeneous de Casteljau subdivision preserves the end curves in real arithmetic. Each proposal retains a common pair of original span boundaries for its seam and uses at most 64 spans per end.

## Acceptance and failure modes

The search first resolves each profile paired with itself. Eight of the 41 cases involve a source outline that already trips a guard. Profile 00850081 triggered a self-intersection check. Profiles 00851197, 00851199 and 00852148 triggered repeated-point or folded-edge checks. For 26 other pairs the selected partitions produced no admissible proposal, including 00855487 to 00857611. Two pairs exhausted 60 attempts with no acceptance. These outcomes do not establish that a continuous transition is impossible.

Each accepted pair passed native resolution, the [independent exact sweep](sweep.md) at both 32 and 128 chords per matched span, and a native mesh audit with one shell, positive volume and Euler characteristic two. Each restricted span was checked at 17 parameter values against the source curve, with full interval coverage and a rejection threshold of 1e−8 mm. Exact arithmetic covers the sampled polygon throughout the blend. Curved intervals between angular samples can still cross.

A separate [OCCT export and readback](checks/cadfs-angle-step.json) succeeded for all five proposed histories. Each produced one valid solid with 50 to 98 faces. Angular corners remain intentional. These five checks cover only the tangent-matched candidates.

## Reproduce

Generate the [CADFS profile file](cadfs-profiles.md#reproduce) first. From the project root on Linux or WSL with NumPy, pass a fresh output directory.

```sh
python3 -B tools/angle_match.py .blood/cadfs-loops/profiles.json .blood/angle-run --workers 4 --limit 60
```

The default cohort combines unresolved rows from the original subdivision CSV and failed rows from its 128-chord confirmation. The command writes a summary, an audit and five successful proposal histories. It leaves the input profiles unchanged. To repeat one STEP round trip with the OCCT bridge installed, use the following commands.

```sh
cd .blood/angle-run
../../bin/garnet-linux-x86_64 --resolve 00853515-00859642.json proposal.plan.json
python3 -B ../../tools/loft_cad.py proposal.plan.json proposal.step
```

