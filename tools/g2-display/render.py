from pathlib import Path
import json, sys, gzip, collections, subprocess, os, re, math
binary=sys.argv[1]
history=Path(sys.argv[2])
root=Path(sys.argv[4])
pat=re.compile(sys.argv[3])
worker=subprocess.Popen([binary,'--conformance'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
seen=collections.Counter()
failed=collections.Counter()
def req(d):
 worker.stdin.write(json.dumps(d)+'\n');worker.stdin.flush()
 return json.loads(worker.stdout.readline()).get('ok')
def save(cid,node,mesh):
 p=root/cid/(node+'.json.gz');p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_suffix('.tmpg2')
 vertices=[];ids=[];index={}
 for v in mesh['positions']:
  key=tuple(round(x,9) for x in v)
  if key not in index:index[key]=len(vertices);vertices.append(v)
  ids.append(index[key])
 triangles=[[ids[a],ids[b],ids[c]] for a,b,c in mesh['triangles']]
 triangles=[t for t in triangles if len(set(t))==3]
 edges=collections.Counter()
 oriented=collections.Counter()
 vol=0
 for a,b,c in triangles:
  for u,v in ((a,b),(b,c),(c,a)):edges[min(u,v),max(u,v)]+=1;oriented[u,v]+=1
  x,y,z=vertices[a];X,Y,Z=vertices[b];xx,yy,zz=vertices[c]
  vol+=x*(Y*zz-Z*yy)+y*(Z*xx-X*zz)+z*(X*yy-Y*xx)
 bad=sum(v!=2 for v in edges.values())
 if bad or any(v!=1 or oriented[b,a]!=1 for (a,b),v in oriented.items()) or not (vol>0 and math.isfinite(vol)):
  print('bad',cid,node,bad,vol/6,flush=True);return False
 with gzip.open(tmp,'wt',encoding='utf8',compresslevel=2) as f:json.dump([vertices,triangles],f,separators=(',',':'))
 tmp.replace(p)
 return True
for line in gzip.open(history,'rt'):
 d=json.loads(line)
 nodes=d['nodes'];cid=d['case']
 if not all(re.fullmatch(r'[\w.-]+',v) and v not in ('.','..') for v in [cid]+[n['id'] for n in nodes]):raise ValueError('Invalid history identifier')
 if not any(pat.fullmatch(n['cmd']) for n in nodes):continue
 if all((root/cid/(n['id']+'.json.gz')).is_file() for n in nodes if pat.fullmatch(n['cmd'])):continue
 req(dict(cmd='reset'))
 handles={}
 for obj in nodes:
  n=obj.copy();key=n.pop('id')
  for tag in ('s','a','b'):
   if tag in n and isinstance(n[tag],str):n[tag]=handles.get(n[tag],0)
  h=req(n);handles[key]=h
  if not pat.fullmatch(n['cmd']):continue
  if (root/cid/(key+'.json.gz')).is_file():continue
  if not h:failed[d['family']]+=1;continue
  m=req(dict(cmd='mesh',s=h,tolerance=.02))
  if m and save(cid,key,m):seen[d['family']]+=1
  else:failed[d['family']]+=1
worker.stdin.close();worker.wait()
print('success',sum(seen.values()),seen,'failed',sum(failed.values()),failed)
