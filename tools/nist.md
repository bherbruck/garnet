# NIST FTC-07 and STC-07 independent import

These are Open CASCADE measurements via OCP 8.0.1.1 on Windows with Python 3.14.2. They provide a reference for Garnet. No Garnet or Parasolid operations are measured here.

Each member of the [NIST MBE PMI archive](https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip) was verified against its pinned SHA-256 digest. The reader transferred each file into millimetres and located exactly one solid. Validity refers to BRepCheck_Analyzer on that solid. The face counts compare source ADVANCED_FACE declarations, source CLOSED_SHELL membership and faces on the transferred solid.

| File | Valid | Faces, source → shell → solid | Area (mm²) | Volume (mm³) |
|---|---|---:|---:|---:|
| `nist_ftc_07_asme1_rd.stp` | yes | 269 → 269 → 269 | 391371.347405 | 1726247.579472 |
| `nist_ftc_07_asme1_ap242-e2.stp` | yes | 306 → 304 → 304 | 391371.238212 | 1726244.148455 |
| `nist_stc_07_asme1_ap242-e3.stp` | yes | 306 → 304 → 304 | 391371.436278 | 1726247.281002 |

Adaptive surface and closed-volume integration requested a per-face relative error of 1e-9. Printed digits aid comparison and do not imply physical accuracy. For AP242 edition 2, computed minus declared values are -0.155818 mm² and -3.422269 mm³ (records #13288 and #13291). Two faces in each AP242 file lie outside its solid’s closed shell (#13406 and #13450 in edition 2, #151 and #188 in edition 3). Validity and similar mass properties alone cannot establish geometric equivalence.

## Source uncertainty and imported tolerances

Source values were transcribed from each pinned B-rep context. One inch equals 25.4 mm. The last column is the maximum tolerance stored on any vertex, edge or face after transfer. Source uncertainty and imported tolerance describe different quantities.

| File | Context → uncertainty | Source (in) | Source (mm) | Max imported (mm) |
|---|---|---:|---:|---:|
| `nist_ftc_07_asme1_rd.stp` | #42 → #40 | 0.000393700787402 | 0.01 | 0.00587886729 |
| `nist_ftc_07_asme1_ap242-e2.stp` | #8 → #9 | 0.005 | 0.127 | 0.104266216 |
| `nist_stc_07_asme1_ap242-e3.stp` | #19 → #18 | 0.000196850393701 | 0.005 | 0.00519201685 |

## Reproduce from the project root

With curl available and cadquery-ocp 8.0.1.1 installed in the Python environment, run `python tools/nist.py ../nist-cache`. The first run uses HTTP byte ranges. Later runs verify and reuse the three files. Use `--fetch-only` to skip OCP or `--report other.md` to preserve this report.
