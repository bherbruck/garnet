# Path sweeps and STEP exchange

The native sweep implementation is in `path_*.blood`. It moves a single planar profile along a path. It supports planar lines and arcs, helical and rotational trajectories, and a clamped spline path with optional twist. The polar classifier and radial volume decomposition assume a star-shaped section about the chosen center. There is no general proof that a path avoids self-intersection.

## Geometry and measurements

Spline paths use double-reflection transport of a moving frame with twist distributed by arc length. Short sections of the frame are interpolated as degree-eight polynomials. Lines, circular arcs and rational quadratic profile edges give tensor-product side surfaces. A circular profile arc stays rational in the section parameter. Longitudinal interpolation approximates the trajectory. Cubic profile edges are supported by the integrator but currently excluded from this STEP exchange path.

Volume and moments use tensor quadrature. At a fixed section station and contour parameter, a quadratic moment multiplied by the Jacobian has degree at most four in radial distance. Three-point Gauss quadrature therefore integrates that coordinate exactly in real arithmetic. The other coordinates use numerical quadrature. The implementation subdivides high-twist paths and can adaptively refine surface area integration.

Positive weights put a patch inside the convex hull of its controls. If every control lies strictly inside a convex primitive, intersection preserves the swept mass and surface. A central plane cutting a full revolution can be reduced to a half turn if the other five box faces clear the entire control hull. Other supported box, cylinder or sphere intersections use a clipped tetrahedral subdivision with a nominal 0.005 mm resolution parameter. This parameter gives no certified bound on the error. Small or grazing intersections may require more refinement. Independent checks are appropriate for precision applications.

## Interoperability

A stand-alone sweep uses an advanced boundary representation with shared longitudinal edges and, for open paths, planar caps. A Boolean export uses AP214 `CSG_SHAPE_REPRESENTATION` and a `BOOLEAN_RESULT` referencing two closed boundary-representation operands. A consumer needs CSG evaluation to recover the final Boolean. Consumers requiring a pre-trimmed Boolean boundary should treat these files as unsupported.

The native reader recovers the moving affine embedding from three non-collinear controls, reconstructs the section and operation, then regenerates the STEP graph for a structural and numerical comparison. This checks the reachable trims, sense flags, placements and control nets. Equivalent files with differently structured entities can be refused.

Open CASCADE's default STEP transfer did not evaluate these CSG files. For an independent check with Python and OCP installed, run this command from the project root.

```sh
python tools/readbench_csg.py result.step
```

The checker parses the typed CSG tree, transfers each operand with the Open CASCADE STEP reader, checks both operands, applies the requested Open CASCADE Boolean and checks the resulting solid. It prints the independent volumes and areas in JSON. The kernel and benchmark adapter never invoke the checker. In four sampled spline-sweep unions the native volume differed from this independent calculation by approximately 0.0011% to 0.0331%. This observation covers those four cases only.


## Circular pipe end edits

For a circular section perpendicular to a regular path, the outer wall is an envelope of constant-radius spheres. At each angular station the terminal span is projected onto the path. The solver enforces the distance to that path together with the prescribed chamfer setback or rolling-ball radius. It integrates the difference between the new and removed surface strips. Volume uses the flux of the vector field (0, 0, z) in cap coordinates. Its divergence is one, and the planar cap contributes zero flux.

The implementation covers circular terminal rims, including a foot on a flat supporting box under selected alignment and clearance conditions. The contact must stay on one terminal span. It supports volume, surface area, point classification and basic checks for the edited solid. STEP export, meshing, higher moments and further edits of these pipe-end features are unsupported. Angular quadrature and numerical derivatives are approximations. A regression test compares an asymmetric chamfer on a straight pipe against the closed-form volume and area of a conical frustum.

