"""Independently replay selected measurement assertions from Springrep's booleans.rs.
See docs/Springrep-MIT.txt for the upstream license. This is a partial port.
"""
import argparse
import json
from math import sqrt, pi, acos, cos, sin
from pathlib import Path
import subprocess
import os

REV = "b0c767c5e85cfd3091510fb0f6a57a26e2c81c8a"
ROOT = Path(__file__).resolve().parents[1]

def run(proc):
    def ask(cmd, **data):
        proc.stdin.write(json.dumps(dict(cmd=cmd, **data)) + "\n")
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        if "ok" not in reply:
            raise ValueError(str(reply))
        return reply["ok"]

    def frame(p,t=0):
        return dict(origin=p,x=[cos(t),sin(t),0],y=[-sin(t),cos(t),0],z=[0,0,1])
    def box(p, q):
        return ask("box",frame=frame(p),size=[b-a for a,b in zip(p,q)])
    def rod(p, r, h, turn=0):
        return ask("cylinder",frame=frame(p,turn),radius=r,height=h)
    def ball(p,r):
        return ask("sphere",frame=frame(p),radius=r)

    result = []
    def check(name,mode,first,second,volume,area=None):
        ask("reset")
        record = dict(test=name,operation=mode,expected_volume=volume,expected_area=area)
        result.append(record)
        try:
            a,b=first(),second()
            obj=ask(mode,a=a,b=b)
            record['issues']=ask('check',s=obj)
            record['volume']=ask('volume',s=obj)
            record['area']=ask('area',s=obj)
            record['pass']=not record['issues'] and abs(record['volume']-volume)<=1e-9*volume and (
                area is None or abs(record['area']-area)<=1e-9*area)
        except ValueError as e:
            record.update(error=str(e))
            record['pass']=False

    union,diff,common='union','difference','intersection'
    block=lambda:box([0]*3,[10]*3)
    for op,v,a in [(union,1875,1050),(common,125,150),(diff,875,600)]:
        check('overlapping_blocks_unite_intersect_and_subtract',op,block,lambda:box([5]*3,[15]*3),v,a)
    for op,v,a in [(diff,973,654),(union,1000,600),(common,27,54)]:
        check('a_tool_inside_leaves_a_void',op,block,lambda:box([3]*3,[6]*3),v,a)
    for op,v,a in [(union,2,12),(common,0,0),(diff,1,6)]:
        check('disjoint_solids_stay_apart',op,lambda:box([0]*3,[1]*3),lambda:box([3,0,0],[4,1,1]),v,a)
    for op,v,a in [(diff,2000-45*pi,1200+12*pi),(union,2000+135*pi,1200+90*pi)]:
        check('a_rod_through_a_block_is_a_hole',op,lambda:box([-10,-10,0],[10,10,5]),lambda:rod([2,1,-3],3,20),v,a)
    check('a_ball_cut_by_a_plane_face_leaves_a_cap',common,lambda:ball([0]*3,5),
          lambda:box([-10,-10,3],[10]*3),pi*4*13/3,36*pi)
    check('coplanar_faces_merge_and_carry_both_names',union,block,lambda:box([10,0,0],[20,10,10]),2000,1000)
    for x in (5.000001,4.999999,5+5e-8,5-5e-8,5-9e-8,5-1.5e-7,5-3e-7):
        big=abs(x-5)>5e-7
        cap=25*acos(x/5)-x*sqrt(25-x*x) if x<5-1e-7 else 0
        check('holes_a_hair_from_tangent_stay_valid' if big else 'holes_at_the_tolerance_from_tangent_touch_or_cut',
              diff,lambda:box([0]*3,[20,20,10]),lambda:rod([x,10,0],5,1000),4000-10*(25*pi-cap))
    check('coaxial_cut_with_coincident_caps_leaves_a_tube',diff,lambda:rod([0]*3,10,15),
          lambda:rod([0]*3,5,15),1125*pi,600*pi)
    check('coaxial_rods_unite_into_one_side_across_their_seams',union,lambda:rod([0]*3,5,10),
          lambda:rod([0,0,5],5,10,1),375*pi,200*pi)
    check('a_plane_through_a_balls_poles_halves_it',common,lambda:ball([0]*3,5),
          lambda:box([0,-10,-10],[10]*3),250*pi/3,75*pi)
    d=sqrt(14)
    lens=pi*(9-d)**2*(d*d+18*d-3)/(12*d)
    check('overlapping_balls_unite_and_mesh',union,lambda:ball([0]*3,5),lambda:ball([3,2,1],4),
          4*pi*189/3-lens,164*pi-pi*(9-d)*(5*(d-1)+4*(d+1))/d)
    check('a_solid_minus_itself_is_empty',diff,block,block,0,0)
    check('a_solid_minus_itself_is_empty',common,block,lambda:box([20,0,0],[30,10,10]),0,0)
    check('faces_just_past_the_tolerance_from_coplanar_unite',union,lambda:box([0]*3,[20,20,10]),
          lambda:box([20,0,1.5e-7],[40,20,10+1.5e-7]),8000)
    return dict(source=f"https://github.com/springcraft-ai/springrep/blob/{REV}/tests/booleans.rs",
                scope="Selected dimensions, volume, area where stated, and native validity queries. No mesh, face naming, edge or topology-count assertions.",
                tests=len(set(r['test'] for r in result)),operations=len(result),
                passed=sum(r['pass'] for r in result),results=result)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--exe',default='./bin/garnet-linux-x86_64')
    ap.add_argument('--out',type=Path,default=Path('spring-checks.json'))
    opt=ap.parse_args()
    args=(['wsl.exe','--exec'] if os.name=='nt' else [])+[opt.exe,'--conformance']
    with subprocess.Popen(args,cwd=ROOT,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        data=run(p)
    opt.out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
    print(data['passed'],'of',data['operations'],'operations from',data['tests'],'test functions')
    raise SystemExit(int(data['passed']!=data['operations']))

