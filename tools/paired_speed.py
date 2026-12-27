"""Compare two unmodified Springcraft adapter reports on the same host and suite."""
from pathlib import Path
import json,statistics as st,sys,gzip,hashlib
from collections import Counter

def read(p):
    with (gzip.open(p,'rt',encoding='utf8') if str(p).endswith('.gz') else open(p,encoding='utf8')) as f:
        return json.load(f)

def summarize(times):
    return dict(timed=len(times),geomean_ms=st.geometric_mean(max(.001,x) for x in times),
                median_ms=st.median(times),p95_ms=st.quantiles(times,n=100,method='inclusive')[94],
                total_call_ms=sum(times))

def compare(left,right):
    a=read(left)
    b=read(right)
    assert a['suite']==b['suite'] and a['environment']==b['environment']
    tables=[{c['id']:c for c in run['cases']} for run in (a,b)]
    u,v=tables
    for t in tables:
        for c in t.values():
            c['operation']=c['test'].split('/')[0]
    assert u.keys()==v.keys()
    def run_info(d):
        return dict(kernel=d['kernel'],outcomes=Counter(c['result'] for c in d['cases']),wall_ms=d['wall_ms'])
    keys=sorted(k for k in u if all(t[k]['result']=='1e-7' and t[k]['time_ms'] is not None for t in tables))
    def group(ids,item='time_ms'):
        ids=[i for i in ids if all(t[i][item] is not None for t in tables)]
        if not ids:return None
        x,y=[summarize([t[k][item] for k in ids]) for t in tables]
        return dict(garnet=x,springrep=y,springrep_over_garnet=y['geomean_ms']/x['geomean_ms'],
                    faster_garnet=sum(u[k][item]<v[k][item] for k in ids))
    def aggregate(field):
        return {name:group(k for k in keys if u[k][field]==name) for name in sorted({u[k][field] for k in keys})}
    return dict(suite=a['suite'],environment=a['environment'],total=len(u),garnet=run_info(a),springrep=run_info(b),
                matched=group(keys),step_matched=group(keys,'step_ms'),operation=aggregate('operation'),
                tests=aggregate('test'),cases=[dict(id=k,test=u[k]['test'],garnet_ms=u[k]['time_ms'],springrep_ms=v[k]['time_ms']) for k in keys])

if __name__=='__main__':
    print(json.dumps(compare(*sys.argv[1:]),indent=2))

