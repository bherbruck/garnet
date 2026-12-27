"""Isolate the optional OCCT viewer from the live editor. One warm process."""
import atexit
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import threading

def run():
    # Reserve the pipe for framed replies even if a STEP reader prints warnings.
    out = os.fdopen(os.dup(sys.stdout.fileno()), 'wb')
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    from surface_detail import refine
    for line in sys.stdin.buffer:
        try:
            path, view = json.loads(line)
            payload = refine(Path(path),view) or b''
        except Exception as exc:
            print(type(exc).__name__,str(exc)[:200],file=sys.stderr,flush=True)
            payload = b''
        out.write(struct.pack('<I',len(payload)))
        out.write(payload)
        out.flush()

def validate(folder, payload):
    ident = payload['id']
    if not isinstance(ident,str) or not re.fullmatch('[a-z0-9-]{1,120}/[a-z0-9-]{1,180}',ident):
        raise ValueError('Invalid model')
    path = folder/(ident+'.step')
    if not path.is_file() or path.stat().st_size>4_000_000:
        raise ValueError('No interactive source')
    view={'cameraLocal':True}
    for k in ['width','height','scale']:
        v=float(payload[k])
        if not 0<v<=(1e12 if k=='scale' else 12000):
            raise ValueError('Invalid scale')
        view[k]=v if k=='scale' else round(v)
    for k in ['right','up','center']:
        v=payload[k]
        if not isinstance(v,list) or len(v)!=3 or not all(math.isfinite(a) and abs(a)<1e13 for a in v):
            raise ValueError('Invalid camera vector')
        if k!='center' and abs(math.hypot(*v)-1)>.000001:
            raise ValueError('Invalid camera direction')
        view[k]=v
    if abs(sum(a*b for a,b in zip(view['right'],view['up'])))>.000001:
        raise ValueError('Invalid camera axes')
    return path,view

lock=threading.Lock()
child=None
def stop():
    global child
    if child is not None:
        if child.poll() is None:
            child.kill()
        child.wait()
        child=None
atexit.register(stop)

def request(folder, payload):
    global child
    path,view=validate(folder,payload)
    if not lock.acquire(timeout=18):
        return b''
    try:
        if child is None or child.poll() is not None:
            child=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).resolve())],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        proc=child
        timer=threading.Timer(18,proc.kill)
        timer.daemon=True
        timer.start()
        try:
            proc.stdin.write(json.dumps([str(path),view]).encode()+b'\n')
            proc.stdin.flush()
            size=struct.unpack('<I',proc.stdout.read(4))[0]
            if size>48_000_000:
                stop()
                return b''
            result=proc.stdout.read(size)
            return result if len(result)==size and result.startswith(b'glTF') else b''
        finally:
            timer.cancel()
    except (struct.error,OSError):
        stop()
        return b''
    finally:
        lock.release()

if __name__=='__main__':
    run()
