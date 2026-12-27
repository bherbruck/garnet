# Native solid operations

The bundled Blood executable exposes both a one-shot plate exporter and a persistent session. Lengths on these paths are in millimetres. The original integer CSG file format uses micrometres.

## Make a plate

Run from the Garnet folder. On Windows prefix the executable with `wsl.exe --exec`. Use a new destination path. A successful export replaces the destination.

```sh
./bin/garnet-linux-x86_64 --plate examples/rounded-plate.json rounded.step
./bin/garnet-linux-x86_64 --plate examples/slot-plate.json slots.step
```

The [rounding example](../examples/rounded-plate.json) sets four independent corner radii. Order starts at the upper right, then proceeds through the upper left, lower left and lower right, looking down from positive z. A radius of zero retains a corner. A fully consumed side disappears. Open the [rounded solid](../examples/rounded-plate.step) for comparison.

The [pierced plate](../examples/slot-plate.json) uses bores and round-ended slots. A tool has a center, a positive radius and an optional nonnegative half travel along x. Zero travel makes a circle. A slot has total length twice the sum of radius and half travel. The [result](../examples/slot-plate.step) contains planes and cylindrical faces. A circular stock takes a disk radius instead of length and width. Circular stock uses x and y for its center. Rectangular stock uses them for its minimum corner.

These specialized cuts run through the entire stock, stay strictly inside the outer boundary and cannot touch each other. A sweep of tool bounds limits pair comparisons before the exporter builds the trimmed caps. Rounded rectangular stock with bores in the same file is currently unsupported.

## Use the same session as the benchmark

The following example sends one JSON object per line, keeping the process alive across operations. The session owns its handles. The four solids below are immutable. [Open the mixed fillet and chamfer result](../examples/mixed.step). The top and bottom of the box remain planar after the vertical edge treatments.

```python
import json, os, subprocess
from pathlib import Path
cmd = (["wsl.exe","--exec"] if os.name == "nt" else []) + [
    "./bin/garnet-linux-x86_64", "--conformance"
]
with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
    def call(cmd, **args):
        p.stdin.write(json.dumps(dict(cmd=cmd, **args)) + "\n")
        p.stdin.flush()
        result = json.loads(p.stdout.readline())
        if "ok" not in result:
            raise RuntimeError(result)
        return result["ok"]

    print(call("hello"))
    frame = dict(origin=[0,0,0], x=[1,0,0], y=[0,1,0], z=[0,0,1])
    block = call("box", frame=frame, size=[10,12,4])
    fillet = call("fillet", s=block, edges=[[0,0,2]], radius=1)
    mixed = call("chamfer", s=fillet, edges=[[10,0,2]], distance=2)
    assert abs(call("volume", s=mixed) - (468 + 3.141592653589793)) < 1e-9
    assert call("check", s=mixed) == []
    Path("mixed.step").write_text(call("write_step",s=mixed), encoding="ascii")
    again = call("fillet_radii", s=block, edges=[[0,0,2],[10,0,2]], radii=[1,2])
    print(call("inertia", s=again))
    call("reset")
```

The [session protocol](https://github.com/springcraft-ai/brep-conformance/blob/a3d86dc4fd5d0bc3cbc825b92bcbac8c15006269/doc/api.md) specifies each message. The `supports` array means an operation exists for some solids. Operations outside their geometric domain can reply with an error. A check covers the native representation in use. Analytic pair checks cover operand validity and measure consistency, while the grid path also checks manifold incidence.

## Geometric limits

- Orthogonal cells support compatible placements and keep the positions of cutting planes in binary64. A single convex polygon made from lines can be extruded and its parallel edges treated individually. Edge picks are points in the interiors of edges. Crossing or overlapping treatments are restricted.
- Prism sections retain the original corners and their setbacks. This permits independent vertical blends in either order. The mass calculation uses oriented triangles and circular sectors. Whole-box blends use a separate representation, with limits on follow-on editing and export.
- Rotational primitives support selected coaxial operations and rim treatments. The two-operand path also handles selected sphere, cylinder and stock intersections. For equal crossing cylinders away from the ends, the common volume has rhombic slices. Integrating their areas gives 16r³ divided by three times the sine of the axis angle. The four seams are half-ellipses. See the [intersection](../examples/steinmetz-common.step) and [union](../examples/steinmetz-union.step).
- The planar STEP reader, selected analytic STEP reconstruction and topological inspection cover different subsets. The analytic reader requires compatible representations and checks the reconstructed entity graph. General trimmed spline STEP editing and arbitrary chains across representation types remain open.
- The live modeling history and its optional Python CAD companion are separate from this native session. An example succeeding through one path gives no guarantee about the others.

