"""Regenerate the offline gallery from the released models and Blood histories.
Run from the Garnet directory with cadquery-ocp and NumPy installed.
"""
from pathlib import Path
import numpy as np
import base64, json, os, re, struct, subprocess, tempfile
from brep import build, checked, properties, TopoDS, TopAbs_FACE
from check import unique, inspect, triangulate, load_obj

examples = Path("examples/profiles")
engine = (["wsl.exe", "--exec"] if os.name == "nt" else []) + ["./bin/garnet-linux-x86_64"]
scenes = [
 ("s-curve", "Filleted S profile", [
    ("Spline extrusion", "Two cubic Bézier rails, closed by two straight segments. Extrusion depth 14 mm."),
    ("Round both rims", "The top and bottom perimeter edges carry a 3 mm fillet.")]),
 ("chain", "Machined pedestal", [
    ("Plate", "A 94 × 60 × 26 mm block provides the first support."),
    ("Raise hub", "A 32 mm circular profile joins the plate on its top datum."),
    ("Round hub", "The top rim uses a 2.5 mm radius."),
    ("Blend hub root", "The seam where the hub meets the plate gets a 2.5 mm fillet."),
    ("Extrude pin", "A 13 mm diameter pin rises from the hub’s top plane."),
    ("Round pin", "Select the pin’s top rim and set its radius to 1.5 mm."),
    ("Blend pin root", "Round the connection to the hub."),
    ("Chamfer plate", "Cut a 15 mm chamfer along the upper right edge of the original plate."),
    ("Reuse pin profile", "Extrude the pin profile again along the chamfer’s 45° normal."),
    ("Blend angled root", "Round the circular junction on the bevel."),
    ("Round angled rim", "Select the inclined boss’s outer rim."),
    ("Bore into boss", "Cut a 6.5 mm diameter blind hole along the boss axis."),
    ("Soften bore lip", "Round the opening with a 0.7 mm fillet.")]),
 ("carved","Intersecting ports",[
    ("Sphere", "A 90 mm sphere establishes the stock."),
    ("S channel", "A curved through-channel crosses the sphere with a 1.2 mm seam radius."),
    ("Rectangle cut", "An inclined rectangular passage crosses the first channel."),
    ("Circular bore", "A third oblique cut joins the openings with a 1.8 mm seam radius.")]),
 ("fused","Three-axis joint",[
    ("Round hub", "Start with a 54 mm diameter hub and 4 mm rim fillets."),
    ("Inclined brace", "A rectangular extrusion crosses the hub. Blend the joining seam at 2.2 mm."),
    ("Cross bar", "Fuse an oblique circular extrusion and round its intersections at 2.2 mm.")]),
 ("carved-cube","Cube with crossing channels",[
    ("Cube", "Start with an 80 mm cube."),
    ("Cut S profile", "Cut the same S-profile tool used on the sphere."),
    ("Cross the channel", "Intersect it with the rounded rectangular passage."),
    ("Add inclined bore", "The third through-cut meets both earlier openings.")]),
 ("crossing","Joined cutting tools",[
    ("S extrusion", "Remove the stock and start with the spline tool."),
    ("Fuse passage", "Use the former rectangular cutter as positive material."),
    ("Fuse cylinder", "Join the same inclined cylinder and blend the new intersection seams.")]),
]

# Single-stage views load validated STEP data, including CAD-only operations.
finals = [
 ("rounded-s","S with rounded corners","Four corners and two rims","Close the two cubic rails with straight ends. Round all four junctions at 3 mm, then round both rims at 2 mm."),
 ("ribbon","Ribbon","Circle to rounded S","A 34 mm round inlet becomes an 80 mm S profile with four 3 mm corner radii."),
 ("bloom","Bloom","Circle to organic","The circular inlet opens into an offset three-lobed profile. Curvature is continuous across all wall seams."),
 ("surge","Surge","Two offset organic profiles","A narrow inlet and a tall outlet use different harmonic contours. All 20 wall seams meet the sampled G2 criteria."),
 ("crown","Crown","S to organic","A rounded spline strip opens into an irregular, offset lobed outlet."),
 ("nozzle","Nozzle","Rectangle to ellipse","The four sharp inlet corners fade into an elliptical outlet."),
 ("flare","Flare","Rounded box to rounded S","A rounded rectangle flows into a spline strip between two straight collars."),
 ("cadfs-loft","CADFS transition","Two real sketch profiles","A rounded square opens to a waisted section. Adapted from CADFS 00850212 and 00854970 by Pyatov et al., CC BY 4.0. See the included credits."),
 ("cadfs-rescued","CADFS realigned","Changed seam correspondence","The first correspondence folded. These same sections use seams 1 and 2. Adapted from CADFS 00850510 and 00851010 by Pyatov et al., CC BY 4.0."),
 ("flower","Four-petal pocket","Rational spline pocket","Eight weighted cubic spans define the recess. A 1.3 mm floor fillet and 1.5 mm lip blend complete the cut."),
 ("bloom-through","Bloom coupling","Six cap-based operations","Reuse the outlet wire to form a flange. Add a filleted hub, a through-port, six recessed fasteners and an inlet lip."),
 ("nozzle-full","Twin-port nozzle","Ten cap-based operations","Extend both ends, round the flanges, drill the mounting pattern and raise two counterbored bosses."),
 ("trefoil","Trefoil manifold","Ported harmonic flange","Three blended pads reuse one elliptical slot. A radial oil port meets the scalloped through-bore."),
 ("bloom-socket","Bloom pedestal","Loft on a plate","Join a changing section to a rounded base, blend the junction and cut a socket into the offset outlet."),
 ("duct","Hollow lobed duct","Transition inside a transition","Reuse the two end profiles for flanges. Cut a second loft through the core and drill the mounting pattern."),
 ("cadfs-notch","CADFS notch","Notch to rectangle","Split one rectangle edge into five segments to accommodate the notch. Adapted from CADFS 00854205 and 00857877 by Pyatov et al., CC BY 4.0."),
 ("cadfs-arc","CADFS arcs","Matched rational arcs","Preserve the original end arcs by subdividing in homogeneous coordinates. Adapted from CADFS 00859615 and 00856987 by Pyatov et al., CC BY 4.0."),
 ("vent","Sculpted vent","Oblique transition cut","An S-shaped inlet changes into a lobed outlet inside a sphere. The two openings receive seam fillets."),
]

def packed(points, tris):
    raw = struct.pack("<II", len(points),len(tris))+points.astype("<f4").tobytes()+tris.astype("<u4").tobytes()
    return base64.b64encode(raw).decode("ascii")

def generate(folder):
    result = []
    for key,title,labels in scenes:
        h = json.loads((examples / (key+".json")).read_text(encoding="utf-8-sig"))
        assert len(h["features"]) == len(labels)
        record = {"title":title, "steps":[]}
        for i,(name,desc) in enumerate(labels,1):
            print(key,i,flush=True)
            if i == len(labels):
                shape, faces, meta = inspect(Path("examples/models")/(key+".step"))
                assert meta["valid"] and meta["solids"] == 1
                vol = meta["volume_mm3"]
            else:
                src, dest = folder/"source.json", folder/"plan.json"
                src.write_text(json.dumps(dict(h,stop=i)))
                subprocess.run([*engine, "--resolve",src.as_posix(),dest.as_posix()],check=True)
                shape = checked(build(json.loads(dest.read_text())), key)
                faces = unique(shape, TopAbs_FACE, TopoDS.Face)
                vol = properties(shape)["volume_mm3"]
            xyz,idx = triangulate(shape,faces,0.035,0.16)
            record["steps"].append(dict(name=name,description=desc,volume=vol,mesh=packed(xyz,idx),
                                        id=h["features"][i-1]["id"],ids=f"{len(faces)} CAD faces",shells=1))
        result.append(record)
    for key,title,name,desc in finals:
        print(key,flush=True)
        shape,faces,meta = inspect(Path("examples/models")/(key+".step"))
        assert meta["valid"] and meta["outward"] and meta["solids"] == 1
        if key=="duct":
            data = Path("examples/meshes/duct.bin").read_bytes()
            n,m = struct.unpack_from("<II",data)
            xyz = np.frombuffer(data, "<f4",count=n*3,offset=8).reshape(n,3)
            idx = np.frombuffer(data, "<u4",count=m*3,offset=8+n*12).reshape(m,3)
        else:
            xyz,idx = triangulate(shape,faces,0.035,0.16)
        result.append(dict(title=title,steps=[dict(name=name,description=desc,
                          volume=meta["volume_mm3"],mesh=(base64.b64encode(data).decode("ascii") if key=="duct" else packed(xyz,idx)),id=key,
                          ids=f"{len(faces)} CAD faces",shells=1)]))
    for key,title in [("sphere","Sphere cuts"),("box","Block cuts"),("inverse","Inverted cutters"),("radial","Radial joins")]:
        src = examples / (key+".json")
        dest = folder / "native.obj"
        stats = subprocess.check_output([*engine, "--mesh",src.as_posix(),dest.as_posix()],text=True)
        vol = float(re.search(r"volume: ([^,]+)",stats)[1])
        shells = int(re.search(r"shells: (\d+)",stats)[1])
        xyz, idx = load_obj(dest)
        result.append(dict(title=title+" · seed 0",steps=[dict(name="Native field preview",
            description="Blood implicit mesh at 1.25 mm pitch. Open the live editor to change individual dimensions.",
            mesh=packed(xyz,idx),volume=vol,shells=shells,id=key)]))
    return result

if __name__ == "__main__":
    Path(".blood").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=".blood") as d:
        parts = generate(Path(d).resolve().relative_to(Path.cwd().resolve()))
    template = Path("tools/gallery.template.html").read_text(encoding="utf-8")
    template = template.replace("/*GARNET_LOD*/",Path("tools/lod.js").read_text(encoding="utf-8"))
    data = json.dumps(parts,separators=(",",":")).replace("<","\\u003c")
    Path("gallery/studio.html").write_text(template.replace('"REPLACE_DATA"',data),encoding="utf-8")
