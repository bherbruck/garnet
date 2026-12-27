"""Precompute gzip JSON previews by replaying original, unedited feature trees.

Run under Linux or WSL with the corresponding garnet binary. A previous cache
is reusable only for an identical document, renderer, and kernel. The report
and index live beside the output directory. They are not viewer assets.
"""
import argparse
import atexit
from collections import Counter
import gzip
import hashlib
import json
import math
import multiprocessing as mp
from pathlib import Path
import re
import shutil
import signal
import time

import feature_tree as ft
import record_tree

SAFE = re.compile(r"[a-zA-Z0-9_-]+")
kernel = None

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()

def signature(doc):
    return digest(json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())

def valid(mesh):
    if not isinstance(mesh,list) or len(mesh)!=2:
        return False
    points,tri=mesh
    n=len(points)
    return bool(n and tri) and all(
        len(p)==3 and all(math.isfinite(a) for a in p) for p in points
    ) and all(len(t)==3 and all(type(i) is int and 0<=i<n for i in t) for t in tri)

def stop():
    global kernel
    if kernel is not None:
        proc=kernel.proc
        kernel=None
        if proc.poll() is None:
            proc.kill()
        proc.wait()

def timeout(*_):
    raise TimeoutError("history exceeded worker time limit")

def init(opts):
    global args
    args=opts
    signal.signal(signal.SIGALRM,timeout)
    atexit.register(stop)

def save(out,mesh):
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=out.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(encode(mesh),compresslevel=2,mtime=0))
    tmp.replace(out)

def work(task):
    global kernel
    doc,prev=task
    case=doc["case"]
    out=args.output/case
    written=[]
    error=""
    final=doc.get("result") or doc["nodes"][-1]["id"]
    try:
        if prev:
            for node in prev:
                if not SAFE.fullmatch(node):
                    raise ValueError("unsafe cached ID")
                name=node+".json.gz"
                old=args.reuse/case/name
                if not old.is_file():
                    break
                out.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(old,out/name)
                written.append(node)
            else:
                return case,written,final in written,True,""
        if kernel is None:
            kernel=ft.Kernel(args.binary)
        signal.alarm(args.timeout)
        if len(doc["nodes"])>30 or "pattern" in doc["family"].lower():
            rows=ft.execute(kernel,{**doc,"preview":True},check=False,stop=final,save_steps=False)
        else:
            rows=ft.execute(kernel,{**doc,"preview":True},check=False,save_steps=True)
        signal.alarm(0)
        for row in reversed(rows):
            mesh=row.get("preview")
            if mesh is None or row["id"] in written:
                continue
            if not valid(mesh):
                error="invalid mesh at "+row["id"]
                continue
            save(out/(row["id"]+".json.gz"),mesh)
            written.append(row["id"])
    except Exception as exc:
        signal.alarm(0)
        stop()
        error=str(exc)[:300]
    finally:
        signal.alarm(0)
    return case,written,final in written,False,error

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--binary",type=Path,default=ft.DEFAULT)
    parser.add_argument("--reuse",type=Path)
    parser.add_argument("--jobs",type=int,choices=(1,2,3),default=1)
    parser.add_argument("--timeout",type=int,default=24)
    parser.add_argument("--include-g2",action="store_true")
    parser.add_argument("--limit",type=int)
    opts=parser.parse_args()
    if opts.timeout<1:
        parser.error("timeout must be positive")
    if opts.output.exists() and any(opts.output.iterdir()):
        parser.error("choose a fresh output directory")
    opts.output.mkdir(parents=True,exist_ok=True)
    version=digest(b"".join(f.read_bytes() for f in (
        opts.binary,Path(ft.__file__),Path(record_tree.__file__),Path(__file__))))
    reuse={}
    if opts.reuse:
        old=json.loads(Path(str(opts.reuse)+".index.json").read_bytes())
        if old["version"]==version:
            reuse=old["cases"]
    docs={}
    count=Counter()
    start=time.monotonic()
    with gzip.open(opts.input,"rt",encoding="utf8") as fh:
        for line in fh:
            doc=json.loads(line)
            count["input"]+=1
            case=doc["case"]
            if not SAFE.fullmatch(case) or case in docs:
                raise ValueError("unsafe or duplicate case "+repr(case))
            if not doc["nodes"]:
                count["empty"]+=1
                continue
            if not opts.include_g2 and any("g2" in n["cmd"].lower() for n in doc["nodes"]):
                count["skip_g2"]+=1
                continue
            docs[case]=doc
            if opts.limit and len(docs)>=opts.limit:
                break
    count["eligible"]=len(docs)
    count["nodes"]=sum(len(d["nodes"]) for d in docs.values())
    index={"version":version,"input":digest(opts.input.read_bytes()),"cases":{}}
    def tasks():
        for huge in (False,True):
            for case,doc in sorted(docs.items(),key=lambda item:'fillet' not in item[1]['family']):
                if (len(doc["nodes"])>30)!=huge:
                    continue
                old=reuse.get(case,{})
                prev=old.get("written") if old.get("digest")==signature(doc) and not old.get("error") else None
                yield doc,prev
    def report():
        print(round(time.monotonic()-start,1),dict(count),flush=True)
    report()
    with mp.get_context("fork").Pool(opts.jobs,init,(opts,)) as pool:
        for case,written,final,reused,error in pool.imap_unordered(work,tasks(),chunksize=1):
            doc=docs[case]
            count["done"]+=1
            count["cached"]+=bool(written)
            count["final"]+=final
            count["files"]+=len(written)
            count["errors"]+=bool(error)
            count["reused"]+=reused
            index["cases"][case]=dict(digest=signature(doc),written=written,final=final,error=error)
            if count["done"]%100==0:
                report()
    report()
    index["counts"]=dict(count)
    Path(str(opts.output)+".index.json").write_bytes(encode(index))

if __name__=="__main__":
    main()
