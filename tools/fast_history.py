"""Persistent, isolated native history worker. A reset precedes each program."""
import atexit
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from feature_tree import Kernel, ModelError, execute, ROOT

def serve(binary):
    with Kernel(binary) as k:
        for line in sys.stdin:
            try:
                program,stop=json.loads(line)
                if program is None:
                    k.ask('reset')
                    result=[]
                else:
                    result=execute(k,program,stop=stop)
                print(json.dumps(result,separators=(',',':'),allow_nan=False),flush=True)
            except Exception as e:
                print(json.dumps({'error':str(e)[:500]}),flush=True)
                if k.proc.poll() is not None:
                    break

class Session:
    def __init__(self):
        self.proc=None
        self.key=None
        self.lock=threading.Lock()
        atexit.register(self.close)
    def close(self):
        p=self.proc
        self.proc=None
        if p is not None and p.poll() is None:
            try:
                p.stdin.close()
                p.wait(timeout=2)
            except (OSError,subprocess.TimeoutExpired):
                p.kill()
    def start(self,exe):
        key=(exe,exe.stat().st_mtime_ns)
        if self.proc is None or self.key!=key or self.proc.poll() is not None:
            self.close()
            prefix=['wsl.exe','--exec','python3'] if os.name=='nt' else [sys.executable]
            self.proc=subprocess.Popen([*prefix,'-B','tools/fast_history.py',exe.relative_to(ROOT).as_posix()],
                cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.key=key
        return self.proc
    def warmup(self,exe):
        self.rebuild(exe,None,None)
    def rebuild(self,exe,program,stop):
        raw=json.dumps([program,stop],allow_nan=False,separators=(',',':')).encode()+b'\n'
        with self.lock:
            p=self.start(exe)
            timer=threading.Timer(65,p.kill)
            timer.daemon=True
            timer.start()
            try:
                p.stdin.write(raw)
                p.stdin.flush()
                reply=p.stdout.readline()
                if not reply:
                    self.close()
                    raise ValueError('The history worker stopped. Retry to start a clean session.')
                if reply.startswith(b'{'):
                    raise ValueError(json.loads(reply)['error'])
                if not reply.startswith(b'['):
                    self.close()
                    raise ValueError('Unexpected worker response')
                return reply
            finally:
                timer.cancel()

if __name__=='__main__':
    serve(Path(sys.argv[1]))
else:
    history=Session()

