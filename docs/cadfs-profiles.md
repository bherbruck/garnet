# CADFS profiles and seam recovery

The [editable loft](../examples/profiles/cadfs-loft.json) connects the rounded square from CADFS 00850212 to the waisted four-arc contour from 00854970. Its [STEP file](../examples/models/cadfs-loft.step) reopened as one outward solid with 38 faces and volume 158628.426823 mm³. The Blood preview has 58,556 triangles and volume 158623.818084 mm³. The independent [seam measurements](checks/cadfs-loft-check.json) pass all 24 axial joins under the G2 criterion. Angular creases are visible and accepted under the C0 criterion.

The [second example](../examples/profiles/cadfs-rescued.json) connects CADFS 00850510 to 00851010. The initial correspondence failed. The [search record](checks/cadfs-search.json) shows why and records the proposed starting spans, 1 and 2. That proposal passed on the second attempt and its [STEP file](../examples/models/cadfs-rescued.step) reopened as one solid with 38 faces. **Moving a seam changes the middle of the part.** The contour geometry and end locations stay fixed. Review each proposal before accepting it.

Both examples have 9 mm straight end sections and a 58 mm transition. The [exact moving-chord check](sweep.md) passed on 384 chords for each, including all intermediate heights. This covers those polygons. Contacts between points sampled on smooth arcs remain possible. These are new designs using only the first sketch contours in local coordinates. The original CADFS programs can contain many other features.

## Reproducible sample

[CADFS](https://huggingface.co/datasets/VladPyatov/CADFS#license) by Vladislav Pyatov, Gleb Bobrovskikh, Saveliy Galochkin, Nikita Boldyrev, Oleg Voynov, Alexander Filippov, Gonzalo Ferrer, Peter Wonka and Evgeny Burnaev, [CVPR 2026](https://voyleg.github.io/cadfs/), published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The scripts select, reorder and convert contours, choose new correspondences and generate new lofts as described here. No endorsement is implied.

The extractor reads the first 4 MiB of the [pinned full-precision archive](https://huggingface.co/datasets/VladPyatov/CADFS/tree/dd76a9b891a6921815fd13c0452afb2d61e5f833/cadfs/dataset). It verifies the prefix digest and each complete member's length and CRC. This is the [same sample](validation.md) used for the feature inventory. Archive order groups related designs, so these results describe only this sample.

Among 2,567 complete programs, the first-sketch reader found 1,240 candidate contours, including 397 with circular arcs. It excluded 535 multiple-loop cases, 458 open or branched chains, 176 unsupported curve cases, 113 outside its edge-count range and 45 with zero-length edges. These are first exclusion reasons. They do not establish defects in the sources. The reader recognizes literal millimetre line segments, three-point arcs and circles. It ignores points and construction entities. It never runs FeatureScript or evaluates constraints, queries, sketch planes or later operations.

Endpoints within 1e-9 mm of the first stored endpoint share its coordinates. The largest observed adjustment was below 5.74e-12 mm. The reader joins end-to-end segments, orients them counterclockwise by signed area and starts near the lower-left direction from their mean vertex. Circle primitives become four arcs. Three-point arcs use the circumcenter and the signed sweep passing through the middle point. Each subarc spans at most 120°. For sweep angle θ the rational quadratic uses unit endpoint weights and middle weight cos(θ/2) at the tangent intersection. This preserves the circle in exact arithmetic. The conversion uses floating point.

## Stress test

The [per-case record](checks/cadfs-bench.csv) contains two passes over all 1,240 candidates. First, a prism repeats its contour at both ends. Its reference volume multiplies the height by an independently evaluated area from the shoelace sum and signed circular-segment corrections r²(θ − sin θ)/2. Second, each contour transitions to the next accepted contour in archive order with wraparound, without resizing or translation. All use a 1 mm axial pitch. Passing requires a successful native mesh, one shell, Euler characteristic two and positive signed volume.

| Trial | Passed | Remaining | Check |
|---|---:|---:|---|
| Prism | 1,236 | 4 | Median measured relative volume error zero, largest 0.0941% or less |
| Consecutive pair, original correspondence | 1,024 | 216 | [All 1,024](checks/cadfs-audit-8.jsonl) also passed an independent sweep at eight chords per matched span |
| [Alternate seam proposals](checks/cadfs-seams.csv) on those 216 cases | 78 | 138 | [All 78](checks/cadfs-audit-32.jsonl) passed an additional sweep at 32 chords per matched span |

The original pairing and the proposed seam edits together produced **1,102 of 1,240 mixed-profile meshes**. These are mesh and polygon checks. Only the two illustrations above were checked for STEP readback in this experiment. Two [span subdivision searches](rematch.md) recovered 101 distinct pairs after a second sweep at 128 chords per span. A separate [angle-based search](angle-match.md) added two further pairs. Combined, these experiments yielded 1,205 mesh candidates and left 35 pairs unresolved. The prism failures were three repeated or folded edges and one self-intersection. A failure identifies the first guard tripped and does not prove that an input is invalid.

The run used Ubuntu WSL2 and native executable SHA-256 `90da2b314fa27d42f025ea5a32761f69c7a9b4ab49746fbddea86d65b103c2ac`. The packaged example sketches were extracted on Windows. JSON formatting and the last digits of the trig functions can differ between systems.

### Why test every height

In an early build using sampled sections, 1,103 mixed cases passed the native mesh checks. A separate sweep over the entire blend interval at eight chords per matched span flagged 44 collapsed chords and 33 adjacent overlaps among those passes. The native moving-chord guard caught all 77 flagged cases and blocked two additional mixed pairs in this sample. Differences in angular sampling, direct evaluation versus rounded control nets, and the treatment of near-zero signs can change individual outcomes.

## Reproduce

Run from the project root in Linux or WSL with Python 3.10+ and NumPy. Choose fresh output directories. The extractor uses only the standard library and requests a bounded HTTP range. Supply `--prefix path/to/prefix.zip` to use the exact 4 MiB prefix offline.

```sh
python3 tools/cadfs_profiles.py .blood/cadfs-loops
python3 tools/cadfs_bench.py .blood/cadfs-loops --workers 4
python3 tools/cadfs_audit.py .blood/cadfs-loops --workers 4
python3 tools/seam_search.py .blood/cadfs-loops .blood/cadfs-adjusted --batch --workers 4
python3 tools/cadfs_audit.py .blood/cadfs-loops --seams .blood/cadfs-adjusted --steps 32 --workers 4
```

The extractor writes an index with source digests and conversion measurements, all extracted profiles and the requested pair as one editable history. To recreate the failing correspondence, generate a second pair and run the proposal tool.

```sh
python3 tools/cadfs_profiles.py .blood/cadfs-pair --pair 00850510 00851010
python3 tools/seam_search.py .blood/cadfs-pair/cadfs-loft.json .blood/cadfs-retry
bin/garnet-linux-x86_64 --resolve .blood/cadfs-retry/proposal.json .blood/cadfs-pair-plan.json
python3 tools/check_sweep.py .blood/cadfs-pair-plan.json
python3 tools/check_transition.py .blood/cadfs-pair-plan.json --corners
```

The proposal tool tests the original first, then orders distinct relative phases by smallest angular index shift in normalized span coordinates. Rotating both loops by the same fraction only renumbers the patches. The default limit is 24 attempts. Each surviving native mesh must also pass the independent moving-chord test with 32 chords per matched span for a single file, or eight for a batch. A single-file run writes its attempts, binary and input hashes to `search.json`, plus `proposal.json` on success. The diagnostic option `--steps 0` skips the independent check. Use `--limit` and `--steps` to broaden the search or change angular density. No source history is overwritten.
