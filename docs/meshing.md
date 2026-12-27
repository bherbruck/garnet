# Duct meshing study

[Open the live duct](http://127.0.0.1:8743/#duct) with the local server running. The [offline gallery](../gallery/studio.html#duct) and [binary STL](../examples/meshes/duct.stl) carry the same CAD surface tessellation. The [curved model](../examples/models/duct.step) reopened as one solid with 86 faces and volume 79,255.844 mm³. The [source history](../examples/profiles/duct.json) stays editable.

![Hollow duct in the editor](duct.png)

## Adaptive detail

Zoom, orbit or pan the duct. The upper left control reports the number of triangles being drawn and the magnification. Click it to switch between the adaptive and source views. In a [recorded session](checks/duct-zoom.json), the source had 219,488 triangles. The worker drew 277,108 at 5.37× and 258,352 at 28.79×. The total can fall because the smaller visible region intersects fewer source triangles. The local triangles continue to subdivide.

![Wireframe after zooming](adaptive-duct.png)

The [worker](../tools/lod.js) uses projected edge length and midpoint displacement. Its nominal targets are 18 screen pixels and 0.18 pixels. A shared edge has one displacement on both sides. Quadratic subdivision follows the curved interpolant and preserves separate normal fans at creases. New CAD views include Gmsh second-order nodes sampled on the original STEP curves and surfaces. The packaged duct carries those samples in its binary preview. For other meshes the worker estimates curvature from endpoint normals. A local height bound limits displacement on skinny triangles.

Refinement updates after 72 ms of camera inactivity. Zoom stops at 1,024×, depth at nine subdivisions and the extra triangle budget at 260,000. The worker can relax both pixel targets to stay within that budget. **Adaptive limit** reports when it has had to reduce detail. Even CAD midpoint interpolation is an approximation at deep zoom. The viewer does not solve the full trimmed surface at every pixel.

The [zoom checks](checks/duct-zoom.json) include six replayed views tested for edge pairing, orientation and degenerate triangles, plus export equality checks. Source measurements and exports remain independent of the camera. To generate a binary with CAD midside samples, use `python -B tools/surface.py examples/models/duct.step preview.bin --quadratic`.

## What caused the roughness

The fast preview linearly interpolates a sampled signed field across tetrahedra. When an isosurface passes near a lattice vertex, the intersection can leave a tiny triangle next to a full-size triangle. A 0.85 mm pitch also exceeds the 0.45 mm rounding at each bolt hole. Smoothing the lighting cannot correct these positions or recover a missed feature.

| Measurement | [Preview](checks/duct-preview.json) | [Blood Refine](checks/duct-refine.json) | [CAD surface](checks/duct-surface.json) |
|---|---:|---:|---:|
| Triangles | 365,400 | 365,400 | 219,488 |
| Smallest angle | 0.000873° | 15.31° | 10.13° |
| Triangles below 10° | 39,851 | 0 | 0 |
| Median triangle minimum angle | 34.57° | 46.36° | 55.98° |
| Surface area, mm² | 30,962.92 | 31,022.37 | 31,034.70 |
| Signed volume, mm³ | 79,157.73 | 79,218.61 | 79,258.96 |
| Largest sampled discrepancy, mm | [0.356](checks/duct.json) | [0.193](checks/duct-refine-distance.json) | [0.0565](checks/duct-surface-distance.json) |

All three checks found a closed oriented triangle manifold with one shell, Euler characteristic −12 and no zero-area faces. The [STL exported from the browser](checks/duct-stl.json) also passed after exact coordinate welding. Smallest angle targets triangle quality. It does not measure agreement with a CAD surface. The last row samples points and centroids in both directions against a separate STEP tessellation at requested deflection 0.02 mm and angle 0.12 radians. These empirical differences include both meshes' discretization errors. They are not certified surface error bounds.

## Two improvements

**Refine** runs in [Blood](../src/field/relax.blood). Five alternating passes adjust each vertex in its local tangent plane. The mesh keeps its vertex indices, incident faces and connectivity. A final correction toward the field zero uses a limited secant iteration and accepts a correction only when the field residual decreases. Local orientation and displacement checks limit damage. In this run the tangential pass plus projection increased native build time from about one second to 1.5 seconds on WSL. Across [15 other implicit models](checks/refinement.txt), triangles below 10° fell from 286,031 to 19 among 3,022,232 triangles. In each row the two values following each metric are the input and output. The last value is the minimum dot product of corresponding oriented unit normals. The vent still had a triangle at 0.0023°. The duct's [refined STL](checks/duct-refined-stl.json) passed its own topology checks. These protections cannot detect all nonlocal collisions. They cannot recover features absent from the starting mesh. Standalone lofts already use a different, direct ring tessellator.

**CAD surface** rebuilds a STEP solid, then uses a separate Gmsh surface mesher. Adjacent faces share edge nodes. Curvature drives target spacing with 35 segments per circle, size controls of 0.18 and 1.28 mm and seven smoothing iterations. These are requested sizes, not hard bounds on every triangle. The mesher checks the actual float32 mesh for closure, orientation, degeneracy and volume drift before returning it. Different mesher versions and thread schedules may produce different triangles. For the unchanged duct the editor can reuse the packaged mesh immediately. Editing returns to the fast preview. Select CAD surface to rebuild from the edited history. Check blends still uses the native field.

![Duct wireframe](duct-wire.png)

## Reproduce

Run in the project directory. The native build needs no Python geometry dependency. The quality report requires NumPy. For new CAD tessellations install [Gmsh](https://gmsh.info/) separately, tested with the gmsh 5.0.0 Python package. It is available in the local E drive environment used by the launcher. It is not included in the archive.

~~~powershell
wsl.exe --exec ./bin/garnet-linux-x86_64 --mesh examples/profiles/duct.json quick.obj
wsl.exe --exec ./bin/garnet-linux-x86_64 --refine examples/profiles/duct.json refined.obj
python -B tools/mesh_recovery.py examples/profiles/duct.json refined.stl --refine --report audit.json
python -B tools/surface.py examples/models/duct.step rebuilt.stl
python -B tools/quality.py quick.obj refined.obj rebuilt.stl --report comparison.json
~~~

**Save triangle OBJ** uses the source mesh for the selected mode. **Save CAD STL** uses that mode’s source CAD tessellation. **Save checked STL** and **Save refined STL** use the selected Blood mode and audit three pitch levels when possible. See [recovery checks](recovery.md). STL is unitless. Interpret distances in millimetres.
