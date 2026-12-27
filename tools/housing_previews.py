"""Build offline previews from the four native housing feature histories."""
import argparse
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path
from feature_tree import Kernel, execute, DEFAULT, ROOT

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    docs=ROOT/'docs'
    cli.add_argument('--catalog',type=Path,default=docs/'histories.jsonl.gz')
    cli.add_argument('--binary',type=Path,default=DEFAULT)
    args=cli.parse_args()
    data={}
    checks={}
    with gzip.open(args.catalog,'rt',encoding='utf8') as f, Kernel(args.binary) as k:
        for doc in map(json.loads,f):
            if doc["family"] not in {"part-housings-"+kind for kind in
                    ("enclosure","gearbox","pillow-block","motor-mount")}:
                continue
            name=doc['case']
            print(name,flush=True)
            timeline=execute(k,{**doc,'preview':True},save_steps=True)
            views={}
            summary=[]
            for row in timeline:
                if not row.get('preview'):
                    raise RuntimeError(f"{name} at {row['id']} has no preview")
                pos,tri=row['preview']
                if not all(math.isfinite(c) for p in pos for c in p):
                    raise ValueError('nonfinite coordinates')
                def triple(a,b,c):
                    return sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-c[(i+1)%3]*b[(i+2)%3]) for i in range(3))/6
                volume=math.fsum(triple(*(pos[j] for j in t)) for t in tri)
                edges=collections.Counter((a,b) for t in tri for a,b in zip(t,t[1:]+t[:1]))
                unmatched=sum(n!=edges[b,a] for (a,b),n in edges.items())
                if unmatched or any(count!=1 for count in edges.values()):
                    raise ValueError(f'unpaired or repeated directed edge at {name} {row["id"]}')
                exact=row['solids'][0]['volume']
                if not (volume>0.0 and exact>0.0):
                    raise ValueError('nonpositive volume')
                summary.append(dict(id=row['id'],triangles=len(tri),unpaired_by_index=unmatched,
                                    mesh_volume=volume,native_volume=exact))
                views[row['id']]=row['preview']
            data[name]=views
            checks[name]=summary
    if len(data)!=4:
        raise ValueError('incomplete housing histories')
    with gzip.GzipFile(docs/'housing-previews.jsonl.gz','wb',mtime=0,compresslevel=5) as output:
        for item in data.items():
            output.write((json.dumps(item,separators=(',',':'))+'\n').encode())
    (docs/'housing-previews.json').write_text(json.dumps(dict(
        binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(),
        steps=sum(map(len,checks.values())),cases=checks),indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    main()

