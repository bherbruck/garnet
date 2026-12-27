"""Camera-local, adaptive display of a STEP B-rep, in CAD millimetres.

refine(path, view) returns one indexed GLB patch. The orthographic view has
right, up, center, scale (CSS pixels/mm), width and height (CSS pixels).
With cameraLocal=True only the positions use the right/up/depth frame,
before float32 conversion. Normals always stay in model coordinates.
A patch is valid for this view only. Keep the base display if a ValueError
or OCCT exception occurs. Sampled chord error is a display criterion, not a
certified Hausdorff bound for arbitrary trimmed splines.
"""
from array import array
from functools import lru_cache
import math
from pathlib import Path
from threading import Lock

from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Curve2d, BRepAdaptor_Surface
from OCP.gp import gp_Pnt, gp_Vec
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FORWARD

if __package__:
    from . import tessellate as cad
else:
    import tessellate as cad

_EDGE = cad.TopoDS.Edge if hasattr(cad.TopoDS, "Edge") else cad.TopoDS.Edge_s
_LOCK = Lock()
MAX_BASE = 350_000
MAX_TESTS = 450_000
MAX_TRIANGLES = 175_000
MAX_DEPTH = 26
EDGE_LIMIT = 0.118
CENTER_LIMIT = 0.18


def _dot(p, q):
    return p[0]*q[0]+p[1]*q[1]+p[2]*q[2]


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def _avg(a, b):
    return (a[0]+b[0])*0.5, (a[1]+b[1])*0.5


def _vector(v):
    p = tuple(float(x) for x in v)
    if len(p) != 3 or not all(map(math.isfinite, p)):
        raise ValueError("A view vector must contain three finite numbers")
    return p


def _surface_uv(surface, uv, point, epsilon):
    """Resolve a shared 3D trim point onto this face's own UV chart.

    The STEP p-curve and 3D edge can be slightly out of sync. Tangential
    least squares preserves each side's seam branch even near a periodic
    boundary. The position itself always comes from the shared edge.
    """
    u, v = uv
    target = gp_Pnt(*point)
    ideal = min(epsilon, 1e-11)
    p = surface.Value(u, v)
    if p.Distance(target) <= ideal:
        return uv
    a, b = gp_Vec(), gp_Vec()
    for _ in range(6):
        surface.D1(u, v, p, a, b)
        if p.Distance(target) <= ideal:
            return u, v
        delta = gp_Vec(p, target)
        aa, ab, bb = a.Dot(a), a.Dot(b), b.Dot(b)
        det = aa*bb-ab*ab
        if det <= 1e-24*aa*bb:
            break
        x, y = a.Dot(delta), b.Dot(delta)
        u += (x*bb-y*ab)/det
        v += (y*aa-x*ab)/det
    if surface.Value(u, v).Distance(target) > epsilon:
        raise ValueError("A trim curve is inconsistent with its supporting surface")
    return u, v


def _distance(p, a, b):
    x, y = b[0]-a[0], b[1]-a[1]
    u, v = p[0]-a[0], p[1]-a[1]
    d = x*x+y*y
    t = min(1., max(0., (x*u+y*v)/d)) if d else 0.
    return math.hypot(u-t*x, v-t*y)


def _outside(p, a, b, c):
    x, y = p
    ab = (a[0]-x)*(b[1]-y)-(a[1]-y)*(b[0]-x)
    bc = (b[0]-x)*(c[1]-y)-(b[1]-y)*(c[0]-x)
    ca = (c[0]-x)*(a[1]-y)-(c[1]-y)*(a[0]-x)
    if min(ab,bc,ca) > 0 or max(ab,bc,ca) < 0:
        return 0.
    return min(_distance(p,a,b), _distance(p,b,c), _distance(p,c,a))


class _Face:
    def __init__(self, face, tolerance, epsilon, sheets):
        self.surface = BRepAdaptor_Surface(face)
        kind = self.surface.GetType().name
        if kind not in {"GeomAbs_Plane", "GeomAbs_Cylinder", "GeomAbs_Cone",
                        "GeomAbs_Sphere", "GeomAbs_Torus", "GeomAbs_BSplineSurface",
                        "GeomAbs_BezierSurface", "GeomAbs_SurfaceOfRevolution",
                        "GeomAbs_SurfaceOfExtrusion"}:
            raise ValueError("Unsupported CAD surface: "+kind)
        self.plane = kind == "GeomAbs_Plane"
        self.spline = kind in {"GeomAbs_BSplineSurface", "GeomAbs_BezierSurface"}
        self.reversed = face.Orientation() == cad.TopAbs_REVERSED
        location = cad.TopLoc_Location()
        tri = cad.BRep_Tool.Triangulation_s(face, location)
        if not tri or not tri.HasUVNodes() or not tri.NbTriangles():
            raise ValueError("Missing parametric triangulation")
        if tri.NbTriangles() > MAX_BASE:
            raise ValueError("Oversize CAD face")
        tr = location.Transformation()
        flip = self.reversed != tr.IsNegative()
        self.pad = max(tolerance, tri.Deflection())*3
        self.nodes = [(tri.Node(i).Transformed(tr).Coord(), tri.UVNode(i).Coord())
                      for i in range(1, tri.NbNodes()+1)]
        self.triangles = []
        for i in range(1, tri.NbTriangles()+1):
            a, b, c = tri.Triangle(i).Get()
            if flip:
                b, c = c, b
            self.triangles.append((a-1, b-1, c-1))
        self.bounds = tuple((min(p[k] for p, _ in self.nodes), max(p[k] for p, _ in self.nodes))
                            for k in range(3))
        self.epsilon = epsilon
        self.trims = {}
        self.boundary = set()
        # The forward orientation is required to pick the correct p-curve
        # on each occurrence of a seam, independent of the face normal.
        forward = cad._FACE(face.Oriented(TopAbs_FORWARD))
        walks = cad.TopExp_Explorer(forward, TopAbs_EDGE)
        while walks.More():
            edge = _EDGE(walks.Current())
            walks.Next()
            if cad.BRep_Tool.Degenerated_s(edge):
                continue
            poly = cad.BRep_Tool.PolygonOnTriangulation_s(edge, tri, location)
            if not poly or not poly.HasParameters() or not cad.BRep_Tool.SameParameter_s(edge):
                raise ValueError("Trim lacks consistent 3D parameters")
            curve = BRepAdaptor_Curve(edge)
            uv_curve = BRepAdaptor_Curve2d(edge, forward)
            first, charts = sheets.setdefault(hash(edge), (edge, []))
            if not first.IsSame(edge):
                raise ValueError("Ambiguous edge identity")
            charts.append((self.surface, uv_curve))
            for j in range(1, poly.NbNodes()):
                a, b = poly.Node(j)-1, poly.Node(j+1)-1
                u, v = poly.Parameter(j), poly.Parameter(j+1)
                if b < a:
                    a, b, u, v = b, a, v, u
                self.boundary.add(a)
                self.boundary.add(b)
                self.trims[a, b] = curve, uv_curve, charts, u, v
        # Cache UV corrections lazily. A tight viewport often needs only
        # a handful of the trim vertices on a large face.
        self.corrected = {}

    def uv(self, index):
        if index not in self.boundary:
            return self.nodes[index][1]
        if index not in self.corrected:
            point, uv = self.nodes[index]
            self.corrected[index] = _surface_uv(self.surface, uv, point, self.epsilon)
        return self.corrected[index]


@lru_cache(maxsize=1)
def _load(path, size, modified):
    if size > 4_000_000:
        raise ValueError("STEP exceeds interactive refinement budget")
    shape = cad.read_step(path)
    bounds = cad.Bnd_Box()
    cad.BRepBndLib.Add_s(shape, bounds, False)
    if bounds.IsVoid() or bounds.IsOpen():
        raise ValueError("Invalid model bounds")
    diagonal = math.sqrt(bounds.SquareExtent())
    ratio, angle = cad.LEVELS["medium"]
    tolerance = max(1.01e-7, diagonal*ratio)
    seed = cad.BRepMesh_IncrementalMesh(shape, tolerance, False, angle, False)
    if not seed.IsDone():
        raise ValueError("No seed tessellation")
    faces = []
    sheets = {}
    n = 0
    walker = cad.TopExp_Explorer(shape, cad.TopAbs_FACE)
    while walker.More():
        face = _Face(cad._FACE(walker.Current()), tolerance, max(1e-10, diagonal*1e-7), sheets)
        n += len(face.triangles)
        if n > MAX_BASE or len(faces) >= 4096:
            raise ValueError("STEP exceeds seed budget")
        faces.append(face)
        walker.Next()
    return shape, faces


class _View:
    def __init__(self, desc):
        self.origin = _vector(desc["center"])
        right, up = _vector(desc["right"]), _vector(desc["up"])
        scale = float(desc["scale"])
        w, h = float(desc["width"]), float(desc["height"])
        if not (0 < w <= 16384 and 0 < h <= 16384 and 0 < scale <= 1e12):
            raise ValueError("Invalid camera scale or viewport")
        if max(abs(_dot(right, right)-1), abs(_dot(up, up)-1), abs(_dot(right, up))) > 1e-4:
            raise ValueError("Expected orthonormal view axes")
        self.camera_local = desc.get("cameraLocal", False) is True
        self.axes = (right, up, (right[1]*up[2]-right[2]*up[1],
                                 right[2]*up[0]-right[0]*up[2],
                                 right[0]*up[1]-right[1]*up[0]))
        self.scale = scale
        self.right = tuple(x*scale for x in right)
        self.up = tuple(x*scale for x in up)
        self.width, self.height = w*0.5+3, h*0.5+3
        self.positions, self.normals, self.indices = array('f'), array('f'), array('I')
        self.worst = self.tests = self.skipped = self.faces = 0

    def project(self, point):
        relative = _sub(point, self.origin)
        return _dot(relative, self.right), _dot(relative, self.up)

    def visible(self, face):
        for axis, extent in ((self.right, self.width), (self.up, self.height)):
            low = high = 0.
            for k, (a, b) in enumerate(face.bounds):
                x = (a-self.origin[k])*axis[k]
                y = (b-self.origin[k])*axis[k]
                low += min(x, y)
                high += max(x, y)
            if low > extent+self.scale*face.pad or high < -extent-self.scale*face.pad:
                return False
        return True

    def finish(self):
        if not self.indices:
            raise ValueError("No visible CAD faces")
        if not all(map(math.isfinite, self.positions)) or not all(map(math.isfinite, self.normals)):
            raise ValueError("Non-finite vertex or normal")
        info = dict(lod="detail", origin=self.origin, units="mm", faces=self.faces,
                    vertices=len(self.positions)//3, triangles=len(self.indices)//3,
                    pixelTolerance=0.20, maxSampleErrorPx=self.worst,
                    degenerateTrianglesSkipped=self.skipped, scale=self.scale,
                    linearDeflection=0.20/self.scale)
        if self.camera_local:
            info["cameraLocal"] = True
        return cad.glb(self.positions, self.normals, self.indices, info)


class _Patch:
    def __init__(self, view, face):
        self.view, self.face = view, face
        self.nodes = face.nodes.copy()
        self.screen = [view.project(p) for p, uv in self.nodes]
        self.trims = face.trims.copy()
        self.edges = {}
        self.output = {}
        self.du, self.dv, self.tmp = gp_Vec(), gp_Vec(), gp_Pnt()

    def uv(self, index):
        if index < len(self.face.nodes):
            return self.face.uv(index)
        return self.nodes[index][1]

    def vertex(self, index):
        if index in self.output:
            return self.output[index]
        uv = self.uv(index)
        self.face.surface.D1(*uv, self.tmp, self.du, self.dv)
        normal = self.du.Crossed(self.dv)
        if normal.SquareMagnitude() <= 1e-26:
            raise ValueError("Singular surface derivative")
        normal.Normalize()
        if self.face.reversed:
            normal.Reverse()
        xyz = _sub(self.nodes[index][0], self.view.origin)
        if self.view.camera_local:
            xyz = tuple(_dot(xyz, axis) for axis in self.view.axes)
        value = len(self.view.positions)//3
        self.view.positions.extend(xyz)
        self.view.normals.extend(normal.Coord())
        self.output[index] = value
        return value

    def append(self, p, uv, xy):
        index = len(self.nodes)
        if index >= MAX_BASE + MAX_TRIANGLES:
            raise ValueError("Viewport exceeds vertex budget")
        self.nodes.append((p, uv))
        self.screen.append(xy)
        return index

    def edge(self, a, b):
        if b < a:
            a, b = b, a
        pair = a, b
        cached = self.edges.get(pair)
        if cached is not None:
            return cached
        trim = self.trims.get(pair)
        if trim is not None:
            curve, pcurve, charts, lo, hi = trim
            t = (lo+hi)*0.5
            point = curve.Value(t).Coord()
        elif self.face.plane:
            return None, 0.
        else:
            uv = _avg(self.uv(a), self.uv(b))
            point = self.face.surface.Value(*uv).Coord()
        xy = self.view.project(point)
        error = _distance(xy, self.screen[a], self.screen[b])
        # Midpoint-only tests cannot see an inflection at t=1/2.
        if error <= EDGE_LIMIT and (trim is not None or self.face.spline):
            for side in (a, b):
                if trim is not None:
                    param = ((lo if side == a else hi) + t) * 0.5
                    quarter = curve.Value(param).Coord()
                else:
                    quarter = self.face.surface.Value(*_avg(uv, self.uv(side))).Coord()
                q = self.view.project(quarter)
                error = max(error, _distance(q, self.screen[a], self.screen[b]))
        if trim is not None and error <= EDGE_LIMIT:
            # A straight-looking trim may be curved in one of its UV charts.
            # Bound the departure of the chord in every incident chart. Both
            # faces consequently split the common edge at identical parameters.
            for surface, chart in charts:
                if surface.GetType().name == "GeomAbs_Plane":
                    continue
                uv0 = _surface_uv(surface, chart.Value(lo).Coord(), self.nodes[a][0], self.face.epsilon)
                uv1 = _surface_uv(surface, chart.Value(hi).Coord(), self.nodes[b][0], self.face.epsilon)
                q = self.view.project(surface.Value(*_avg(uv0, uv1)).Coord())
                error = max(error, _distance(q, self.screen[a], self.screen[b]))
        if not math.isfinite(error):
            raise ValueError("Non-finite CAD sample")
        mid = None
        if error > EDGE_LIMIT:
            if trim is not None:
                uv = pcurve.Value(t).Coord()
                # A periodic seam can put its two representations one
                # period apart. Lift the midpoint into the local chart.
                u, v = uv
                x, y = _avg(self.uv(a), self.uv(b))
                s = self.face.surface
                if s.IsUPeriodic():
                    p = s.UPeriod()
                    u += round((x-u)/p)*p
                if s.IsVPeriodic():
                    p = s.VPeriod()
                    v += round((y-v)/p)*p
                uv = _surface_uv(s, (u, v), point, self.face.epsilon)
            mid = self.append(point, uv, xy)
            if trim is not None:
                self.trims[a, mid] = curve, pcurve, charts, lo, t
                self.trims[b, mid] = curve, pcurve, charts, hi, t
        self.edges[pair] = result = mid, error
        return result

    def triangle(self, a, b, c, depth, margin):
        view = self.view
        ax, ay = self.screen[a]
        bx, by = self.screen[b]
        cx, cy = self.screen[c]
        w, h = view.width+margin, view.height+margin
        if (min(ax, bx, cx) > w or max(ax, bx, cx) < -w or
                min(ay, by, cy) > h or max(ay, by, cy) < -h):
            return
        # Diagonal slivers can overlap the viewport's bounding box even
        # when the entire projected triangle misses the circumscribed disk.
        if (max(abs(ax),abs(bx),abs(cx)) > w*2 or max(abs(ay),abs(by),abs(cy)) > h*2):
            if _outside((0.,0.), (ax,ay), (bx,by), (cx,cy)) > math.hypot(w,h):
                return
        view.tests += 1
        if depth > MAX_DEPTH or view.tests > MAX_TESTS:
            raise ValueError("Viewport exceeds refinement budget")
        ab, x = self.edge(a, b)
        bc, y = self.edge(b, c)
        ca, z = self.edge(c, a)
        err = max(x, y, z)
        # The split decision belongs to each edge, not its incident face.
        # Red/green triangle patterns introduce no extra boundary vertices.
        if err > EDGE_LIMIT:
            d = depth+1
            r = min(margin, 2+err*2)
            if ab is not None and bc is not None and ca is not None:
                self.triangle(a, ab, ca, d, r)
                self.triangle(b, bc, ab, d, r)
                self.triangle(c, ca, bc, d, r)
                self.triangle(ab, bc, ca, d, r)
                return
            # Rotate until the first edge is split and the third is not.
            while ab is None or ca is not None:
                a, b, c = b, c, a
                ab, bc, ca = bc, ca, ab
            if bc is None:
                self.triangle(a, ab, c, d, r)
                self.triangle(ab, b, c, d, r)
            else:
                self.triangle(ab, b, bc, d, r)
                if math.dist(self.nodes[a][0], self.nodes[bc][0]) < math.dist(self.nodes[ab][0], self.nodes[c][0]):
                    self.triangle(a, ab, bc, d, r)
                    self.triangle(a, bc, c, d, r)
                else:
                    self.triangle(a, ab, c, d, r)
                    self.triangle(ab, bc, c, d, r)
            return
        if not self.face.plane:
            u0, v0 = self.uv(a)
            u1, v1 = self.uv(b)
            u2, v2 = self.uv(c)
            uv = ((u0+u1+u2)/3, (v0+v1+v2)/3)
            point = self.face.surface.Value(*uv).Coord()
            xy = view.project(point)
            deviation = _outside(xy, self.screen[a], self.screen[b], self.screen[c])
            if deviation > CENTER_LIMIT:
                mid = self.append(point, uv, xy)
                self.triangle(a, b, mid, depth+1, margin)
                self.triangle(b, c, mid, depth+1, margin)
                self.triangle(c, a, mid, depth+1, margin)
                return
            err = max(err, deviation)
        if min(ax,bx,cx)>view.width or max(ax,bx,cx)<-view.width or min(ay,by,cy)>view.height or max(ay,by,cy)<-view.height:
            return
        if cad.triangle_area2(self.nodes[a][0], self.nodes[b][0], self.nodes[c][0]) == 0:
            view.skipped += 1
            return
        if len(view.indices) >= 3*MAX_TRIANGLES:
            raise ValueError("Viewport output exceeds triangle budget")
        view.worst = max(view.worst, err)
        view.indices.extend((self.vertex(a), self.vertex(b), self.vertex(c)))


def refine(path, view):
    """Return an adaptive GLB in the same coordinate convention as tessellate."""
    camera = _View(view)
    path = Path(path).resolve(strict=True)
    stat = path.stat()
    with _LOCK:
        shape, faces = _load(path, stat.st_size, stat.st_mtime_ns)
        for face in faces:
            if not camera.visible(face):
                continue
            patch = _Patch(camera, face)
            before = len(camera.indices)
            for a, b, c in face.triangles:
                patch.triangle(a, b, c, 0, camera.scale*face.pad)
            camera.faces += int(len(camera.indices) > before)
        return camera.finish()

