# Threaded solids and STEP transfer

Garnet stores a straight-sided thread as a radial trapezoid swept through an angle with a constant axial advance per radian. It keeps the original profiles of coaxial solids and the Boolean operations on those solids. To test a point, the kernel maps its azimuth back through the candidate turns and tests membership in the starting profile.

For volume and area, it partitions the radial and axial coordinates at profile boundaries. Each open interval of an orbit can have a full turn of material, no material, or one active angular restriction and its complement. This covers a clipped thread, a profile with a conical lead-in, and threaded parts whose flats and knurls lie outside the threaded region. The integrator rejects simultaneous partial restrictions on the same orbit. It integrates the angle analytically and uses radial quadrature. The first and second angular harmonics also provide moments for combinations of threads and revolved stock.

The mesh routine handles the common region of one thread with coaxial polygonal meridians, when the clipping planes fall inside the swept range. It follows the two flank azimuths across each radial interval, with shared vertices on the ends. Oblique section area uses a tessellated intersection. Ray queries isolate phase roots between the stationary points of each straight flank.

## AP214 reader check

A standalone threaded sweep has closed tensor-product faces. The axial cross section is linear. The angular representation uses polynomial spans of degree eight over rotations no larger than half a radian. For a Boolean result, the STEP document retains a constructive tree with independently closed solid operands. The Garnet reader recovers pitch, turns, section and axis from geometry, then checks that regeneration matches the referenced graph.

The independent verifier requires Python with the OCP bindings and the sibling `readbench_csg.py` module. Run it from the source root with a threaded union exported by the adapter.

```sh
python tools/check_helical_csg.py --samples 512 --adapter './garnet --conformance' thread-union.step
```

The verifier asks Open CASCADE to read the STEP graph and checks each transferred operand with its solid validator. It then executes the file's operations over the OCCT point classifications and compares the result with a fresh Garnet read of the same file. The sample seed is fixed for reproducibility. Omitting `--adapter` runs only the independent side.

This checks geometry transfer and sampled membership. It cannot establish that a CAD application will automatically produce a valid fused B-rep from the CSG. In a separate M8 trial, OCCT formed the clipped thread successfully but reported an invalid shape on fusing that thread with the runout stock at the coincident crest.

## Independent runout checks

Using OCP 8.0.1.1, all twelve operands of the four exported runouts transferred as valid solids. The reader and the independently evaluated STEP expressions agreed at all 2,048 points. These are finite samples from a reproducible uniform distribution inside the operands' combined bounding box.

| Thread and runout | STEP entities | Probes inside | Probes outside | Disagreements |
| --- | ---: | ---: | ---: | ---: |
| M8 | 7,494 | 205 | 307 | 0 |
| M12 | 7,494 | 253 | 259 | 0 |
| M8 starting on the shank | 8,326 | 205 | 307 | 0 |
| M12 starting on the cone | 7,174 | 256 | 256 | 0 |

The [recorded checks](checks/helical-csg.json) include the OCCT operand volumes and areas. The verifier runs independently of the conformance suite and does not affect its scores.

