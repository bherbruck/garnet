# Loft profile pair matrix

**49/49 ordered pairs** passed for the seven profile kinds. With the filleted S variant included, **64/64** passed.

Rows give the lower section and columns give the upper section. A number means the pair passed all four checks and shows the number of matched spans in one ring. Text names the first failed check.

| Lower / upper | circle | ellipse | box | rounded | spline | organic | custom | rounded-s |
| ---- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| circle | 4 | 4 | 4 | 8 | 4 | 4 | 8 | 8 |
| ellipse | 4 | 4 | 4 | 8 | 4 | 4 | 8 | 8 |
| box | 4 | 4 | 4 | 8 | 4 | 4 | 8 | 8 |
| rounded | 8 | 8 | 8 | 8 | 8 | 8 | 12 | 8 |
| spline | 4 | 4 | 4 | 8 | 4 | 4 | 8 | 8 |
| organic | 4 | 4 | 4 | 8 | 4 | 4 | 8 | 8 |
| custom | 8 | 8 | 8 | 12 | 8 | 8 | 5 | 12 |
| rounded-s | 8 | 8 | 8 | 8 | 8 | 8 | 12 | 8 |

## Checks

| Stage | Attempted | Passed |
| --- | ---: | ---: |
| mesh | 64 | 64 |
| resolve | 64 | 64 |
| build | 64 | 64 |
| step | 64 | 64 |

Each input was sent separately to Blood’s `--mesh` and `--resolve` commands. A Python check on the OBJ requires finite vertices, valid indices, one opposite mate per directed edge, Euler characteristic two and positive signed volume. The resolved plan supplies the rational patches to `loft_cad.build`. Open CASCADE samples 17 points per side seam, checks closure, sews the patches with planar caps and validates the solid. A new STEP reader in the same library checks the exported body. Area and volume must each agree with the original within relative tolerance 1e-6 or absolute tolerance 1e-7 in squared or cubed millimetres.

The largest preview-to-STEP volume difference among passing pairs was **0.0303%** for organic to organic. The preview is tessellated. This difference is diagnostic and has no pass threshold.

| Maximum across passing pairs | Value |
| --- | ---: |
| Axial gap (mm) | 2.416e-13 |
| Axial normal angle (rad) | 2.299e-13 |
| Axial curvature component jump (1/mm) | 1.351e-12 |
| Relative STEP volume change | 3.679e-13 |
| Relative STEP area change | 2.141e-13 |

## Scope and reproduction

Each family has one fixed outline. The upper section scales it by 0.8 and translates it by (4, −3) mm. All seams start at span zero. The inlet and outlet each measure 12 mm, the blend measures 54 mm and the preview pitch is 1 mm. The custom loop uses five spans of degrees 5, 3, 2, 4 and 1 with unequal rational weights. The rounded S adds 3 mm tangent fillets to the lower S outline. The upper version scales those radii as well.

The checks permit sharp angular seams and cap edges. Sampling can miss intersections or singularities between samples. The matrix covers these specific dimensions and seam choices. STEP readback uses the same Open CASCADE installation that wrote the file.

From the project root, use Python with `cadquery-ocp==8.0.1.1.0` and the Linux Garnet binary. Windows also requires WSL with Python 3. The first command rewrites this page and the [per-pair report](checks/pairs.json). The second prints one editable input.

```sh
python -B tools/matrix.py
python -B tools/matrix.py --case custom rounded-s
```

The report includes source and executable fingerprints, profile parameters, SHA-256 digests of each input, mesh and plan, measured seam errors, STEP readback properties and diagnostics. Timings include file access and are single observations. The two CLI times are in each `cli` object. The separate mesh and resolve times measure Python output checks.
