# Garnet verification inventory

Counts describe source sites in sibling *_tests.blood files. A model test contains both verify.spec and assert_proved directly in its body. Helper calls are not traced. Only an executed test can confirm a verdict. A finite model covers its encoded states, transitions and properties. Other geometry in the folder remains unassessed.

The src row holds entry files. Nested directories roll up to the parent subsystem.

| Subsystem | Sources | Test files | Tests | Spec calls | Explorations | Proved | OK | Violated | Model tests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| src | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/bench | 11 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/blends | 1 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/chain | 11 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/change | 35 | 4 | 11 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/conformance | 6 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/core | 6 | 6 | 11 | 2 | 2 | 2 | 0 | 0 | 2 |
| src/direct | 13 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/dispatch | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/edge | 21 | 4 | 11 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/exchange | 10 | 8 | 14 | 2 | 2 | 1 | 0 | 1 | 1 |
| src/extra | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/field | 11 | 13 | 26 | 1 | 1 | 1 | 0 | 0 | 1 |
| src/fullblend | 59 | 7 | 10 | 2 | 2 | 1 | 0 | 1 | 1 |
| src/helix | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/housing | 5 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/imported | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/iso | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/layer | 9 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/loft | 7 | 7 | 13 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/machining | 7 | 2 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/mesh | 4 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/motion | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/operations | 6 | 3 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| src/pair | 34 | 20 | 26 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/path | 10 | 2 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/poly | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/predicates | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/profiles | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/revolution | 126 | 3 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/rimblend | 6 | 2 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/robust | 2 | 3 | 7 | 3 | 3 | 3 | 0 | 0 | 3 |
| src/roundbody | 12 | 2 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/seam | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/session | 45 | 9 | 16 | 2 | 2 | 2 | 0 | 0 | 2 |
| src/spin | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/spline | 1 | 2 | 7 | 3 | 3 | 3 | 0 | 0 | 3 |
| src/swept | 26 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/vessel | 8 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| src/worm | 3 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| Total | 535 | 110 | 221 | 17 | 17 | 15 | 0 | 2 | 15 |

## Model proof tests

- all cube face omissions and reversals classify by plane adjacency (CubeFaceModel) in `src/core/topology_proof_tests.blood#L96`
- every single vertex weld of two cubes splits the fan without breaking edge pairs (VertexWeldModel) in `src/core/topology_proof_tests.blood#L154`
- STEP proof covers every signed frame under rolls and folds (StepWinding) in `src/exchange/step_proof_tests.blood#L52`
- local body edits and final cuts agree with Boolean membership at every truth assignment (ComponentProof) in `src/field/composition_proof_tests.blood#L46`
- blend proof covers all ordered three-edge box selections (BlendSelections) in `src/fullblend/blend_proof_tests.blood#L83`
- CSG proof checks all slab histories against bitset semantics (SlabProof) in `src/operations/boolean_proof_tests.blood#L112`
- CSG proof distinguishes coincident faces, edge welds and vertex pinches (ContactProof) in `src/operations/boolean_proof_tests.blood#L213`
- proof of ordered triangle signs on the complete three by three lattice (PredicateGrid) in `src/robust/robust_proof_tests.blood#L73`
- proof of half space and lifted predicate signs at three binary scales (PredicateGrid) in `src/robust/robust_proof_tests.blood#L120`
- proof of insphere cancellation across every translated row permutation (SphereOrder) in `src/robust/robust_proof_tests.blood#L190`
- editor proof checks every rollback prefix and linked profile after edits (EditModel) in `src/session/session_proof_tests.blood#L68`
- session proof retires stale handles and disables constructive mode on reset (HandleModel) in `src/session/session_proof_tests.blood#L147`
- prove knot insertion preserves active span and one-sided limits (KnotModel) in `src/spline/spline_proof_tests.blood#L71`
- prove rational bilinear evaluation under height and weight edits (PatchModel) in `src/spline/spline_proof_tests.blood#L134`
- prove rational quadratic midpoint refinement preserves the sampled curve (RefinementModel) in `src/spline/spline_proof_tests.blood#L212`

## Expected violations

- STEP proof detects one reversed winding away from the initial face in src/exchange/step_proof_tests.blood#L62
- blend proof catches swapped trim radii at the far vertex in src/fullblend/blend_proof_tests.blood#L96

## Directories with no direct model proof test

- src
- src/bench
- src/blends
- src/chain
- src/change
- src/conformance
- src/direct
- src/dispatch
- src/edge
- src/extra
- src/field/iso
- src/field/transition
- src/helix
- src/housing
- src/imported
- src/iso
- src/layer
- src/loft
- src/loft/transition
- src/machining
- src/mesh
- src/motion
- src/pair
- src/path
- src/poly
- src/predicates
- src/profiles
- src/revolution
- src/revolution/bench
- src/revolution/change
- src/revolution/ctc
- src/revolution/fullblend
- src/revolution/hypoid
- src/revolution/plate
- src/revolution/screw
- src/revolution/solid
- src/revolution/spin
- src/revolution/tumble
- src/revolution/worm
- src/rimblend
- src/roundbody
- src/seam
- src/spin
- src/swept
- src/vessel
- src/worm
