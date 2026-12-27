# Rebuilding a native feature history

[Open the live browser](http://127.0.0.1:8743/bench#history) or [explore the catalog offline](scoreboard.html#history). Drag the solid to rotate it. The example includes native previews for all six solid stages. The four housing histories include all 67 step previews offline. The live browser can load cached geometry for other steps and request a new preview during a rebuild. A preview is optional and limited to 96,000 triangles. In the live browser select a step, edit its JSON and click **Rebuild through here**. **STEP** exports that stage. **JSON** downloads the editable program, including later steps. Edits are local to this tab. The offline page shows recorded measurements and can download the program for command-line use.

Open [the editable part](../examples/feature-tree.json), [its dependency list and measures](../examples/feature-steps/timeline.json) or [the final STEP solid](../examples/feature-steps/result.step). Use Python 3.11 or later in Linux or WSL from the Garnet directory.

```sh
chmod +x bin/garnet-linux-x86_64
python3 -B tools/feature_tree.py examples/feature-tree.json --out /tmp/stock --through diagonal
python3 -B tools/feature_tree.py examples/feature-tree.json --out /tmp/longer --set neck=11 --save-steps
```

The first command stops after cutting the diagonal. The second replays the entire design after resetting the document. It writes each intermediate solid to a STEP file along with the final result and a timeline. Omit `--out` to inspect native results without requiring STEP support for every shape.

| Feature | Input and operation | Output |
|---|---|---|
| footprint → base | Extrude a 40 × 30 mm rectangle by 12 mm | [14,400 mm³](../examples/feature-steps/base.step) |
| diagonal | Chamfer the far vertical edge by 4 mm | [14,304 mm³](../examples/feature-steps/diagonal.step) |
| socket → lug | Pick a point on the chamfer, query its actual normal and extrude a 6 × 3.6 mm rectangle in that direction | [151.2 mm³](../examples/feature-steps/lug.step) |
| joined | Unite the lug and the chamfered base | [14,455.2 mm³](../examples/feature-steps/joined.step) |
| keyway → machined | Cut an [8 × 6 mm tool](../examples/feature-steps/keyway.step) through the joined body | [13,879.2 mm³](../examples/feature-steps/machined.step) |

Increasing the neck from 7 to 11 mm adds 86.4 mm³, giving 13,965.6 mm³. Input lengths use millimeters and angles use radians.

See the [74 STEP checks](feature-step-audit.json), [13 contour re-extrusions](recheck-pluck.json) and [Boolean histories](chain-integrals.md). The STEP checks used Open Cascade to read every root, inspect solid validity and orientation, and check for positive volume. They cover seven files from this example, including a duplicate final export, plus 63 direct edit and Boolean files, a rounded L prism and three [NIST parts](nist-constructions.md).

The browser address includes the selected history and step. For example, inspect [the reverse cut at a tangent bore](http://127.0.0.1:8743/bench#history/touching-curved-profiles-aac09ee1f9c24e1d/007-difference) or [the first round in a three-step build](http://127.0.0.1:8743/bench#history/chain-top-loop-after-corners-2e5720bd7405f7c3/002-fillet). The address reopens the recorded input. Download JSON to save your edits.

## Rounded S

[Open the native history](http://127.0.0.1:8743/bench#history/Rounded%20S/round) or [download the three steps](../examples/rounded-s-history.json). The sketch joins two cubic B-splines to straight end walls with four tangent arcs of radius 3 mm. The rail extrudes 14 mm. A 2 mm fillet follows the upper rim. Its pick height uses the same parameter as the extrusion. Change `height` and `radius` together, then rebuild through `round`. The native history supports measurements. Preview and STEP are unavailable on this path. The [separate gallery example](http://127.0.0.1:8743/#rounded-s) uses the profile evaluator and rounds both rims.

For a simple smooth loop of area A and perimeter P, the inward offset at u has perimeter P − 2πu and area A − Pu + πu² while the offset stays regular and injective. This follows by integrating the signed curvature around one turn and then integrating perimeter with respect to inset. For the round of radius r, use u = r(1 − cos θ) as the height rises by r sin θ. Integrating the removed cross section from θ = 0 to π/2 gives a volume loss Pr²(1 − π/4) − πr³(5/3 − π/2). Integrating the new perimeter against arc length r dθ and including the smaller cap gives a surface area change −Pr(2 − π/2) + πr²(3 − π). These formulas check the rim relative to the unfilleted stock. They do not verify the input sketch independently.

[Three numerical checks](rounded-s-check.json) cover the default and two edited histories. Reproduce them from the Garnet directory.

```sh
python3 -B tools/verify_s_rail.py
python3 -B tools/feature_tree.py examples/rounded-s-history.json --set height=18 --set radius=1
```

## Editing and picking

Nodes run in order. Refer to existing features by ID in `s`, `a`, `b`, `target`, `tools`, `solids` and `sketch`. A split exposes named outputs with suffixes such as `.0`. A string starting with a dollar sign reads a parameter. Polygon loops close automatically. A sketch can instead supply native profile segments, including rational conics, splines, arcs and lines.

For a sketch on an earlier solid, give the parent body, a point in the face interior and a reference direction. The kernel supplies the face normal. The reference direction projected onto the tangent plane becomes the local x axis. A sharp edge with an ambiguous normal cannot anchor the sketch. The optional `search` distance limits how far the pick can move. The `normal` vector checks the orientation of the new face. For example, setting bevel to 5 and neck to 9 moves the sketch and gives 13,868.4 mm³. These guards do not guarantee a persistent face identity. A change that moves or replaces the face may require a new pick. The rebuild stops at the first failing operation and prints its name. Use a new output directory for each revision.

See the [long and randomized Boolean programs](boolean-replay.json) for the operation counts per case. These histories use the default session.

## Replaying Springcraft cases

The [compressed catalog](histories.jsonl.gz) contains one JSON document per line. See [replay counts](histories.json) and the [source license](BRep-Conformance-MIT.txt). To inspect and modify a three-operation sequence, run

```sh
python3 -B tools/feature_tree.py docs/histories.jsonl.gz --case chain-top-loop-after-corners-2e5720bd7405f7c3 --extract /tmp/chain.json
python3 -B tools/feature_tree.py /tmp/chain.json --through 002-fillet
python3 -B tools/feature_tree.py /tmp/chain.json
```

Each program records successful modeling commands from a passing case. Identical calls share a node. A case may contain several branches, alternative build orders or independent reference constructions. The final node is the default export. Select a different one with `--through`. A roundtrip node writes and reopens STEP at replay time. Replaying verifies native checks, volume and area for each constructed solid. The original conformance runner evaluates the additional benchmark assertions separately. Regeneration uses the packaged kernel with no stored query answers.

The catalog omits external STEP inputs, empty histories, rejection cases and incomplete replays. It covers the Springcraft suite. BRep Bench uses separate Blood recipes and does not provide editable histories for every case. The web gallery uses a separate [history format](history.md).

## Comparing saved steps

Run `python3 -B tools/replay_catalog.py` to rebuild every packaged program with the native executable. It checks dependency records, solid IDs, validity, area and volume. The [second replay](history-measures.json) covered 47,135 intermediate solids in 4,809 programs. The catalog contains 47,105 operations because a split can produce multiple solids. To check only the long Boolean sequences, add `--family long-chains --family random-chains`. Comparing the saved measurements checks repeatability. Independent geometric correctness still requires separate tests.

## Reproducing the catalog

Build the pinned runner following [the benchmark instructions](benchmarks.md). Set RUNNER to its executable and NIST to the fixture directory. Record into an empty file with a single runner thread so that case order is preserved.

```sh
trace=$(mktemp)
"$RUNNER" --adapter "python3 -B tools/record_tree.py $trace ./bin/garnet-linux-x86_64" --threads 1 --nist "$NIST" --out /tmp/replay.json
python3 -B tools/catalog.py "$trace" /tmp/replay.json /tmp/histories.jsonl.gz
```

## Housing histories

[Preview audit](housing-previews.json) · [Geometry limits](operation-limits.md)

These replays retain construction branches and Boolean tools. Select any step in the live browser to inspect the inputs, parents, area and volume. A preview or STEP download requires corresponding support for that intermediate shape.

- [Enclosure](http://127.0.0.1:8743/bench#history/part-housings-enclosure-860a78053752c7da)
- [Gearbox](http://127.0.0.1:8743/bench#history/part-housings-gearbox-2d06da33d709209a)
- [Motor Mount](http://127.0.0.1:8743/bench#history/part-housings-motor-mount-d732d916fc5aa57d)
- [Pillow Block](http://127.0.0.1:8743/bench#history/part-housings-pillow-block-b59d500973fa2ba8)
