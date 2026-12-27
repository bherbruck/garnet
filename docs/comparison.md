# How to compare Garnet with Parasolid

**Status** - This is an evaluation plan. No head-to-head run has been performed. The NIST file observations below come from inspecting source records, independent of Garnet.

Start with a falsifiable claim about a single operation on a declared input family. [Siemens describes Parasolid Designer](https://www.siemens.com/en-us/products/plm-components/parasolid/3d-modeling-sdk/) as covering solids, sheets, free-form surfaces, direct edits, facets and lattices. Its Communicator product includes XT interchange and geometric inquiries. Score each modeling family separately. Name the translator and its settings in any STEP result. A CAD application's import time includes work outside the kernel.

## First comparison - regularized orthogonal Booleans

Construct the operands directly in both kernels. Use millimetres and let A span (0,0,0) to (12,10,6). The rows are independent. Units for volume and total boundary area are mm³ and mm² respectively. Include internal cavity walls.

| Operation | B minimum | B maximum | Volume | Area | Boundary check |
|---|---|---|---:|---:|---|
| A minus B | (2,3,-1) | (6,7,7) | 624 | 568 | One through-hole, one genus-one shell |
| A minus B | (2,3,1) | (6,7,5) | 656 | 600 | Two shells, inner normals toward the void |
| A union B | (12,0,0) | (14,10,6) | 840 | 568 | Shared interface removed |
| A intersect B | (12,0,0) | (14,10,6) | 0 | 0 | Empty solid at face contact |
| A intersect B | (11,0,0) | (14,10,6) | 60 | 152 | One connected solid |

For the first row the cutter removes 16 × 6 units of volume, removes two 4 × 4 regions and adds four 4 × 6 walls. Use these closed forms as independent checks. Equal area and volume alone can hide a misplaced hole.

* **Geometry.** Compare material membership on every open cell of the combined input and output coordinate arrangement. Use exact midpoints for grid coordinates. Reject non-orthogonal output on this track. Independently check outward winding, paired opposite edge uses, one cycle in each boundary vertex link, self-intersection and redundant interior sheets. Allow coplanar subdivisions.
* **Degeneracies.** Vary the second box's facing coordinate by −1, 0 and +1 grid tick. Exercise full and partial face contact, edge contact, point contact, coincidence, containment and separation. Specify in advance whether nonmanifold contact requires separate bodies or a diagnostic. Report these cases separately from manifold successes.
* **Scale.** Repeat after axis permutations, reflection and large translations inside the common supported range. Report the grid pitch, conversion error and both kernels' resolution settings. Track inputs below either resolution separately. Never round a failing case into a passing one.
* **Growth.** Cut arrays of 1, 4, 16, 64 and 256 disjoint square holes through a plate. Then offset every cutter in all three axes to increase the count of distinct coordinate planes. Report peak memory, topology size and time per edit. The second sequence exposes algorithms that allocate every combination of coordinate intervals.

## Reproducible STEP targets

The [NIST MBE PMI project](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0) supplies [this dated ZIP archive](https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip). Paths are relative to `NIST-PMI-STEP-Files/`. SHA-256 covers each uncompressed member before newline conversion. Counts are simple `ADVANCED_FACE` entity declarations in the source. Each contains one `MANIFOLD_SOLID_BREP` and one `CLOSED_SHELL` declaration.

| Member | Bytes | Faces | SHA-256 |
|---|---:|---:|---|
| `AP203 geometry only/nist_ftc_07_asme1_rd.stp` | 402531 | 269 | `a0bc551656780b26d7a0ee1beedbc07d43f41efa092f74f3c2d8383417f04481` |
| `nist_ftc_07_asme1_ap242-e2.stp` | 1478375 | 306 | `aa8115c12e12a99cc439477cbfd222916f9ec629fbb3c9002b18e0c264c9a892` |
| `nist_stc_07_asme1_ap242-e3.stp` | 1945387 | 306 | `2dddf9b8894bc241f7ffddf3dc4502baa3d49c374e8784039d14b86473d54832` |

**A useful failure to catch.** In the AP242 edition 2 file, follow the geometric validation property through `#13294` to representation `#13293`. The file reports 606.626874 in² at `#13288` and 105.34209 in³ at `#13291`. Entities `#3`–`#6` define 25.4 mm per inch. These convert to approximately 391371.39403 mm² and 1726247.57072 mm³. A different attribute at `#13564` contains zero volume. Resolve references, compute properties from the reconstructed body and compare them to the correct records. Blindly reading a volume field can disguise a broken import.

Use the FTC and STC AP242 pair to check that changing manufacturing annotations preserves shape. NIST identifies these as corresponding geometries. Audit unsupported annotations independently. For each round trip compare solid count, placements, voids, area, volume, centroid and bidirectional surface deviations under declared tolerances. Label sampled deviations as estimates. Use the [NIST STEP File Analyzer](https://www.nist.gov/services-resources/software/step-file-analyzer-and-viewer) for an independent syntax and property report. Verify geometry in a second modeling engine. Record a clean unsupported result until curved faces are implemented.

Expand to FTC 06–10 and CTC 01–05, then add consented production parts held out of development. The [ABC dataset](https://deep-geometry.github.io/abc-dataset/) offers paired STEP and Parasolid models for broader sampling. Its STEP files were converted from Parasolid, so keep that origin visible and include other exporters. Track creator terms before distributing any models.

## Rules for reporting

1. Freeze a manifest of case IDs, source digests or exact operands, unit scales, expected semantics, tolerances, timeouts and resource limits before running. Record builds, SDK options, CPU, OS, thread counts, compiler flags and any healing. Separate model construction, operation, validation and interchange times.
2. Assign every case one outcome per implementation - correct, wrong geometry, invalid topology, unsupported, explicit rejection, timeout, crash or unresolved. Preserve failures and report correct cases over **all** inputs by family. Score expected rejections separately. A success response with a wrong body blocks release on the claimed domain.
3. Measure cold starts separately. For steady-state latency, use five warm-ups and at least 30 fresh-input repetitions in randomized paired order. Batch tiny operations to exceed timer resolution. Publish raw timings, median, p95 and peak resident memory. Compare speed only on pairs where both results were correct, and disclose that denominator.
4. For a speed claim, require equal or higher correct coverage, zero silent errors, and a 95% paired bootstrap interval for the median case speedup entirely above 1. Resample independent part families together with all their variants. For a reliability claim, publish both sets of discordant cases and a paired interval for the change in success rate. A narrow win supports only the named workload.

Machine-checked properties should state which functions and bounds they cover. Keep integration checks for file interpretation, numeric conversion, topology construction and baseline parity wherever those remain outside a proof.
