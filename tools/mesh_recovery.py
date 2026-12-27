"""Recover a Garnet history as an audited, approximate binary STL. Python 3.10+."""
from __future__ import annotations

import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "bin" / "garnet-linux-x86_64"
WORK = ROOT / ".blood" / "recovery"
POINT = struct.Struct("<3f")
FACET = struct.Struct("<12fH")
COUNT = struct.Struct("<I")
METRICS = re.compile(
    r"pitch (\S+) mm \| (\d+) triangles \| MeshReport \{ volume: ([^,]+), "
    r"area: ([^,]+), shells: (\d+), euler: (-?\d+) \}"
)


class RecoveryError(ValueError):
    """Retain successful coarser diagnostics when the requested export fails."""

    def __init__(self, message, report):
        super().__init__(message)
        self.report = dict(report, status="failed", error=message)


def _native(source, dest, exe, pitch, refine=False):
    command = ["./" + exe.relative_to(ROOT).as_posix(), "--refine" if refine else "--mesh",
               source.relative_to(ROOT).as_posix(), dest.relative_to(ROOT).as_posix()]
    if os.name == "nt":
        command = ["wsl.exe", "--exec", *command]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60)
    if result.returncode:
        reason = result.stderr.decode(errors="replace").strip()[:800]
        raise ValueError(reason or f"Garnet exited with code {result.returncode}")
    m = METRICS.search(result.stdout.decode(errors="replace"))
    if not m or not dest.is_file() or float(m[1]) != pitch:
        raise ValueError("Missing native mesh or unexpected Garnet mesh report")
    volume, area = float(m[3]), float(m[4])
    if not (0 < volume < math.inf and 0 < area < math.inf and int(m[2]) and int(m[5])):
        raise ValueError("Empty mesh or nonpositive native volume or area")
    return dict(pitch_mm=pitch, triangles=int(m[2]), volume_mm3=volume,
                area_mm2=area, shells=int(m[5]), euler=int(m[6]))


def _cross(a, b, c):
    x, y, z = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    u, v, w = c[0]-a[0], c[1]-a[1], c[2]-a[2]
    return y*w-z*v, z*u-x*w, x*v-y*u


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _encode_obj(obj, stl, count):
    """Accept only Garnet's triangular OBJ subset and re-normalize after rounding."""
    vertices, rounded, unique = [], [], set()
    records = 0
    with obj.open("rb") as src, stl.open("wb") as out:
        out.write(b"Garnet | sampled geometry | millimetres".ljust(80, b" "))
        out.write(COUNT.pack(count))
        for line_no, line in enumerate(src, 1):
            tokens = line.split()
            if not tokens or tokens[0].startswith(b"#"):
                continue
            if len(tokens) != 4:
                raise ValueError(f"Expected three values at OBJ line {line_no}")
            if tokens[0] == b"v":
                xyz = tuple(map(float, tokens[1:]))
                if not all(map(math.isfinite, xyz)):
                    raise ValueError(f"Nonfinite vertex at OBJ line {line_no}")
                point = POINT.unpack(POINT.pack(*xyz))
                if point in unique:
                    raise ValueError(f"Coincident float32 vertices at OBJ line {line_no}. "
                                     "Move the model closer to the origin or adjust pitch.")
                unique.add(point)
                vertices.append(xyz)
                rounded.append(point)
            elif tokens[0] == b"f":
                i, j, k = (int(value)-1 for value in tokens[1:])
                if min(i, j, k) < 0 or max(i, j, k) >= len(vertices):
                    raise ValueError(f"Invalid index at OBJ line {line_no}")
                a, b, c = rounded[i], rounded[j], rounded[k]
                normal = _cross(a, b, c)
                size = math.hypot(*normal)
                original = _cross(vertices[i], vertices[j], vertices[k])
                if not size or not _dot(normal, original) > 0:
                    raise ValueError(f"Float32 rounding collapsed or flipped OBJ face at line {line_no}")
                out.write(FACET.pack(*(x/size for x in normal), *a, *b, *c, 0))
                records += 1
            else:
                raise ValueError(f"Unexpected OBJ record at line {line_no}")
        if records != count:
            raise ValueError("OBJ triangle count differs from the native report")
        out.flush()
        os.fsync(out.fileno())
    return len(vertices)


def _audit_stl(path):
    """Rebuild incidence from actual binary coordinates, using exact float32 equality."""
    index, points = {}, []
    # Each corner links to the previous use of its origin vertex. Index 0
    # denotes the end of a list, so the linked-list offsets are one-based.
    heads, links, corners = array("I"), array("I"), array("I")
    digest = hashlib.sha256()
    areas = array("d")
    with path.open("rb") as stream:
        head = stream.read(84)
        if len(head) != 84:
            raise ValueError("Truncated binary STL")
        digest.update(head)
        count, = COUNT.unpack_from(head, 80)
        if count == 0 or path.stat().st_size != 84 + FACET.size * count:
            raise ValueError("Invalid binary STL length or face count")
        while chunk := stream.read(4096 * FACET.size):
            digest.update(chunk)
            for row in FACET.iter_unpack(chunk):
                a, b, c = row[3:6], row[6:9], row[9:12]
                normal = _cross(a, b, c)
                length = math.hypot(*normal)
                if not (0 < length < math.inf and _dot(row, normal) > 0.999999 * length):
                    raise ValueError("Degenerate or misoriented STL facet")
                areas.append(length * 0.5)
                for p in (a, b, c):
                    v = index.get(p)
                    if v is None:
                        v = len(points)
                        index[p] = v
                        points.append(p)
                        heads.append(0)
                    links.append(heads[v])
                    corners.append(v)
                    heads[v] = len(corners)
    del index

    # At v each oriented face (v,u,w) contributes an arc u -> w. Requiring
    # all arcs to form one cycle verifies opposite edge mates and rejects a
    # pair of closed shells touching at only one vertex.
    seen = bytearray(len(points))
    components = []
    for root, origin in enumerate(points):
        if seen[root]:
            continue
        seen[root] = 1
        queue = array("I", [root])
        contributions = array("d")
        for v in queue:
            link = {}
            cursor = heads[v]
            while cursor:
                h = cursor - 1
                cursor = links[h]
                local = h % 3
                u = corners[h + 1 if local != 2 else h - 2]
                w = corners[h + 2 if local == 0 else h - 1]
                if u in link:
                    raise ValueError(f"Repeated directed STL edge at vertex {v}")
                link[u] = w
                if not seen[u]:
                    queue.append(u)
                    seen[u] = 1
                if not local:
                    a = points[v]
                    n = _cross(a, points[u], points[w])
                    contributions.append((a[0]-origin[0])*n[0] +
                                         (a[1]-origin[1])*n[1] +
                                         (a[2]-origin[2])*n[2])
            start = x = next(iter(link))
            while x in link:
                x = link.pop(x)
            if x != start or link:
                raise ValueError(f"Open edge or disconnected STL fan at vertex {v}")
        signed = math.fsum(contributions) / 6
        if not math.isfinite(signed) or signed == 0:
            raise ValueError("A shell has zero or nonfinite signed volume")
        bounds = [[f(points[v][axis] for v in queue) for axis in range(3)]
                  for f in (min, max)]
        components.append(dict(vertices=len(queue), triangles=len(contributions), bounds_mm=bounds,
                               euler=len(queue) - len(contributions)//2, signed_volume_mm3=signed))
    # A negative component is only plausible as an enclosed cavity. AABB
    # containment is necessary but does not establish actual nesting.
    for shell in components:
        if shell["signed_volume_mm3"] < 0:
            lo, hi = shell["bounds_mm"]
            if not any(c["signed_volume_mm3"] > 0 and all(
                    c["bounds_mm"][0][k] <= lo[k] and hi[k] <= c["bounds_mm"][1][k]
                    for k in range(3)) for c in components):
                raise ValueError("Inward STL shell outside the bounds of any material shell")
    net = math.fsum(c["signed_volume_mm3"] for c in components)
    if not (0 < net < math.inf):
        raise ValueError("STL net signed volume is not finite and positive")
    return dict(vertices=len(points), triangles=count, shells=len(components),
                euler=len(points) - count//2, components=components,
                volume_mm3=net, area_mm2=math.fsum(areas), stl_sha256=digest.hexdigest())


def _compare(previous, step, warnings):
    step["volume_change_pct"] = 100 * (step["volume_mm3"] / previous["volume_mm3"] - 1)
    step["area_change_pct"] = 100 * (step["area_mm2"] / previous["area_mm2"] - 1)
    step["topology_changed"] = any(step[k] != previous[k] for k in ("shells", "euler"))
    if step["topology_changed"]:
        warnings.append(f"Topology changed between {previous['pitch_mm']:g} and "
                        f"{step['pitch_mm']:g} mm. Inspect thin features and connectivity.")
    if abs(step["volume_change_pct"]) > 1:
        warnings.append(f"Volume changed by over 1% at {step['pitch_mm']:g} mm. "
                        "Try a finer target before printing.")


def _staging_path(folder):
    fd, name = tempfile.mkstemp(prefix=".garnet-", dir=folder)
    os.close(fd)
    return Path(name)


def recover(source: Path, output: Path, target=None, *, exe=EXE, refine=False) -> dict:
    """Build the requested pitch or raise RecoveryError without replacing an existing STL."""
    source, output = Path(source), Path(output)
    report = {"status": "pending", "approximate": True, "steps": [], "warnings": []}
    steps, warnings = report["steps"], report["warnings"]
    try:
        if output.suffix.lower() != ".stl" or output.resolve() == source.resolve():
            raise ValueError("Choose a separate output file with an .stl extension")
        if not output.parent.is_dir():
            raise ValueError("STL destination directory does not exist")
        raw = source.read_bytes()
        history = json.loads(raw)
        if not isinstance(history, dict) or not isinstance(history.get("features"), list):
            raise ValueError("Supply a Garnet history with a features list")
        if target is None:
            target = history.get("pitch", 1.0)
        if isinstance(target, bool) or not isinstance(target, (int, float)) or not 0.01 <= target <= 100:
            raise ValueError("Pitch must be between 0.01 and 100 mm")
        report.update(target_mm=target, refined=refine, history_sha256=hashlib.sha256(raw).hexdigest())
        pitches = sorted({min(100.0, target * scale) for scale in (1.5625, 1.25, 1.0)}, reverse=True)
        WORK.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="run-", dir=WORK) as temp:
            folder = Path(temp)
            snapshot = folder / "history.json"
            previous = None
            for number, pitch in enumerate(pitches):
                obj = folder / f"level-{number}.obj"
                history["pitch"] = pitch
                snapshot.write_text(json.dumps(history, allow_nan=False), encoding="utf-8")
                try:
                    step = _native(snapshot, obj, Path(exe).resolve(), pitch, refine)
                except (ValueError, subprocess.TimeoutExpired) as exc:
                    steps.append(dict(pitch_mm=pitch, error=str(exc)))
                    if pitch == target:
                        raise ValueError(f"Target {pitch:g} mm failed. {exc}") from exc
                    warnings.append(f"Could not evaluate coarse pitch {pitch:g} mm.")
                    continue
                if previous:
                    _compare(previous, step, warnings)
                previous = step
                steps.append(step)
                if pitch != target:
                    obj.unlink()
            if "volume_change_pct" not in steps[-1]:
                warnings.append("Only one pitch succeeded. Refinement stability is unknown.")
            # Keep the final rename on one filesystem even for external destinations.
            stage = _staging_path(folder if folder.stat().st_dev == output.parent.stat().st_dev
                                  else output.parent)
            try:
                vertices = _encode_obj(obj, stage, steps[-1]["triangles"])
                metrics = _audit_stl(stage)
                if metrics["vertices"] != vertices or any(
                        metrics[k] != steps[-1][k] for k in ("shells", "euler", "triangles")):
                    raise ValueError("STL connectivity differs from the native mesh")
                if metrics["shells"] > 1:
                    warnings.append("Multiple shells. Check for loose parts and cavity walls.")
                if any(c["signed_volume_mm3"] < 0 for c in metrics["components"]):
                    warnings.append("Negative-volume shell. Verify its nesting as a cavity.")
                drift = 100 * (metrics["volume_mm3"] / steps[-1]["volume_mm3"] - 1)
                if abs(drift) > 0.01:
                    warnings.append("Float32 conversion changed volume by over 0.01%.")
                report.update(metrics, float32_volume_change_pct=drift, status="ok")
                os.replace(stage, output)
            finally:
                stage.unlink(missing_ok=True)
        return report
    except (OSError, ValueError, OverflowError, struct.error, RecursionError) as exc:
        raise RecoveryError(str(exc), report) from exc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--refine",action="store_true",help="relax and project implicit mesh vertices at every pitch")
    cli.add_argument("--target", type=float, help="final pitch in mm, defaults to history pitch")
    cli.add_argument("--report", type=Path, help="also save JSON diagnostics")
    cli.add_argument("--exe", type=Path, default=EXE, help="Garnet binary inside the project")
    args = cli.parse_args()
    if args.report and (args.report.suffix.lower() != ".json" or
                        args.report.resolve() in (args.source.resolve(), args.output.resolve()) or
                        not args.report.parent.is_dir()):
        cli.error("Choose a separate .json report path in an existing directory")
    try:
        result = recover(args.source, args.output, args.target, exe=args.exe, refine=args.refine)
    except RecoveryError as exc:
        result = exc.report
        print(exc, file=sys.stderr)
    text = json.dumps(result, indent=2, allow_nan=False)
    print(text)
    if args.report:
        stage = _staging_path(args.report.parent)
        try:
            stage.write_text(text + "\n", encoding="utf-8")
            os.replace(stage, args.report)
        finally:
            stage.unlink(missing_ok=True)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
