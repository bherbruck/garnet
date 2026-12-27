# Finite proofs in Garnet

Blood 0.0.24 explored **15 finite models** using its [verification package](https://github.com/anomalyco/blood/tree/41b020de0f8213cccfbd1d538d937ca0eb4b9c1a/pkg/verify). Every model required a `Proved` verdict and exact counts for reachable states and generated transitions. A bounded, sampled or inconclusive exploration fails these tests. Two additional tests introduce a defect and require a counterexample.

| Native operation | Models | States | Transitions | Scope of the proof |
|---|---:|---:|---:|---|
| [STEP frames](../src/exchange/step_proof_tests.blood) | 1 | 24 | 48 | Rolls and folds reach every ordered pair of perpendicular signed axes. The encoded normal must equal the independent cross product. |
| [Topology](../src/core/topology_proof_tests.blood) | 2 | 794 | 2,980 | All subsets and windings of six cube faces, plus disjoint cubes and each possible single vertex weld. Check adjacency, shell count, Euler characteristic and fan errors. |
| [Booleans](../src/operations/boolean_proof_tests.blood) | 2 | 375 | 2,949 | Five-slab occupancy under four Boolean operations, plus 343 relative cube translations. Check mass, components and classifications at coincident or pinched boundaries. |
| [Box blends](../src/fullblend/blend_proof_tests.blood) | 1 | 1,885 | 1,884 | All 1,728 ordered midpoint triples on one 8 × 10 × 12 box. Check the shared vertex and, for valid corners, trim radii, slope and setback for radii 1, 2 and 3. |
| [Predicates](../src/robust/robust_proof_tests.blood) | 3 | 930 | 5,178 | Ordered triples on a 3 × 3 lattice, queries at three scales, and all 120 permutations of five rows in a translated sphere predicate. |
| [Editing and handles](../src/session/session_proof_tests.blood) | 2 | 100 | 290 | Prefix edits to one three-feature history, including broken links. Handle lifetime and constructive mode through resets with up to four allocations. |
| [Splines](../src/spline/spline_proof_tests.blood) | 3 | 4,720 | 13,624 | Span selection for 16 degrees with varying knot multiplicities. Rational patch evaluation on a 25-point grid and quadratic refinement at nine parameters. |
| [Body composition](../src/field/composition_proof_tests.blood) | 1 | 64 | 384 | Parent, stock, local tool and final cutter membership, with independent local and combining operations. Compare the scalar field and sampled grid to Boolean logic away from boundaries. |
| **Total** | **15** | **8,892** | **27,337** | Summed across independent graphs. |

The negative controls reverse one STEP winding and swap two trim radii. Each must yield `Violated`. Counts exclude both controls. The proofs apply to the encoded domains. In particular, the spline grids leave intermediate parameter values open, and the box proof leaves curved supporting surfaces open. The [continuous G2 argument](g2-convexity.md) and [20 sampled mesh checks](verify-corner.json) provide separate evidence.

## Run the checks

The [lockfile](../package.lock) pins `verify` as a test dependency. The production binary remained byte-identical after adding the proofs.

~~~sh
blood pkg fetch
blood check --frozen
blood test --release --frozen
blood test --engine vm --frozen src/*/*proof_tests.blood
blood test --release --engine native --frozen src/*/*proof_tests.blood
python3 tools/verification_inventory.py
~~~

The [inventory](verification-inventory.md) counts source declarations. It flags directories without a local model so contributors can identify remaining gaps. Cross-directory calls can exercise code outside the model's own directory. See the [inventory script](../tools/verification_inventory.py) for its parsing limits.
