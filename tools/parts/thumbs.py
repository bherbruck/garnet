"""Render catalog cards from the same resolved surface stream as the viewer."""
import base64
import ctypes as ct
from functools import lru_cache
from io import BytesIO
import math
from pathlib import Path
import subprocess
import tempfile
from threading import Lock

import numpy as np
from PIL import Image, ImageColor


_LOCK = Lock()  # The C renderer owns one set of frame buffers per process.


@lru_cache(maxsize=1)
def _renderer():
    src = Path(__file__).resolve().parent / "surface" / "view.c"
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "view.so"
        subprocess.run(["cc", "-O3", "-ffast-math", "-fPIC", "-shared", str(src),
                        "-x", "c", "-", "-lm", "-o", str(target)], check=True, text=True,
                       input="#include <math.h>\nfloat angleOf(float y,float x){return atan2f(y,x);}\n")
        api = ct.CDLL(str(target))
    i, f = ct.c_int, ct.c_float
    api.input.restype = ct.POINTER(f)
    api.output.restype = ct.POINTER(ct.c_uint32)
    api.zbuffer.restype = ct.POINTER(f)
    api.setup.argtypes = [i, i]
    api.begin.argtypes = [i, i, i, i, f]
    api.draw.argtypes = [i, i, i, i, i, f, f]
    api.draw.restype = None
    return api


def _render(surface, lo, hi, camera):
    # The viewer's orthographic basis, with screen Y increasing upward.
    yaw, pitch = map(math.radians, camera)
    c, s, u, v = math.cos(yaw), math.sin(yaw), math.sin(pitch), math.cos(pitch)
    rot = np.array([[-s, c, 0], [-c*u, -s*u, v], [c*v, s*v, u]])
    lo, hi = np.asarray(lo), np.asarray(hi)
    sx, sy, sz = abs(rot) @ (hi-lo)
    if min(sx, sy, sz) <= 0 or not np.isfinite([sx, sy, sz]).all():
        raise ValueError("Invalid surface bounds")
    step = max(sx/384, sy/264)
    w, h = math.ceil(sx/step)+12, math.ceil(sy/step)+12
    raw = base64.b64decode(surface["data"], validate=True)
    if len(raw) > 480000 or len(raw) % 4:
        raise ValueError("Invalid surface byte count")
    with _LOCK:
        api = _renderer()
        if not api.begin(w, h, 0, h, step):
            raise ValueError("Invalid thumbnail size")
        buf = api.input()
        ct.memmove(buf, raw, len(raw))
        if not api.setup(surface["count"], len(raw)//4):
            raise ValueError("Unsupported thumbnail surface")
        np.ctypeslib.as_array(buf, (12,))[:] = np.r_[rot.ravel(), (lo+hi)*.5]
        api.draw(1, 0, 0, w, h, sz*.5+2, -sz*.5-2)
        packed = np.ctypeslib.as_array(api.output(), (h, w)).copy()
        depth = np.ctypeslib.as_array(api.zbuffer(), (h, w)).copy()
    return packed, depth/step


def _smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


def _shade(packed, depth, color):
    # The two 12-bit channels are the octahedral projection of a front normal.
    mask = (packed >> 24) != 0
    x = ((packed & 4095).astype(np.float32)-2048)/2047
    y = (((packed >> 12) & 4095).astype(np.float32)-2048)/2047
    z = np.maximum(0, 1-abs(x)-abs(y))
    length = np.sqrt(x*x+y*y+z*z)
    x, y, z = x/length, y/length, z/length

    def light(a, b, c):
        return np.maximum(0, (x*a+y*b+z*c)/math.sqrt(a*a+b*b+c*c))

    # Compare depth against both tangent planes so steep slopes remain clear.
    ink = np.zeros_like(z)
    for axis, dx, dy in ((1, 1, 0), (0, 0, -1)):
        a, b, c, d, hit = (np.roll(q, -1, axis) for q in (x, y, z, depth, mask))
        gap = np.minimum(abs(dx*x+dy*y+(d-depth)*z), abs(dx*a+dy*b+(d-depth)*c))
        line = np.maximum(_smooth(.12, .27, 1-x*a-y*b-z*c), _smooth(1.45, 2.75, gap))
        line[mask != hit] = 1
        np.maximum(ink, np.maximum(line, np.roll(line, 1, axis)), out=ink)

    soft = .5+.5*y
    luminosity = .55+.30*soft+.42*light(-.45, .74, .64)
    shine = light(-.32, .49, .81)**24
    fill = light(.83, .47, .39)**14
    rim = (1-z)**3
    rgba = np.zeros((*z.shape, 4), dtype=np.uint8)
    channels = ImageColor.getrgb(color) if isinstance(color, str) else color
    for k, base in enumerate(channels):
        rgb = (base*luminosity + (5, 8, 15)[k]*(1-soft) + (56, 59, 66)[k]*shine
               + (56, 54, 48)[k]*fill + (26, 33, 41)[k]*rim)
        rgba[..., k] = np.clip(rgb + .62*ink*((22, 29, 43)[k]-rgb), 0, 255)
    rgba[..., 3] = mask*255
    return Image.fromarray(rgba)


def thumbnail(surface, lo, hi, camera, color):
    """Return a transparent 200 by 140 WebP data URL for one part."""
    return _card(_shade(*_render(surface, lo, hi, camera), color))


def _card(image):
    bounds = image.getbbox()
    if bounds is None:
        raise ValueError("Empty surface thumbnail")
    image = image.crop(bounds)
    scale = min(184/image.width, 126/image.height)
    image = image.resize((max(1, round(image.width*scale)), max(1, round(image.height*scale))),
                         Image.Resampling.LANCZOS)
    card = Image.new("RGBA", (200, 140))
    card.paste(image, ((200-image.width)//2, (140-image.height)//2))
    out = BytesIO()
    card.save(out, format="WEBP", quality=90, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def thumbnail_item(item, meshes):
    """Bake one card in the assembled pose. Return None for mesh-only models."""
    bodies = [(meshes[p["mesh"]], p["color"]) for p in item["parts"]]
    if not bodies or not all(m.get("surface") for m, _ in bodies):
        return None
    if len(bodies) == 1:
        mesh, color = bodies[0]
        return thumbnail(mesh["surface"], mesh["lo"], mesh["hi"], item["camera"], color)

    # Every body uses the same orthographic frame and pixel pitch. Keep
    # the nearest visible normal, depth and color per ray before shading
    # so silhouette and contact edges account for neighboring bodies.
    lo = np.min([m["lo"] for m, _ in bodies], axis=0)
    hi = np.max([m["hi"] for m, _ in bodies], axis=0)
    for i, (mesh, color) in enumerate(bodies):
        hits, depth = _render(mesh["surface"], lo, hi, item["camera"])
        if i == 0:
            nearest = np.zeros_like(hits)
            z = depth.copy()
            colors = np.zeros((*hits.shape, 3), dtype=np.float32)
        visible = (hits != 0) & ((nearest == 0) | (depth > z))
        nearest[visible] = hits[visible]
        z[visible] = depth[visible]
        colors[visible] = ImageColor.getrgb(color)
    return _card(_shade(nearest, z, np.moveaxis(colors, -1, 0)))
