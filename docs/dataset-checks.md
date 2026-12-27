# CADEvolve and Zero-To-CAD

[BRep Bench issue 196](https://github.com/bmander/brep-bench/issues/196) suggests using generated models to discover edge cases. These are separate local experiments on Garnet 0.3.0. Neither contributes to the BRep Bench or Springcraft totals. The checks never execute downloaded CadQuery programs. Only adapters and aggregate reports are included.

## CADEvolve

The [pinned CADEvolve archive](https://huggingface.co/datasets/kulibinai/cadevolve/blob/7543a3c1103b72c71f40ec71d6cacd1a50a77a16/README.md) from kulibinai is marked Apache-2.0. Two digest-checked 1 MiB windows yielded 261 C-core and 460 P-core programs with 719 distinct source digests. Consecutive programs can share generators. These samples cannot estimate a corpus-wide pass rate.

* [Individual features](datasets/cadevolve.json) passed 758 of 758 checks across 134 C-core rows. Literal dimensions yielded 229 sizes across 94 boxes, 68 spheres, 285 circular extrusions and 311 rectangular extrusions. Each isolated primitive must pass validity, volume and area checks against closed forms at relative tolerance 10⁻⁹. The check discards placement and surrounding operations. No P-core inputs qualified.
* [Complete circular extrusions](datasets/rings.json) passed 9 of 9 checks. The static reader accepts only a literal XY workplane, one circle or two concentric circles, one extrusion and a final result assignment. It preserves the origin and symmetric extrusion convention. Garnet uses a cylinder for the disk and a coaxial cut for the eight rings. Independent formulas check area, volume, centroid, bounds, topology and validity. These nine include the disk from the feature experiment. They leave 712 programs outside the whole-design comparison.

The dataset supplies no independent STEP result in those windows. Agreement with the formulas leaves equivalence to a CadQuery run untested.

## Zero-To-CAD

The [ADSKAILab Zero-To-CAD-100k dataset](https://huggingface.co/datasets/ADSKAILab/Zero-To-CAD-100k/blob/48bcf0a8c6fbfb47a27f5662007c24dff8d754ae/README.md) is marked Apache-2.0. The [report](datasets/zero-to-cad.json) covers every row of the smallest test shard, selected by file size.

| STEP representation | Files | Topology accepted | Editable transfers |
|---|---:|---:|---:|
| Ordinary solids | 125 | 116 | 0 |
| Solids with voids | 11 | 10 | 0 |
| Surface models without a solid root | 2 | 0 | 0 |

The lexical count matched the 5,789 source faces. All 126 successful inspections matched the source counts for solids and faces, covering 5,466 faces. Seven solid files failed the opposite-use check and three failed the connected vertex fan check. These diagnostics alone cannot determine whether a source is invalid.

**No editable transfers succeeded.** First diagnostics were 71 surface curves, 31 off-grid coordinates, 14 curved surfaces, 11 solids with voids, nine topology errors and two absent solid roots. No volume or round-trip comparisons were possible. The most common reader gap is resolving a STEP surface curve into its 3D curve and associated parametric representations.

## Reproduce in Linux or WSL

Start at the repository root with a built native binary, Python 3.11+ and PyArrow 27.0.0 for Parquet. The scratch directory holds the samples. The scripts pin source revisions and verify downloads before parsing.

~~~sh
root="$PWD"
exe="$root/bin/garnet-linux-x86_64"
cq="$root/tools/datasets/cadevolve"
ztc="$root/tools/datasets/zerotocad"
mkdir -p .blood/datasets
cd .blood/datasets
python3 "$cq/adapter.py"
python3 "$cq/feature_audit.py" sample.jsonl --exe "$exe" --out features.json
python3 "$cq/rings.py" sample.jsonl --exe "$exe" --out rings.json
python3 "$ztc/sample_zerotocad.py" zero
python3 "$ztc/check_steps.py" zero --exe "$exe" --report zero.json
~~~
