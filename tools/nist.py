"""Check three pinned NIST samples independently. Run with Python 3.10+, curl and cadquery-ocp."""
from __future__ import annotations

import argparse
import hashlib
import io
import math
from pathlib import Path
import re
import subprocess
import zipfile

URL = "https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip"
SIZE = 13_976_599
MEMBERS = {
    "AP203 geometry only/nist_ftc_07_asme1_rd.stp":
        "a0bc551656780b26d7a0ee1beedbc07d43f41efa092f74f3c2d8383417f04481",
    "nist_ftc_07_asme1_ap242-e2.stp":
        "aa8115c12e12a99cc439477cbfd222916f9ec629fbb3c9002b18e0c264c9a892",
    "nist_stc_07_asme1_ap242-e3.stp":
        "2dddf9b8894bc241f7ffddf3dc4502baa3d49c374e8784039d14b86473d54832",
}


class NistArchive(io.RawIOBase):
    """Expose the pinned ZIP to zipfile through bounded HTTP range requests."""
    pos = 0

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, SIZE)[whence] + offset
        if self.pos < 0:
            raise OSError("Invalid ZIP offset")
        return self.pos

    def read(self, size=-1):
        stop = SIZE if size < 0 else min(SIZE, self.pos + size)
        if self.pos >= stop:
            return b""
        if stop - self.pos > 500_000:
            raise OSError("Unexpected ZIP entry size")
        data = subprocess.check_output([
            "curl", "-fsSL", "--proto", "=https", "--retry", "2",
            "--max-time", "45", "--max-filesize", "500000",
            "--range", f"{self.pos}-{stop-1}", URL,
        ])
        if len(data) != stop - self.pos:
            raise OSError("NIST archive size changed or byte ranges unavailable")
        self.pos = stop
        return data


def fetch(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    paths = [directory / Path(name).name for name in MEMBERS]
    source = None
    try:
        for (name, digest), path in zip(MEMBERS.items(), paths):
            if path.exists():
                content = path.read_bytes()
            else:
                if source is None:
                    source = zipfile.ZipFile(NistArchive())
                info = source.getinfo("NIST-PMI-STEP-Files/" + name)
                with source.open(info) as stream:
                    content = stream.read(2_000_001)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError(f"Unexpected SHA-256 for {path}. Existing files are never replaced.")
            if not path.exists():
                with path.open("xb") as output:
                    output.write(content)
            print("Verified", path, flush=True)
    finally:
        if source is not None:
            source.close()
    return paths


# Context, distance uncertainty entity and value, traced from each B-rep representation
# in the exact files identified above. The AP203 file also has a separate mm context.
METADATA = {
    "nist_ftc_07_asme1_rd.stp": (42, 40, "0.000393700787402"),
    "nist_ftc_07_asme1_ap242-e2.stp": (8, 9, "0.005"),
    "nist_stc_07_asme1_ap242-e3.stp": (19, 18, "0.000196850393701"),
}


def inspect(path):
    from OCP.BRep import BRep_Tool
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f"Cannot parse {path}")
    reader.SetSystemLengthUnit(1.0)
    if not reader.TransferRoots() or reader.SystemLengthUnit() != 1.0:
        raise ValueError(f"Failed to transfer {path} in mm")
    shape = reader.OneShape()

    def parts(parent, kind):
        explorer = TopExp_Explorer(parent, kind)
        while explorer.More():
            yield explorer.Current()
            explorer.Next()

    solids = list(parts(shape, TopAbs_SOLID))
    if len(solids) != 1:
        raise ValueError(f"Expected one solid in {path}, found {len(solids)}")
    body = solids[0]
    valid = BRepCheck_Analyzer(body).IsValid()
    faces = sum(1 for _ in parts(body, TopAbs_FACE))
    tol = max(
        BRep_Tool.Tolerance_s(cast(item))
        for kind, cast in [(TopAbs_VERTEX, TopoDS.Vertex), (TopAbs_EDGE, TopoDS.Edge),
                           (TopAbs_FACE, TopoDS.Face)]
        for item in parts(body, kind)
    )
    surface, volume = GProp_GProps(), GProp_GProps()
    BRepGProp.SurfaceProperties_s(body, surface, Eps=1e-9)
    BRepGProp.VolumeProperties_s(body, volume, Eps=1e-9, OnlyClosed=True)
    area, vol = surface.Mass(), volume.Mass()
    if not all(math.isfinite(v) and v > 0 for v in (area, vol)):
        raise ValueError(f"Invalid mass properties for {path}")
    return valid, faces, tol, area, vol


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Cache directory outside source control")
    parser.add_argument("--report", type=Path, default=Path(__file__).with_suffix(".md"))
    parser.add_argument("--fetch-only", action="store_true", help="Verify files without OCP")
    args = parser.parse_args()
    paths = fetch(args.directory)
    if args.fetch_only:
        return

    import OCP
    from platform import system, python_version
    lines = [
        "# NIST FTC-07 and STC-07 independent import",
        "",
        f"These are Open CASCADE measurements via OCP {OCP.__version__} "
        f"on {system()} with Python {python_version()}. They provide a reference for Garnet. "
        "No Garnet or Parasolid operations are measured here.",
        "",
        f"Each member of the [NIST MBE PMI archive]({URL}) was verified against its pinned SHA-256 digest. "
        "The reader transferred each file into millimetres and located exactly one solid. "
        "Validity refers to BRepCheck_Analyzer on that solid. The face counts compare source "
        "ADVANCED_FACE declarations, source CLOSED_SHELL membership and faces on the transferred solid.",
        "",
        "| File | Valid | Faces, source → shell → solid | Area (mm²) | Volume (mm³) |",
        "|---|---|---:|---:|---:|",
    ]
    metadata = [
        "", "## Source uncertainty and imported tolerances", "",
        "Source values were transcribed from each pinned B-rep context. "
        "One inch equals 25.4 mm. The last column is the maximum tolerance stored on "
        "any vertex, edge or face after transfer. Source uncertainty and imported tolerance "
        "describe different quantities.",
        "",
        "| File | Context → uncertainty | Source (in) | Source (mm) | Max imported (mm) |",
        "|---|---|---:|---:|---:|",
    ]
    valid_all = True
    for path in paths:
        valid, faces, tol, area, volume = inspect(path)
        valid_all &= valid
        records = len(re.findall(rb"#\d+\s*=\s*ADVANCED_FACE\s*\(", path.read_bytes(), re.I))
        shells = re.findall(rb"#\d+\s*=\s*CLOSED_SHELL\s*\(([^;]+);", path.read_bytes(), re.I)
        if len(shells) != 1:
            raise ValueError(f"Expected exactly one shell record in {path}")
        shell_count = len(set(re.findall(rb"#\d+", shells[0])))
        lines.append(f"| `{path.name}` | {'yes' if valid else 'no'} | {records} → {shell_count} → {faces} "
                     f"| {area:.6f} | {volume:.6f} |")
        context, entity, inches = METADATA[path.name]
        metadata.append(f"| `{path.name}` | #{context} → #{entity} | {inches} "
                        f"| {float(inches) * 25.4:.8g} | {tol:.9g} |")
        if path.name.endswith("e2.stp"):
            da = area - 606.626874 * 25.4**2
            dv = volume - 105.34209 * 25.4**3
    lines += [
        "",
        "Adaptive surface and closed-volume integration requested a per-face relative error "
        "of 1e-9. Printed digits aid comparison and do not imply physical accuracy. "
        f"For AP242 edition 2, computed minus declared values are {da:+.6f} mm² "
        f"and {dv:+.6f} mm³ (records #13288 and #13291). "
        "Two faces in each AP242 file lie outside its solid’s closed shell "
        "(#13406 and #13450 in edition 2, #151 and #188 in edition 3). "
        "Validity and similar mass properties alone cannot establish geometric equivalence.",
    ] + metadata + [
        "", "## Reproduce from the project root", "",
        "With curl available and cadquery-ocp 8.0.1.1 installed in the Python environment, "
        "run `python tools/nist.py ../nist-cache`. The first run uses HTTP byte ranges. "
        "Later runs verify and reuse the three files. Use `--fetch-only` to skip OCP "
        "or `--report other.md` to preserve this report.",
    ]
    args.report.write_text('\n'.join(lines) + '\n', encoding="utf-8")
    print("Report:", args.report)
    if not valid_all:
        raise SystemExit("Invalid imported solid")


if __name__ == "__main__":
    main()

