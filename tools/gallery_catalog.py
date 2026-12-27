"""Build the gallery index from the same IDs and source annotations as tools/bench.py."""
from pathlib import Path
import json
import re

def main():
    root=Path(__file__).resolve().parents[1]
    docs=root/'docs'
    summary=json.loads((docs/'native-summary.json').read_text(encoding='utf8'))
    results=json.loads((docs/'native-cases.json').read_text(encoding='utf8'))
    flags=set(summary['workarounds'])
    annotations={}
    for source in sorted((root/'src').rglob('*.blood')):
        if not source.is_file():
            continue
        for line,text in enumerate(source.read_text(encoding='utf8').splitlines(),1):
            match=re.match(r'^\s*// workaround ([\w/-]+): (.+)$',text)
            if match:
                name,reason=match.groups()
                annotations[name]={'reason':reason.strip(),'file':source.relative_to(root).as_posix(),'line':line}
    catalog=[]
    for case in results['cases']:
        if case['outcome']!='pass':
            continue
        key=case['case']
        row=dict(id=key,outcome=case['outcome'],volume=case.get('volume'),area=case.get('area'),
                 workaround=key in flags,step=case.get('measured')=='step')
        if row['workaround']:
            row['construction']=annotations[key]
        catalog.append(row)
    assert {row['id'] for row in catalog if row['workaround']}==flags
    assert len(catalog)==summary['outcomes']['pass']
    (docs/'gallery.json').write_text(json.dumps(catalog,separators=(',',':')),encoding='utf8')
    print(len(catalog),'models,',len(flags),'with alternate constructions')

if __name__=='__main__':
    main()
