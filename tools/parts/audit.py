"""Independent audit of native Garnet --mesh OBJ assemblies in world millimetres.

Run python3 tools/parts/audit.py manifest.json --out audit.json --interference.
Requires NumPy. No welding, remeshing, unit conversion or exploded transforms.
Only closed oriented triangle boundaries are accepted. As with a volume integral,
material connectivity assumes individual shells are embedded. The default checks
do not establish absence of self-intersections within an individual shell.
"""
import argparse
from dataclasses import dataclass
import json
import math
import warnings
from pathlib import Path

import numpy as np


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load_obj(path):
    # The native writer uses one-based triangular faces and no UVs or normals.
    # Parse bounded blocks rather than keeping three Python numbers per vertex.
    blocks = {b"v": [], b"f": []}
    data = {b"v": [], b"f": []}

    def flush(k):
        lines = blocks[k]
        if not lines:
            return
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=DeprecationWarning)
            try:
                numbers = np.fromstring(b" ".join(lines), sep=" ", dtype=float if k == b"v" else np.int64)
            except (ValueError, DeprecationWarning) as exc:
                raise ValueError("Malformed numeric field") from exc
        require(numbers.size == len(lines) * 3, "Malformed numeric field")
        data[k].append(numbers.reshape(-1, 3))
        lines.clear()

    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            line = line.partition(b"#")[0].strip()
            if not line:
                continue
            key = line[:1]
            if key not in data or len(line.split()) != 4 or not line[1:2].isspace():
                raise ValueError(f"Expected an indexed triangle or xyz vertex at OBJ line {number}")
            blocks[key].append(line[1:])
            if len(blocks[key]) == 65536:
                flush(key)
    for k in data:
        flush(k)
        require(data[k], "Missing vertices or faces")
    return np.concatenate(data[b"v"]), np.concatenate(data[b"f"]) - 1


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def norm(v):
    return np.sqrt(dot(v, v))


def topology(f, count):
    """Return a shell label per face. Twin followed by next circles a vertex."""
    n = len(f)
    require(n and f.min() >= 0 and f.max() < count, "Out-of-range face index")
    tail = f.ravel()
    head = np.roll(f, -1, axis=1).ravel()
    require(np.all(tail != head), "Repeated vertex in a triangle")
    degree = np.bincount(tail, minlength=count)
    require(degree.min() >= 3, "Unreferenced vertex or vertex of degree below three")
    key = np.minimum(tail, head) * count + np.maximum(tail, head)
    order = np.argsort(key)
    require(order.size % 2 == 0, "Odd number of half-edges")
    x, y = order[::2], order[1::2]
    require(np.array_equal(key[x], key[y]) and np.all(key[x[1:]] != key[y[:-1]]),
            "Every edge must have exactly two incident faces")
    require(np.array_equal(tail[x], head[y]), "Inconsistent edge orientation")
    del key, head

    nxt = np.empty_like(tail)
    nxt[x] = y + np.where(y % 3 == 2, -2, 1)
    nxt[y] = x + np.where(x % 3 == 2, -2, 1)
    first = np.empty(count, dtype=np.int64)
    first[tail] = np.arange(len(tail))
    current = first
    steps = degree
    while len(steps):
        current = nxt[current]
        steps = steps - 1
        closed = current == first
        require(np.array_equal(closed, steps == 0), "Disconnected vertex fan")
        first, current, steps = first[~closed], current[~closed], steps[~closed]
    del nxt, first, current, degree

    # Union edge-adjacent faces. Always link the larger root to the smaller.
    roots = np.arange(n)
    a, b = x // 3, y // 3
    while len(a):
        a, b = roots[a], roots[b]
        active = a != b
        a, b = a[active], b[active]
        np.minimum.at(roots, np.maximum(a, b), np.minimum(a, b))
        while not np.array_equal(roots, roots[roots]):
            roots = roots[roots]
    return np.unique(roots, return_inverse=True)[1].ravel()


@dataclass
class Surface:
    v: np.ndarray
    f: np.ndarray

    def __post_init__(self):
        pts = self.v[np.unique(self.f)]
        self.vertex_count = len(pts)
        self.lo, self.hi = pts.min(axis=0), pts.max(axis=0)
        self.scale = max(float(np.max(np.abs([self.lo, self.hi]))), 1.)
        self.eps = max(1e-10, 256 * np.finfo(float).eps * self.scale)
        self.tree = None

    def measure(self, origin):
        # Translate before forming signed tetrahedra. Each centroid is the
        # average of a triangle's three corners and the common reference.
        vol6 = area2 = 0.
        moment = np.zeros(3)
        smallest = math.inf
        for i in range(0, len(self.f), 65536):
            a, b, c = (self.v[self.f[i:i+65536]] - origin).transpose(1, 0, 2)
            normal = np.cross(b - a, c - a)
            twice = norm(normal)
            longest = np.maximum.reduce([norm(b - a), norm(c - a), norm(c - b)])
            require(np.all(twice > 64 * np.finfo(float).eps * longest**2),
                    "Zero or numerically degenerate triangle")
            smallest = min(smallest, float(twice.min()))
            s = dot(a, normal)
            vol6 += s.sum()
            moment += np.einsum("i,ij->j", s, a + b + c)
            area2 += twice.sum()
        require(np.isfinite([vol6, area2, *moment]).all() and abs(vol6) > self.eps * area2,
                "Unresolved or zero signed volume")
        return float(vol6 / 6), moment / 24, float(area2 / 2), smallest / 2

    def winding(self, q):
        """Signed solid angle in turns, evaluated away from the boundary."""
        if np.any(q < self.lo) or np.any(q > self.hi):
            return 0
        angle = 0.
        for i in range(0, len(self.f), 65536):
            a, b, c = (self.v[self.f[i:i+65536]] - q).transpose(1, 0, 2)
            u, v, w = norm(a), norm(b), norm(c)
            den = u*v*w + dot(a, b)*w + dot(b, c)*u + dot(c, a)*v
            angle += np.arctan2(dot(a, np.cross(b, c)), den).sum()
        turns = float(angle / (2 * np.pi))
        require(math.isfinite(turns) and abs(turns-round(turns)) < 1e-5, "Ambiguous winding number")
        return round(turns)

    def interior(self, q, eps):
        """Require clearance from every candidate triangle before using winding."""
        if np.any(q <= self.lo + eps) or np.any(q >= self.hi - eps):
            return False
        for i in range(0, len(self.f), 65536):
            t = self.v[self.f[i:i+65536]]
            close = ((t.min(axis=1) <= q+eps) & (t.max(axis=1) >= q-eps)).all(axis=1)
            if close.any():
                a, b, c = t[close].transpose(1, 0, 2)
                n = np.cross(b-a, c-a)
                if np.any(np.abs(dot(n, a-q)) <= eps*norm(n)):
                    return False
        return self.winding(q) == 1

    def index(self):
        # Centroid Morton order keeps nearby triangles together. Every internal
        # bound encloses all descendants even for long, poorly grouped triangles.
        if self.tree is not None:
            return self.tree
        tri = self.v[self.f]
        lo, hi = tri.min(axis=1), tri.max(axis=1)
        del tri
        p = ((lo + hi) * .5 - self.lo) / np.maximum(self.hi-self.lo, self.eps)
        q = np.clip(p*1023, 0, 1023).astype(np.uint32)
        key = np.zeros(len(q), dtype=np.uint32)
        for j in range(10):
            for k in range(3):
                key |= ((q[:, k] >> j) & 1) << (3*j + k)
        order = np.argsort(key)
        levels = [(lo[order], hi[order])]
        while len(levels[-1][0]) > 1:
            a, b = levels[-1]
            start = np.arange(0, len(a), 2)
            levels.append((np.minimum.reduceat(a, start), np.maximum.reduceat(b, start)))
        self.tree = order, levels
        return self.tree


def candidates(a, b, eps, budget):
    """Breadth-first traversal, retaining every pair without an axis gap."""
    aid, aa = a.index()
    bid, bb = b.index()
    ia, ib = len(aa)-1, len(bb)-1
    x = y = np.zeros(1, dtype=np.int64)
    while ia or ib:
        if ia >= ib:
            ia -= 1
            x = (2*x[:, None] + np.array([0, 1])).ravel()
            y = np.repeat(y, 2)
            ok = x < len(aa[ia][0])
        else:
            ib -= 1
            y = (2*y[:, None] + np.array([0, 1])).ravel()
            x = np.repeat(x, 2)
            ok = y < len(bb[ib][0])
        x, y = x[ok], y[ok]
        al, ah = aa[ia]
        bl, bh = bb[ib]
        for d in range(3):
            ok = (al[x,d] <= bh[y,d]+eps) & (bl[y,d] <= ah[x,d]+eps)
            x, y = x[ok], y[ok]
        if not len(x):
            return
        if len(x) > budget:
            raise OverflowError("Candidate budget exceeded")
    for i in range(0, len(x), 8192):
        yield aid[x[i:i+8192]], bid[y[i:i+8192]]


def triangle_screen(a, b, eps, evidence=None):
    """Conservative separating axes. Return unresolved pairs and strict crossings."""
    origin = a[:, :1]
    a, b = a-origin, b-origin
    ea, eb = np.roll(a, -1, axis=1)-a, np.roll(b, -1, axis=1)-b
    na, nb = (np.cross(e[:, 0], e[:, 1]) for e in (ea, eb))
    overlap = np.ones(len(a), dtype=bool)

    def separate(axis):
        pa = np.einsum("ijk,ik->ij", a, axis)
        pb = np.einsum("ijk,ik->ij", b, axis)
        margin = norm(axis)*eps
        overlap[:] &= (pa.max(1)+margin >= pb.min(1)) & (pb.max(1)+margin >= pa.min(1))

    separate(na)
    separate(nb)
    for i in range(3):
        # In-plane normals also handle coplanar triangles.
        separate(np.cross(na, ea[:, i]))
        separate(np.cross(nb, eb[:, i]))
        for j in range(3):
            separate(np.cross(ea[:, i], eb[:, j]))
    if not overlap.any():
        return overlap, False

    def crosses(src, dst, normal):
        # A source edge must strictly straddle the target plane and pierce
        # the open target triangle with a margin at all three edges.
        d = np.einsum("ijk,ik->ij", src-dst[:, :1], normal)
        end = np.roll(d, -1, axis=1)
        gap = eps*norm(normal)[:, None]
        hit = ((d > gap) & (end < -gap)) | ((end > gap) & (d < -gap))
        i, j = np.nonzero(hit)
        if not len(i):
            return False
        t = (d[i, j]/(d[i, j]-end[i, j]))[:, None]
        p = src[i, j] + t*(src[i, (j+1)%3]-src[i, j])
        basis = dst[i]
        inward = np.cross(normal[i, None], np.roll(basis, -1, axis=1)-basis)
        inside = np.all(dot(p[:, None]-basis, inward) > eps*norm(inward), axis=1)
        if evidence is not None and inside.any():
            k = int(np.argmax(inside))
            source = np.flatnonzero(overlap)[strict][i[k]]
            evidence["crossing_mm"] = (origin[source, 0]+p[k]).tolist()
            evidence["candidate"] = source
        return bool(inside.any())

    a, b, na, nb = (x[overlap] for x in (a, b, na, nb))
    # Near-coplanar clipping can place an intersection a few ulps past
    # a shared trim. Both open triangles must cross the opposite plane.
    # A single sign change is inconclusive at a common edge or vertex.
    def straddles(src, dst, n):
        d = np.einsum("ijk,ik->ij", src-dst[:, :1], n)
        guard = eps*norm(n)
        return (d.min(1) < -guard) & (d.max(1) > guard)

    strict = straddles(a, b, nb) & straddles(b, a, na)
    if not strict.any():
        return overlap, False
    a, b, na, nb = (x[strict] for x in (a, b, na, nb))
    return overlap, crosses(a, b, nb) or crosses(b, a, na)


def boundary(a, b, budget=500000, evidence=None):
    eps = max(a.eps, b.eps)
    if np.any(np.maximum(a.lo, b.lo) > np.minimum(a.hi, b.hi)+eps):
        return "disjoint_bounds"
    possible = False
    try:
        for x, y in candidates(a, b, eps, budget):
            overlap, crossed = triangle_screen(a.v[a.f[x]], b.v[b.f[y]], eps, evidence)
            if crossed:
                if evidence is not None:
                    k = evidence.pop("candidate")
                    evidence["triangle_indices"] = [int(x[k]), int(y[k])]
                return "transverse_crossing"
            possible |= bool(overlap.any())
    except OverflowError:
        return "candidate_limit"
    return "possible_contact" if possible else "disjoint_boundaries"


def compare(a, b, evidence=None):
    """Compare two connected parts including bounded cavities."""
    if a.v.shape == b.v.shape and np.array_equal(a.v, b.v) and np.array_equal(a.f, b.f):
        return "overlap", "identical_mesh"
    status = boundary(a, b, evidence=evidence)
    if status == "transverse_crossing":
        return "overlap", status
    if status == "disjoint_bounds":
        return "clear", status
    if status != "disjoint_boundaries":
        # Coincident face pairs can conceal a positive-volume overlap. A
        # strict interior witness suffices. Its absence never proves clearance.
        low, high = np.maximum(a.lo, b.lo), np.minimum(a.hi, b.hi)
        eps = max(a.eps, b.eps)
        if np.all(high-low > 2*eps):
            q = low + (high-low)*.5
            try:
                if a.interior(q, eps) and b.interior(q, eps):
                    return "overlap", "common_interior_point"
            except ValueError:
                pass
        return "review", status
    # With separated boundaries, material membership is constant on each
    # connected shell. Probe the exterior shell and every cavity in both orders.
    try:
        for src, dst in ((a, b), (b, a)):
            for sample in src.samples:
                n = dst.winding(sample)
                if n == 1:
                    return "overlap", "containment"
                if n != 0:
                    return "review", "unexpected_winding"
    except ValueError:
        return "review", "ambiguous_winding"
    return "clear", "disjoint_boundaries_and_material"


def audit(vertices, faces):
    """Return the reusable world-space surface and JSON-compatible diagnostics."""
    v = np.asarray(vertices, dtype=float)
    f = np.asarray(faces)
    require(v.ndim == 2 and v.shape[1] == 3 and np.isfinite(v).all(), "Invalid vertex coordinates")
    require(f.ndim == 2 and f.shape[1] == 3 and np.issubdtype(f.dtype, np.integer), "Invalid triangle data")
    f = f.astype(np.int64, copy=False)
    labels = topology(f, len(v))
    require(len(np.unique(v, axis=0)) == len(v), "Distinct OBJ vertices have coincident coordinates")
    whole = Surface(v, f)
    origin = (whole.lo+whole.hi)*.5
    shells, stats = [], []
    volume = area = 0.
    moment = np.zeros(3)
    count = int(labels.max()) + 1
    groups = [f] if count == 1 else np.split(f[np.argsort(labels)], np.cumsum(np.bincount(labels))[:-1])
    for group in groups:
        shell = whole if count == 1 else Surface(v, group)
        vol, m, ar, smallest = shell.measure(origin)
        moment += m
        volume += vol
        area += ar
        shells.append(shell)
        n = len(shell.f)
        chi = shell.vertex_count - n//2
        require(n % 2 == 0 and chi <= 2 and chi % 2 == 0, "Invalid closed-surface Euler characteristic")
        stats.append(dict(triangles=n, euler=chi, genus=1-chi//2,
                          signed_volume_mm3=vol, min_triangle_area_mm2=smallest))

    outward = [i for i, r in enumerate(stats) if r["signed_volume_mm3"] > 0]
    require(len(outward) == 1, f"Expected one outward shell, found {len(outward)}")
    exterior = outward[0]
    require(volume > whole.eps * area, "Nonpositive or unresolved material volume")
    whole.samples = [shell.v[shell.f[0, 0]] for shell in shells]
    if len(shells) > 1:
        for i, a in enumerate(shells):
            for j, b in enumerate(shells[:i]):
                result = boundary(a, b)
                require(result.startswith("disjoint_"), f"Shells {i} and {j} need review ({result})")
                if result == "disjoint_bounds":
                    require(exterior not in (i, j), "Cavity outside exterior")
                    continue
                for src, dst in ((i, j), (j, i)):
                    winding = shells[dst].winding(whole.samples[src])
                    require(winding == int(dst == exterior), "Invalid cavity placement or nested material")

    return whole, dict(vertices=len(v), triangles=len(f), edges=3*len(f)//2, shells=len(shells),
                       cavities=len(shells)-1, exterior_shell=exterior,
                       genus=sum(r["genus"] for r in stats), euler=sum(r["euler"] for r in stats),
                       area_mm2=area, volume_mm3=volume, signed_volume_mm3=volume, centroid_mm=(origin+moment/volume).tolist(),
                       bounds_mm=[whole.lo.tolist(), whole.hi.tolist()], shell_details=stats)



def audit_manifest(path, interference=False):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(doc["items"], list) and doc["items"], "Empty manifest")
    report = dict(
        units="mm", interference_checked=interference, items=[],
        scope="World-coordinate native triangle meshes. Explode offsets are ignored. "
              "Closed orientable vertex fans, shell nesting and positive net volume are required. "
              "Material connectivity assumes each shell is embedded. "
              "Internal self-intersections of individual shells and CAD tolerances are not certified. "
              "Genus sums handles across all boundary shells.",
        pair_method="Floating-point separating-axis tests on overlapping triangle bounds plus signed "
                    "solid-angle containment for separated boundaries. Touching or unresolved pairs "
                    "require review. Independent meshing of matching curved surfaces can produce "
                    "mesh crossings even when nominal surfaces touch. Triangle indices start at zero.",
    )
    counts = dict(parts=0, invalid=0, clear=0, overlap=0, review=0, skipped=0)
    for item in doc["items"]:
        require(isinstance(item["parts"], list) and item["parts"], "Empty assembly")
        rows = []
        pairs = []
        models = []
        for part in item["parts"]:
            row = dict(name=part["name"])
            model = None
            try:
                source = Path(part["obj"])
                require(not source.is_absolute(), "Expected a relative OBJ path")
                row["obj"] = source.as_posix()
                with np.errstate(over="raise", invalid="raise", divide="raise"):
                    model, info = audit(*load_obj(path.parent/source))
                row.update(valid=True, **info)
            except (ValueError, OverflowError, OSError, FloatingPointError) as error:
                row.update(valid=False, error=error.strerror if isinstance(error, OSError) else str(error))
                counts["invalid"] += 1
            counts["parts"] += 1
            rows.append(row)
            if interference:
                models.append(model)
            del model
        for i, a in enumerate(models):
            for j in range(i+1, len(models)):
                b = models[j]
                detail = {}
                if a is None or b is None:
                    status, reason = "skipped", "invalid_part"
                else:
                    try:
                        with np.errstate(over="raise", invalid="raise", divide="raise"):
                            status, reason = compare(a, b, detail)
                    except FloatingPointError:
                        status, reason = "review", "numerical_range"
                counts[status] += 1
                pairs.append(dict(indices=[i, j], names=[rows[i]["name"], rows[j]["name"]],
                                  status=status, reason=reason, **detail))
            if a is not None:
                a.tree = None
        report["items"].append(dict(name=item["name"], parts=rows, pairs=pairs,
                                    parts_valid=all(row["valid"] for row in rows)))
    report["counts"] = counts
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--interference", action="store_true", help="Screen component pairs within each assembly")
    p.add_argument("--strict", action="store_true", help="Also screen pairs and fail on unresolved contact")
    args = p.parse_args()
    try:
        result = audit_manifest(args.manifest, args.interference or args.strict)
        text = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf8")
            print(json.dumps(result["counts"]))
        else:
            print(text, end="")
    except (OSError, TypeError, ValueError, KeyError) as error:
        p.error(str(error))
    counts = result["counts"]
    return int(bool(counts["invalid"] or counts["overlap"] or (args.strict and counts["review"])))


if __name__ == "__main__":
    raise SystemExit(main())
