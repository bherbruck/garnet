# Curvature-controlled blend display

This optional tool builds a display-only copy of the Blood kernel. It changes mesh generation for smooth profiles, circular setback corners, single-band spherical post feet and circular-arc prisms. It samples the existing analytic surface functions using fixed display resolution. Curved faces are approximated by triangles. This tool does not change the official kernel, its results or its conformance score.

Use Linux or WSL with the Blood compiler on PATH, and run from this folder. Give the executable a new path.

```sh
python3 build.py /tmp/garnet-display
python3 render.py /tmp/garnet-display /path/to/history.jsonl.gz 'fillet_g2|fillet_conic|fillet_setback|fillet|chamfer|fillet_radii|chamfer_distances' /path/to/cache
```

For G2 setbacks use `python3 ../verify_corner.py --cache /path/to/cache` with the official executable. The historical `audit_setback.py` describes the previous algorithm only.

The replay script takes a gzipped JSONL history and a regular expression matching command names. It skips existing cache files. Use a fresh directory to regenerate them. A saved result is a gzipped pair of vertex and triangle arrays under the case name and node identifier. The script merges positions rounded to nine decimal places, removes collapsed triangles, checks opposite edge incidence and requires finite positive signed volume. These checks do not certify surface accuracy or rule out all self-intersections. Unsupported or failed nodes remain absent. The script reports successful and failed node counts grouped by case family.
