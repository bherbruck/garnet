"""Serve native preview caches from the local loopback editor only."""
import json
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import threading

_worker=threading.Lock()

def display_file(folder,name,level):
    source=folder/(name+'.step')
    output=folder/(name+('.'+level if level else '')+'.glb')
    if output.is_file() or not source.is_file() or source.stat().st_size>4*1024*1024:
        return output
    if not _worker.acquire(timeout=10):
        return output
    try:
        if not output.is_file():
            subprocess.run([sys.executable,'-B',str(ROOT/'tools'/'tessellate.py'),
                            str(source),'--lod',level or 'medium','--output',str(output)],
                           timeout=35,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
    except (OSError,subprocess.TimeoutExpired):
        pass
    finally:
        _worker.release()
    return output

ROOT=Path(__file__).resolve().parents[1]
MODELS=Path(os.environ.get('GARNET_GALLERY',ROOT/'gallery'))
PREVIEWS=Path(os.environ.get('GARNET_HISTORY_CACHE',ROOT/'previews'))

def send_file(editor,path,content,compressed=False):
    if not path.is_file():
        editor.send_error(404)
        return
    with path.open('rb') as data:
        editor.send_response(200)
        editor.send_header('Content-Type',content)
        editor.send_header('Content-Length',str(os.fstat(data.fileno()).st_size))
        editor.send_header('X-Content-Type-Options','nosniff')
        if compressed:
            editor.send_header('Content-Encoding','gzip')
        editor.send_header('Cache-Control','private,max-age=600' if path.suffix not in ('.html','.json','.gz','.js') else 'no-cache')
        if path.suffix=='.step':
            editor.send_header('Content-Disposition','attachment; filename="'+path.name+'"')
        editor.end_headers()
        try:
            shutil.copyfileobj(data,editor.wfile,256*1024)
        except ConnectionError:
            pass

def get(editor):
    url=editor.path.partition('?')[0]
    if url in ('/gallery','/gallery/'):
        send_file(editor,ROOT/'tools'/'gallery.html','text/html; charset=utf-8')
    elif url=='/adaptive.js':
        send_file(editor,ROOT/'tools'/'adaptive.js','text/javascript')
    elif url=='/models.json':
        send_file(editor,ROOT/'docs'/'gallery.json','application/json')
    elif m:=re.fullmatch(r'/model/([a-z0-9-]{1,120})/([a-z0-9-]{1,180})(?:\.(fine|ultra))?\.glb',url):
        send_file(editor,display_file(MODELS/m[1],m[2],m[3]),'model/gltf-binary')
    elif m:=re.fullmatch(r'/(thumb|model)/([a-z0-9-]+)/([a-z0-9-]+)\.(stl|step|png)',url):
        kind,cat,name,suffix=m.groups()
        send_file(editor,MODELS/cat/(name+'.'+suffix),{'png':'image/png','stl':'model/stl','step':'application/step'}[suffix])
    elif m:=re.fullmatch(r'/preview/([a-zA-Z0-9_-]{1,190})/([a-zA-Z0-9_-]{1,100})',url):
        path=PREVIEWS/m[1]/(m[2]+'.json.gz')
        if path.is_file():
            send_file(editor,path,'application/json',True)
        else:
            editor.send_data(200,b'null','application/json')
    else:
        return False
    return True

