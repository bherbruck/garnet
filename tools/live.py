"""Local, dependency-free interactive Garnet editor. Run under Linux, WSL or Windows with WSL installed."""
import argparse
from fast_history import history
import model_routes
import re
import sys
import webbrowser
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import tempfile
import threading
from functools import lru_cache

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {"s-curve": "S-profile extrusion", "chain": "Machined pedestal", "carved": "Intersecting ports",
            "fused": "Three-axis joint", "sphere": "Seeded sphere cuts", "box": "Seeded block cuts",
            "radial": "Radial joins", "inverse": "Inverted cutters", "carved-cube":"Cube with crossing channels", "crossing":"Joined cutting tools", "s-curve-r2":"S profile, 2 mm radius",
            "rounded-s":"S with four rounded corners", "bloom":"Bloom · circle to organic",
            "surge":"Surge · offset lobes", "ribbon":"Ribbon · circle to rounded S",
            "crown":"Crown · rounded S to organic", "flare":"Flare · rounded box to S",
            "nozzle":"Nozzle · rectangle to ellipse", "flower":"Four-petal pocket",
            "cadfs-loft":"CADFS · waisted transition",
            "bloom-socket":"Bloom pedestal", "duct":"Hollow lobed duct",
            "trefoil":"Trefoil manifold", "vent":"Sculpted vent", "cadfs-arc":"CADFS · matched arcs", "cadfs-notch":"CADFS · notch to rectangle", "cadfs-rescued":"CADFS · realigned profiles"}
lock = threading.Lock()

@lru_cache(maxsize=3)
def evaluate(payload, mode):
    with tempfile.TemporaryDirectory(prefix="garnet-", dir=work) as temp:
        if mode=="surface":
            # Reuse only a fully matching, finished history. Edits always regenerate.
            obj = json.loads(payload)
            stop = obj.pop("stop",0)
            mesh = ROOT / "examples" / "meshes" / "duct.bin"
            if (stop in (0,len(obj["features"])) and mesh.is_file()
                and obj==json.loads((ROOT/"examples/profiles/duct.json").read_text(encoding="utf-8-sig"))):
                return mesh.read_bytes(),None,""
            step = Path(temp,"solid.step")
            dest = Path(temp,"surface.bin")
            stepdata,_,notes = evaluate(payload,"step")
            step.write_bytes(stepdata)
            p = subprocess.run([sys.executable,"-B","tools/surface.py",step,dest,"--quadratic"],
                               cwd=ROOT,capture_output=True,timeout=150)
            if p.returncode:
                err = p.stderr.decode(errors="replace").strip()
                raise ValueError(err.splitlines()[-1][:440] if err else "Surface meshing failed")
            return dest.read_bytes(), None, notes
        if mode == "align":
            return align(json.loads(payload)), None, ""
        source = Path(temp, "source.json")
        dest = Path(temp, "preview." + {"mesh":"obj","refine":"obj","contacts":"json","resolve":"json","step":"step","stl":"stl","fair_stl":"stl"}[mode])
        source.write_bytes(payload)
        if mode in ("stl","fair_stl"):
            from mesh_recovery import recover
            report = recover(source, dest, exe=exe, refine=mode=="fair_stl")
            if dest.stat().st_size > 48000000:
                raise ValueError("STL too large for the editor. Use tools/mesh_recovery.py.")
            warning = " ".join(report["warnings"])
            return dest.read_bytes(), None, warning
        if mode == "step":
            command = [sys.executable,"-B","tools/export.py",source,dest]
        elif os.name == "nt":
            command = ["wsl.exe","--exec","./" + exe.relative_to(ROOT).as_posix(),"--"+mode,
                       source.relative_to(ROOT).as_posix(),dest.relative_to(ROOT).as_posix()]
        else:
            command = [exe, "--"+mode, source, dest]
        p = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=120 if mode=="step" else 30)
        if p.returncode:
            raise ValueError(p.stderr.decode(errors="replace").strip()[-450:] or "Mesh build failed")
        if dest.stat().st_size > 48000000:
            raise ValueError("Preview too large. Increase the pitch.")
        stats = re.search(rb"volume: ([-+.eE0-9]+), area: [^,]+, shells: ([0-9]+)",p.stdout)
        notes = [line.split("UserWarning: ",1)[1] for line in p.stderr.decode(errors="replace").splitlines()
                 if mode=="step" and "UserWarning: " in line]
        return dest.read_bytes(), stats.groups() if stats else None, " ".join(notes)

def align(h):
    from fractions import Fraction
    from itertools import islice
    from seam_search import alternatives
    try:
        from check_sweep import audit
    except ImportError as e:
        raise ValueError("Finding alternate seams requires NumPy.") from e
    f, = h["features"]
    if f["kind"] != "loft":
        raise ValueError("A standalone loft is required")
    # The same end contours can admit several different wall geometries.
    # The client must explicitly apply a proposal before it enters history.
    original = json.loads(json.dumps(h))
    for attempt,(u,v) in enumerate(islice(alternatives(f),1,25),1):
        f["lower"]["seam"], f["upper"]["seam"] = u,v
        payload = json.dumps(h,allow_nan=False).encode()
        try:
            net = json.loads(evaluate(payload,"resolve")[0],parse_float=Fraction)
            if not audit(net,min(40,2048 // (len(net["patches"])//3)))["passed"]:
                continue
            evaluate(payload,"mesh")
            return json.dumps(dict(proposal=h,attempts=attempt)).encode()
        except ValueError:
            continue
    # Match corners and split spans without fitting new end curves.
    # Resolve each section separately to canonicalize seams, winding and weights.
    from rematch import Loop, propose, verify_end
    loops = []
    for side in ("lower","upper"):
        section = original["features"][0][side]
        single = dict(features=[dict(id="section",kind="custom",op="base",height=1,section=section)])
        plan = json.loads(evaluate(json.dumps(single,allow_nan=False).encode(),"resolve")[0])
        loops.append(Loop(dict(kind="custom", spans=plan["features"][0]["spans"])))
    for attempt,(lower,upper,ma,mb,params) in enumerate(propose(*loops,limit=30),1):
        f["lower"], f["upper"] = lower,upper
        payload = json.dumps(h,allow_nan=False,separators=(",",":")).encode()
        if len(payload)>200000:
            continue
        try:
            raw = evaluate(payload,"resolve")[0]
            net = json.loads(raw,parse_float=Fraction)
            if not audit(net, min(128, 4096 // len(ma)))["passed"]:
                continue
            patches = json.loads(raw)["patches"]
            n = len(ma)
            error = max(verify_end(loops[0],ma,[p["rows"][0] for p in patches[:n]]),
                        verify_end(loops[1],mb,[p["rows"][-1] for p in patches[2*n:]]))
            if not error < 1e-8:
                continue
            evaluate(payload,"mesh")
            return json.dumps(dict(proposal=h,attempts=attempt,spans=n,error=error)).encode()
        except ValueError:
            continue
    raise ValueError("No passing match within the seam and subdivision search limits.")

def native_history(request):
    program = request["program"]
    nodes = program["nodes"]
    stop = request["through"]
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 1200:
        raise ValueError("Expected one to 1200 features")
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]{0,100}",stop) or not any(n["id"] == stop for n in nodes):
        raise ValueError("Unknown feature")
    if any(n.get("cmd") in ("read_step","sew") for n in nodes):
        raise ValueError("Use the command-line tool to import external geometry")
    if not request.get('step'):
        return history.rebuild(exe,program,stop)
    with tempfile.TemporaryDirectory(prefix="history-", dir=work) as temp:
        source = Path(temp,"model.json")
        source.write_text(json.dumps(program,allow_nan=False),encoding="utf8")
        prefix = ["wsl.exe","--exec","python3"] if os.name=="nt" else [sys.executable]
        command = [*prefix,"-B","tools/feature_tree.py",source.relative_to(ROOT).as_posix(),
                   "--binary",exe.relative_to(ROOT).as_posix(),"--through",stop]
        if request.get("step"):
            command += ["--out",source.parent.relative_to(ROOT).as_posix()]
        result=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=65)
        if result.returncode:
            message=result.stderr.decode(errors="replace").strip().splitlines()
            raise ValueError(message[-1][:600] if message else "Native rebuild failed")
        if request.get("step"):
            path=Path(temp,"result.step")
            if not path.is_file():
                raise ValueError("No solid exists at this feature")
            if path.stat().st_size>48000000:
                raise ValueError("Large export. Use the command-line tool.")
            return path.read_bytes()
        return result.stdout

def editor_html():
    lod = (ROOT / "tools" / "lod.js").read_bytes()
    return template.read_bytes().replace(b"/*GARNET_LOD*/", lod)

class Editor(BaseHTTPRequestHandler):
    def send_data(self, status, data, kind="text/plain", stats=None, warning=""):
        self.send_response(status)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Type",kind + "; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        if warning:
            cleaned = " ".join(warning.split()).encode("ascii", "replace").decode("ascii")
            self.send_header("X-Garnet-Warning", cleaned[:900])
        if stats:
            self.send_header("X-Garnet-Volume",stats[0].decode("ascii"))
            self.send_header("X-Garnet-Shells",stats[1].decode("ascii"))
        self.end_headers()
        try:
            self.wfile.write(data)
        except ConnectionError:
            pass

    def local(self):
        allowed = {"localhost:" + str(port), "127.0.0.1:" + str(port)}
        host = self.headers.get("Host")
        return host in allowed and self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        if model_routes.get(self):
            return
        if self.path in ("/", "/index.html"):
            return self.send_data(200, editor_html(), "text/html")
        reports = {"/history":"scoreboard.html", "/bench":"scoreboard.html", "/springcraft.html":"springcraft.html"}
        if self.path in reports:
            path = ROOT / "docs" / reports[self.path]
            if path.is_file():
                return self.send_data(200, path.read_bytes(), "text/html")
            return self.send_error(404)
        if self.path == "/examples":
            data = [{"key": key, "title": title, "history": json.loads(f.read_text(encoding="utf-8-sig"))}
                    for key,title in EXAMPLES.items()
                    if (f := ROOT / "examples" / "profiles" / (key+".json")).is_file()]
            return self.send_data(200,json.dumps(data).encode(),"application/json")
        self.send_error(404)

    def do_POST(self):
        if self.path=="/gallery-detail" and self.local() and self.headers.get_content_type()=="application/json":
            from detail_worker import request
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 1<=size<=2048:
                    raise ValueError("Invalid view")
                result=request(model_routes.MODELS,json.loads(self.rfile.read(size)))
                return self.send_data(200 if result else 204,result,"model/gltf-binary")
            except (ValueError,KeyError,TypeError,OverflowError,RecursionError):
                return self.send_error(400,"Invalid view or unavailable surface")
        if not self.local() or self.path not in ("/history-rebuild","/mesh", "/refine", "/fair_stl", "/contacts", "/step", "/stl", "/align", "/surface"):
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length","0"))
            if not 0 < n <= (1200000 if self.path=="/history-rebuild" else 200000):
                raise ValueError("Unsupported request size")
            body = self.rfile.read(n)
            if self.path=="/history-rebuild":
                if self.headers.get_content_type()!="application/json":
                    raise ValueError("Supply JSON")
                request=json.loads(body)
                payload=native_history(request)
                return self.send_data(200,payload,kind="application/step" if request.get("step") else "application/json")
            scene = json.loads(body)
            if not isinstance(scene,dict) or not isinstance(scene.get("features"), list):
                raise ValueError("Supply a Garnet history")
            with lock:
                data, stats, warning = evaluate(body, self.path[1:])
            self.send_data(200, data, kind="application/octet-stream" if self.path in ("/stl","/fair_stl","/surface") else "text/plain", stats=stats, warning=warning)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.TimeoutExpired, OSError) as exc:
            self.send_data(400, str(exc).encode())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open",action="store_true",help="open the local editor in the default browser")
    parser.add_argument("--port", type=int, default=8743)
    parser.add_argument("--exe", type=Path, default=ROOT / "bin" / "garnet-linux-x86_64")
    parser.add_argument("--template", type=Path, default=ROOT / "tools" / "live.html")
    args = parser.parse_args()
    template, exe, port = args.template.resolve(), args.exe.resolve(), args.port
    work = ROOT / ".blood" / "preview"
    work.mkdir(parents=True, exist_ok=True)
    if not template.is_file() or not os.access(exe, os.X_OK):
        parser.error("Missing editor template or executable")
    if args.open:
        import urllib.request
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/",timeout=1) as response:
                if response.read()==editor_html():
                    webbrowser.open(f"http://127.0.0.1:{port}/#duct")
                    sys.exit(0)
        except OSError:
            pass
    with ThreadingHTTPServer(("127.0.0.1", port), Editor) as server:
        threading.Thread(target=history.warmup,args=(exe,),daemon=True).start()
        print(f"Open http://127.0.0.1:{port}/ in your browser. Press Ctrl+C to stop.", flush=True)
        if args.open:
            webbrowser.open(f"http://127.0.0.1:{port}/#duct")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
