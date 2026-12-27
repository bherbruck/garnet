"""Independent OCCT check of the input solids in paired timing reports."""
from paired_speed import read
import sys,json
from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeSphere,BRepPrimAPI_MakeTorus,BRepPrimAPI_MakeCone
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse,BRepAlgoAPI_Cut,BRepAlgoAPI_Common
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

def build(d):
    k=d['kind']
    if k=='boolean':
        a,b=build(d['a']),build(d['b'])
        op={'union':BRepAlgoAPI_Fuse,'difference':BRepAlgoAPI_Cut,'intersection':BRepAlgoAPI_Common}[d['op']](a,b)
        assert op.IsDone()
        return op.Shape()
    f=d['frame']
    ax=gp_Ax2(gp_Pnt(*f['origin']),gp_Dir(*f['z']),gp_Dir(*f['x']))
    if k=='box':return BRepPrimAPI_MakeBox(ax,*d['size']).Shape()
    if k=='sphere':return BRepPrimAPI_MakeSphere(ax,d['radius']).Shape()
    if k=='cylinder':return BRepPrimAPI_MakeCylinder(ax,d['radius'],d['height']).Shape()
    if k=='cone':return BRepPrimAPI_MakeCone(ax,d['bottom'],d['top'],d['height']).Shape()
    if k=='torus':return BRepPrimAPI_MakeTorus(ax,d['major'],d['minor']).Shape()
    raise ValueError(k)

def compare(a,b):
    peers={i['id']:i for i in read(b)['cases']}
    for x in read(a)['cases']:
        if x['family'] not in ('long-chains','random-chains'):continue
        y=peers[x['id']]
        assert x['a']==y['a'] and x['ops'][0]['op']==y['ops'][0]['op']=='a'
        row=dict(id=x['id'],garnet=x['ops'][0]['volume'],springrep=y['ops'][0]['volume'])
        try:
            solid=build(x['a'])
            assert BRepCheck_Analyzer(solid).IsValid()
            p=GProp_GProps()
            BRepGProp.VolumeProperties_s(solid,p,1e-10)
            row.update(occt=p.Mass())
        except Exception as e:row.update(error=str(e)[:130])
        yield row

if __name__=='__main__':
    print(json.dumps(list(compare(*sys.argv[1:])),indent=2))

