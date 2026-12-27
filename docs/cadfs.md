# CADFS STEP reference measurements

The ten AP242 parts below exercise distinct cases in a small, deliberately chosen slice of one CADFS chunk. They give an independent target for import checks. Sampling by geometry and archive position prevents extrapolation to the rest of CADFS.

## Reproduce from the package root

```sh
python tools/cadfs.py .blood/cadfs
python -m pip install cadquery-ocp==8.0.1.1.0
python tools/cadfs.py .blood/cadfs --offline --measure
```

The first command uses only Python's standard library. It requests bytes 0 through 404504 of the [pinned CADFS archive](https://huggingface.co/datasets/VladPyatov/CADFS/tree/dd76a9b891a6921815fd13c0452afb2d61e5f833/cadfs/dataset), which totals 7,448,943,349 bytes. It checks the HTTP range, prefix SHA-256, ZIP member names, sizes and CRCs before writing selected files unchanged. A server that ignores the range causes the download to stop. No STEP files are distributed with this report.

Use a virtual environment for the optional second and third commands. The measurement run emits one JSON record per part with a file hash, OCP version, validity, topology counts and mass properties. Offline mode measures whatever is currently in the named files. Rerun the first command to verify them against the source.

## Open CASCADE baseline

On Windows with Python 3.14 and OCP 8.0.1.1, each input transferred as **one solid** and passed `BRepCheck_Analyzer`. The reader converted metres to millimetres. Area and volume come from `BRepGProp` with integration parameter `1e-9`. Values below are rounded to at most six fractional digits. A second offline run reproduced all ten JSON records. These measurements describe the reference reader only.

| CADFS ID | Geometry | Faces | Area (mm²) | Volume (mm³) |
|---|---|---:|---:|---:|
| 00569562 | Box, 304.8 × 152.4 × 6.35 mm | 6 | 98709.48 | 294967.152 |
| 00562457 | Box, 4 × 125 × 70 mm | 6 | 19060 | 35000 |
| 00569698 | Box, 165 × 70 × 30 mm | 6 | 37200 | 346500 |
| 00565798 | Box, 1800 × 900 × 700 mm | 6 | 7020000 | 1134000000 |
| 00565554 | Two faces with three loops each | 14 | 2174 | 2280 |
| 00568947 | One face with two loops | 11 | 60645.04 | 802966.136 |
| 00567694 | Box with submicrometre coordinate fractions | 6 | 181339.709326 | 4861430.335331 |
| 00560320 | Conical and toroidal surfaces | 7 | 59162.89785 | 222734.184276 |
| 00565234 | Two cylindrical surfaces | 8 | 3503.879389 | 8820.360975 |
| 00563641 | 124 B-spline surfaces plus cylinders and planes | 334 | 53679.019587 | 71243.500212 |

The first three boxes and both planar parts with inner loops have axis-aligned edges and vertices exactly on the micrometre grid in the ±500 mm coordinate domain. The large box stresses range handling. The submicrometre box tests whether the reader silently snaps coordinates. The last three challenge curved geometry handling. Compare volume, area, bounds and shell validity after transfer. Face counts can change when coplanar regions are subdivided.

## Credit

[CADFS](https://huggingface.co/datasets/VladPyatov/CADFS) by Vladislav Pyatov, Gleb Bobrovskikh, Saveliy Galochkin, Nikita Boldyrev, Oleg Voynov, Alexander Filippov, Gonzalo Ferrer, Peter Wonka and Evgeny Burnaev, [CVPR 2026](https://arxiv.org/abs/2605.01925). The authors publish the dataset under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The selection and measurements here were made independently.

