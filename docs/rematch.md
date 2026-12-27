# Matching spans after a seam search fails

**101 of 138 remaining CADFS pairs passed both rounds of checks** with at least one of two span-weighting methods. Together with the [initial and seam-search passes](cadfs-profiles.md), this gives 1,203 of 1,240 mixed pairs with a mesh candidate. A separate [angle-based search](angle-match.md) adds two distinct pairs. A proposal changes the middle of the part. Review the transition before using it.

The manifests identify the exact input files, verifier, binary and search script. Both searches used the same 138 input pairs and a limit of 60 attempts per pair. This experiment uses the converted first-sketch profiles from [CADFS by Pyatov and colleagues](cadfs-profiles.md#reproducible-sample), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The new pairings and loft geometry are derived designs.

## Two examples

| Pair | Correspondence | STEP faces | Reopened volume in mm³ |
| --- | --- | ---: | ---: |
| [00854205 to 00857877](../examples/profiles/cadfs-notch.json) | Split one rectangle edge into five parts to follow the notch | [26](../examples/models/cadfs-notch.step) | [226,744.414545](checks/cadfs-notch-step.json) |
| [00859615 to 00856987](../examples/profiles/cadfs-arc.json) | Rotate the lower profile and split one rational upper span in two | [23](../examples/models/cadfs-arc.step) | [343,062.355380](checks/cadfs-arc-step.json) |

The [notch record](checks/cadfs-notch-rematch.json) and [arc record](checks/cadfs-arc-rematch.json) map each new span to its original zero-based span number and parameter range. Both examples passed an additional moving-chord sweep at 256 chords per span and the sampled axial G2 checks. Angular corners are intentional. The OCCT bridge built and reopened each as a STEP solid. These two round trips do not validate the entire batch.

## How correspondence changes

1. Search for cyclically ordered span boundaries near corresponding corners of each normalized bounding box. Additional candidates pair extreme vertices in several directions or rank perimeter offsets by contour correlation. Normalization affects only the search.
2. Allocate a common parameter interval between each consecutive pair of landmarks. By default, divide each interval uniformly by span count on each profile. With `--arclength`, weight each span by a power of its estimated length from 128 chords. Power one gives chord-length spacing. Other powers alter the relative influence of short and long spans.
3. Introduce each side's interior stations on its partner. Invert the cumulative chord table to choose split parameters. Stations within `1e-10` of an existing interval endpoint are treated as coincident in normalized parameter space. Retain all original boundaries and accept only equal span counts of at most 64.
4. Split the original homogeneous Bézier coefficients `(w x, w y, w)` with de Casteljau interpolation. A cut at parameter `t` gives restrictions `C(t u)` and `C(t + (1 − t) u)` for `0 ≤ u ≤ 1`. Projection divides each numerator by its corresponding positive weight. Thus the end curves are preserved in real arithmetic regardless of the accuracy of the length estimates. The calculations in the program use floating point.

## Comparing the two searches

| Method | Attempts | Passed at 32 chords per span | Confirmed at 128 chords per span |
| --- | ---: | ---: | ---: |
| [Equal span weights](checks/cadfs-rematch-manifest.json) | 2,578 | [98](checks/cadfs-rematch.csv) | [97](checks/cadfs-rematch-128.jsonl) |
| [Estimated arc lengths](checks/cadfs-arclength-manifest.json) | 2,452 | [101](checks/cadfs-arclength.csv) | [100](checks/cadfs-arclength-128.jsonl) |

Both searches confirmed 96 of the same pairs. Equal weights alone recovered `00850480-00851064`. Estimated lengths alone recovered `00853850-00854379`, `00854295-00854888`, `00855490-00856402` and `00857872-00851127`. The combined count is the union of pair IDs. A shared ID can have different proposed geometries in the two searches.

The original implementation took a NumPy view of the last column of the cumulative chord table. Normalizing the table overwrote those measured lengths with ones. The default now sets equal weights explicitly to reproduce those results. It reproduced the original batch CSV and all proposed histories byte for byte. The power field has no effect on equal weights. The optional measured mode copies the totals before normalization. Both modes use the same normalized chord table for locating cuts within a span.

## Acceptance and limits

Each provisional acceptance required a resolved Blood control net, a [continuous sweep](sweep.md) with 32 chords per span, a comparison against both original end profiles, and a nonempty Blood mesh with positive signed volume, one shell and Euler characteristic two. The mesh pitch was 1 mm. The straight end sections each measured 9 mm, with 58 mm between them.

At 128 chords per span both searches rejected the same pair. The rematch of 00855487 to 00857611 showed an adjacent overlap at chords 255 and 256 near blend fraction 0.932985. A separate 60-attempt equal-weight search at that resolution also failed to find a candidate. The final count excludes this pair. Each CSV reflects the first stage, so use the corresponding denser check alongside it.

The end-profile check verifies that each original span's parameter intervals cover its entire domain. It evaluates the original spans by the Bernstein formula and the resolved patch ends independently by de Casteljau at 17 stations per restricted span. The largest sampled distance was below `5.46e-12` mm, against a rejection threshold of `1e-8` mm. This measures agreement with the extracted profiles, including any original extraction adjustments. It is a sampled comparison. Curved arcs can still intersect between angular samples, and mesh topology alone cannot certify surface regularity or design intent.

## Reproduce

Run the [source extraction, benchmark and seam search](cadfs-profiles.md#reproduce) first. From the project root in Linux or WSL with Python 3.10 or later and NumPy, use a fresh output directory.

```sh
python3 -B tools/rematch.py .blood/cadfs-loops/profiles.json .blood/cadfs-adjusted/cadfs-seams.csv .blood/rematched --workers 4 --steps 32 --limit 60
python3 -B tools/confirm_rematch.py .blood/rematched .blood/confirmation.jsonl --workers 4 --steps 128
python3 -B tools/rematch.py .blood/cadfs-loops/profiles.json .blood/cadfs-adjusted/cadfs-seams.csv .blood/measured --workers 4 --steps 32 --limit 60 --arclength
python3 -B tools/confirm_rematch.py .blood/measured .blood/measured-check.jsonl --workers 4 --steps 128
```

Run the commands individually. Each confirmation returns a nonzero exit status for the one rejected pair. The two searches used the experimental binary named `f08` in both manifests. To select a specific build, pass `--exe path/to/garnet` to all four commands. The search script reads only rows marked `unresolved`. A successful row writes a proposed history and a separate audit file. The first passing proposal is retained. The CSV column `contacts_rejected` counts rejections by the independent chord sweep after native resolution. Failures during native resolution are included in the attempt count.

To verify one packaged example, run the commands below. STEP conversion uses the optional Python OCCT bridge.

```sh
./bin/garnet-linux-x86_64 --resolve examples/profiles/cadfs-notch.json notch.plan.json
python3 tools/check_sweep.py notch.plan.json --steps 256
python3 tools/check_transition.py notch.plan.json --corners
python3 tools/loft_cad.py notch.plan.json notch.step
```

