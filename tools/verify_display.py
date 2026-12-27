"""Audit camera-local surface patches from the local Garnet server with NumPy."""
import argparse
import json
import struct
from urllib.request import Request,urlopen
import numpy as np


def check(url, name, scale, center):
    right = np.array([1.,1.,0.])/np.sqrt(2)
    up = np.array([-1.,1.,2.])/np.sqrt(6)
    view = dict(id=name, scale=scale, center=center, right=right.tolist(), up=up.tolist(), width=800,height=600)
    req = Request(url+'/gallery-detail', data=json.dumps(view).encode(),headers={'Content-Type':'application/json'})
    with urlopen(req, timeout=40) as r:
        assert r.status==200,(name,r.status)
        content = r.read()
    assert content[:4]==b'glTF'
    n = struct.unpack_from('<I',content,12)[0]
    doc = json.loads(content[20:20+n])
    extras=doc['meshes'][0]['extras']
    assert extras['cameraLocal'] and extras['scale']==scale
    assert extras['maxSampleErrorPx'] <= extras['pixelTolerance'] <= .2
    pos,normal,idx=[np.frombuffer(content, dtype='<u4' if i==2 else '<f4',
                                count=v['byteLength']//4,offset=28+n+v['byteOffset']).reshape(-1,3)
                    for i,v in enumerate(doc['bufferViews'])]
    assert np.isfinite(pos).all() and np.isfinite(normal).all() and len(idx) and idx.max()<len(pos)
    assert np.max(abs(np.linalg.norm(normal,axis=1)-1))<1.e-5
    # Weld exact positions across independent face normals. A viewport
    # boundary may only have single-sided edges outside the visible region.
    points, ids = np.unique(pos,axis=0,return_inverse=True)
    tris = ids.reshape(-1)[idx]
    edges = np.sort(np.vstack([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]]),axis=1)
    unique, count = np.unique(edges,axis=0,return_counts=True)
    boundary = points[unique[count==1],:2]*scale
    # The midpoint of an interior open edge should never land on screen.
    gaps = np.sum(np.all(abs(boundary.mean(axis=1)) < (400,300),axis=1))
    assert gaps==0,(name,scale,gaps)
    return dict(model=name, pixels_per_mm=scale, triangles=len(idx), interior_open_edge_midpoints=int(gaps),
                sampled_error_px=extras['maxSampleErrorPx'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8743')
    args=parser.parse_args()
    rows=[check(args.url,name,scale,center) for name,center in (
        ('nurbs/oblique-hollow-pipe-cross',[0.,0.,30.]),
        ('swept/drum-end-screwed-through-rod',[0.,0.,10.]))
          for scale in (250, 2000, 100000, 1000000)]
    print(json.dumps(rows,indent=2))
