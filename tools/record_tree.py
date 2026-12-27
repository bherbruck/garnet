"""Record construction commands from a separate, single-threaded conformance run.

Usage as the adapter: python3 tools/record_tree.py /tmp/trace.jsonl bin/garnet-linux-x86_64
Commands and replies pass through byte for byte. The trace contains no scored
measurements. Calibration exits before a reset, so it emits no case.
"""
import hashlib
import json
import subprocess
import sys

BUILD = set("""box cylinder cone sphere torus slab extrude revolve sweep sweep_path loft
    loft_through screw union difference intersection union_all difference_all
    affine transform offset offset_faces move_faces delete_faces fillet fillet_radii
    chamfer chamfer_distances chamfer_two fillet_faces full_round fillet_variable
    fillet_conic fillet_g2 fillet_setback fillet_setback_g2 thicken shell draft
    split read_step sew""".split())
ONE = {"s","a","b","target"}
MANY = {"tools","solids"}

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

class Recorder:
    def __init__(self):
        self.handles={}
        self.steps={}
        self.nodes=[]
        self.seen={}
        self.unresolved=False

    def record(self,req,reply):
        cmd=req["cmd"]
        ok=reply.get("ok")
        if cmd=="write_step" and isinstance(ok,str) and req.get("s") in self.handles:
            self.steps[digest(ok)]=self.handles[req["s"]]
        if cmd not in BUILD or "ok" not in reply:
            return
        if cmd=="read_step":
            h=digest(req["text"])
            if h not in self.steps:
                # Do not copy source STEP files into a public feature tree.
                self.unresolved=True
                return
            req={"cmd":"roundtrip","s":self.steps[h]}
        else:
            req=dict(req)
            try:
                for k in req.keys() & ONE:
                    if type(req[k]) is int:
                        req[k]=self.handles[req[k]]
                for k in req.keys() & MANY:
                    req[k]=[self.handles[i] for i in req[k]]
            except KeyError:
                self.unresolved=True
                return
        key=json.dumps(req,sort_keys=True,separators=(",",":"))
        if key in self.seen:
            name=self.seen[key]
        else:
            name=f"{len(self.nodes)+1:03d}-{req['cmd']}"
            self.seen[key]=name
            self.nodes.append({"id":name,**req})
        if type(ok) is int:
            self.handles[ok]=name
        elif cmd=="split":
            for index,h in enumerate(ok):
                self.handles[h]=f"{name}.{index}"

def main():
    out,binary=sys.argv[1:3]
    constructive=sys.argv[3:]==["--constructive"]
    proc=subprocess.Popen([binary,"--conformance"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def configure():
        if constructive:
            proc.stdin.write(b'{"cmd":"enable_constructive"}\n')
            proc.stdin.flush()
            if json.loads(proc.stdout.readline())!={"ok":None}:
                raise RuntimeError("Constructive mode unavailable")
    configure()
    rec=Recorder()
    with open(out,"a",encoding="utf8") as f:
        try:
            for line in sys.stdin.buffer:
                proc.stdin.write(line)
                proc.stdin.flush()
                reply=proc.stdout.readline()
                if not reply:
                    raise RuntimeError("Native adapter closed unexpectedly")
                # Skip large point lists and display data on the hot path.
                cmd=json.loads(line)
                if cmd["cmd"]=="reset":
                    f.write(json.dumps({"nodes":rec.nodes,"external_input":rec.unresolved},separators=(",",":"))+"\n")
                    f.flush()
                    rec=Recorder()
                    configure()
                elif cmd["cmd"] in BUILD or cmd["cmd"]=="write_step":
                    rec.record(cmd,json.loads(reply))
                sys.stdout.buffer.write(reply)
                sys.stdout.buffer.flush()
        finally:
            proc.stdin.close()
            proc.wait()
if __name__=="__main__":
    main()
