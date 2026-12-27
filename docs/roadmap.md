# What to build next

## 1. Remove the largest transfer bottlenecks

The first 246 CADFS files produced 106 grid rejections and 45 single-shell rejections. These are first failures and may conceal others. Record all independent blockers per part before estimating gains. Carry source values as decimal significands and exponents with explicit length units. Preserve the source geometry and record conversion residuals. Introduce a part-local frame for large offsets and a checked wider arithmetic path for large spans. Refuse unresolved decisions with a witness and the involved entity IDs.

For the next release, require exact behavior on the current integer corpus, no coordinate shifts outside declared per-entity budgets, correct handling of inch and SI conversions, and independent measurements for the three NIST inputs. Distinguish representation uncertainty, vertex tolerance, fitting error and display tessellation error. A loose import setting must never become a global Boolean tolerance.

## 2. Transfer edit history into a useful sketch modeler

The [CADFS feature inventory](validation.md) puts line segments, circles, arcs and extrusions first. Add oriented planar arrangements with coincident segments, tangencies, nested loops and exact containment decisions. Extrude into planes and cylinders with both model-space curves and parameter-space trims. Introduce a constraint graph with dimensioned values, rank diagnostics and stable references. Compare changes after perturbing one dimension, then restore it and check the original geometry.

Build a declarative adapter for a narrow, documented FeatureScript subset. Keep selection queries and feature provenance. Record the first unsupported operation. Track feature replay, topology reconstruction and final-shape comparison separately. Reserve disjoint model families for held-out evaluation.

## 3. Make trimmed surfaces reliable

Store analytic and NURBS surfaces with bounded parameter domains, oriented coedges, separate 3D and 2D curves and seam records. Add derivatives and interval enclosures to the existing evaluator. Start the intersection library with analytic pairs. For harder intersections, subdivide with conservative bounds, isolate crossings and verify residuals against both surfaces. Report persistent tangency, overlap and unresolved cases explicitly.

A Boolean edit should gather candidate pairs with a spatial index, build and classify local arrangements, sew matched boundaries, validate shell containment and publish a result only after all checks pass. Keep the current integer algorithm as an independent oracle on its domain. Replace the dense grid on large orthogonal workloads with a sparse sweep and compare both implementations cell by cell on small cases.

## 4. Compete on engineering workflows

* **Persistent references.** Store split, merge and deletion provenance. In ambiguous cases present candidates and preserve the original reference. Measure reference survival across dimension sweeps and undo/redo.
* **Local edits.** Rebuild only affected faces and neighbours. Track invalidation by feature, geometry version and tolerance budget. Verify incremental and clean regeneration agree.
* **Blends and shells.** Start with constant-radius planar fillets and chamfers. Address corner transitions, vanishing edges and offset self-intersections before variable-radius blends.
* **Determinism and performance.** Use compact typed handles with generation counters, immutable snapshots and operation-local scratch storage. Separate parallel pair discovery from deterministic topology commits. Benchmark single-thread latency, memory, reuse and multicore throughput separately.
* **Actionable failures.** Keep minimal failing operands, units, entity IDs, error bounds and repair history. Make repairs explicit and reversible. Avoid claiming success when a body lost a hole, an inner shell or an instance placement.

## Evidence required for a superiority claim

Use the [comparison protocol](comparison.md) on the same machine and the same in-memory operands with a licensed Parasolid integration. Publish unsupported cases and false successes alongside latency. Keep translator results separate. The strongest early claim to pursue is a narrow win on regularized orthogonal edits close to contact. A general replacement requires evidence across curved solids, import/export, direct editing, assemblies, performance and reliability on held-out production models.
