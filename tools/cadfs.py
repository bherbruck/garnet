"""Fetch selected, unchanged CADFS STEP members and optionally measure with Open CASCADE.

CADFS by Vladislav Pyatov, Gleb Bobrovskikh, Saveliy Galochkin, Nikita Boldyrev,
Oleg Voynov, Alexander Filippov, Gonzalo Ferrer, Peter Wonka and Evgeny Burnaev
(CVPR 2026). https://huggingface.co/datasets/VladPyatov/CADFS
Dataset license CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from urllib.request import Request, urlopen
import zlib

REV = "dd76a9b891a6921815fd13c0452afb2d61e5f833"
URL = f"https://huggingface.co/datasets/VladPyatov/CADFS/resolve/{REV}/cadfs/dataset/step.zip"
SIZE = 404_505
DIGEST = "908fa99e910c0f87826739bd4cbba95a39c45213918c8cc252e2db6cb40b30ad"

# Local ZIP header offsets in the digest-pinned prefix. No central directory
# required and no file names supplied by the archive are used as output paths.
OFFSETS = {
    "00569562": 179109, "00562457": 223791, "00569698": 373716, "00565798": 176575,
    "00565554": 369393, "00568947": 400981, "00567694": 111739,
    "00560320": 131, "00565234": 2760, "00563641": 5762,
}


def fetch(folder):
    request = Request(URL, headers={"Range": f"bytes=0-{SIZE - 1}", "Accept-Encoding": "identity"})
    with urlopen(request, timeout=60) as response:
        if response.status != 206 or response.getheader("Content-Range") != f"bytes 0-{SIZE-1}/7448943349":
            raise ValueError("Expected a bounded range response, aborted before reading body")
        prefix = response.read(SIZE + 1)
    if hashlib.sha256(prefix).hexdigest() != DIGEST:
        raise ValueError("CADFS archive prefix digest mismatch")
    folder.mkdir(parents=True, exist_ok=True)
    for name, offset in OFFSETS.items():
        sig, _, flags, method, _, _, crc, size, length, n, extra = struct.unpack_from(
            "<4s5H3I2H", prefix, offset
        )
        pos = offset + 30
        member = f"step/0056/{name}.step"
        if (sig, flags, method) != (b"PK\x03\x04", 0, 8) or prefix[pos:pos+n] != member.encode():
            raise ValueError(f"Unexpected ZIP header at {offset}")
        pos += n + extra
        data = zlib.decompress(prefix[pos:pos+size], -15)
        if len(data) != length or zlib.crc32(data) != crc:
            raise ValueError(f"Corrupt member {member}")
        path = folder / f"{name}.step"
        if path.exists():
            if path.read_bytes() != data:
                raise FileExistsError(f"Refusing to overwrite {path}")
        else:
            with path.open("xb") as stream:
                stream.write(data)


def measure(path):
    import OCP
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError(f"Cannot import {path}")
    shape = reader.OneShape()

    def count(kind):
        explorer = TopExp_Explorer(shape, kind)
        number = 0
        while explorer.More():
            number += 1
            explorer.Next()
        return number

    volume, area = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, volume, 1e-9)
    BRepGProp.SurfaceProperties_s(shape, area, 1e-9)
    return {
        "model": path.stem, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "ocp": OCP.__version__, "valid": BRepCheck_Analyzer(shape).IsValid(),
        "solids": count(TopAbs_SOLID), "faces": count(TopAbs_FACE),
        "area_mm2": area.Mass(), "volume_mm3": volume.Mass(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="directory for the ten STEP inputs")
    parser.add_argument("--measure", action="store_true", help="print JSON lines using cadquery-ocp")
    parser.add_argument("--offline", action="store_true", help="use files already downloaded")
    args = parser.parse_args()
    if not args.offline:
        fetch(args.folder)
    for name in OFFSETS:
        path = args.folder / f"{name}.step"
        if not path.is_file():
            raise FileNotFoundError(path)
        print(json.dumps(measure(path)) if args.measure else path)


if __name__ == "__main__":
    main()

