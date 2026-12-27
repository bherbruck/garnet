"""Check the native S rim against parallel-curve integrals, in mm."""
from pathlib import Path
import math,json,hashlib
from feature_tree import Kernel,execute,DEFAULT

def verify(k,doc,h,r):
    timeline=execute(k,doc,parameters=dict(height=h,radius=r))
    raw,rounded=(row['solids'][0] for row in timeline[1:])
    perimeter=(raw['area']-2*raw['volume']/h)/h
    # For inward offset u the area is A-Pu+pi*u*u and the
    # perimeter is P-2pi*u. Integrate from the wall to the cap.
    pi=math.pi
    expected_volume=raw['volume']-perimeter*r*r*(1-pi/4)+pi*r**3*(5/3-pi/2)
    expected_area=raw['area']-perimeter*r*(2-pi/2)+pi*r*r*(3-pi)
    dv=rounded['volume']-expected_volume
    da=rounded['area']-expected_area
    assert abs(dv)<1e-5 and abs(da)<1e-5,(dv,da)
    return dict(height=h,radius=r,volume=rounded['volume'],area=rounded['area'],
                volume_delta_mm3=dv,area_delta_mm2=da)

if __name__=='__main__':
    doc=json.loads((Path(__file__).resolve().parents[1]/'examples/rounded-s-history.json').read_text())
    with Kernel(DEFAULT) as kernel:
        checks=[verify(kernel,doc,h,r) for h,r in [(14,2),(18,1),(12,1.5)]]
    print(json.dumps(dict(sha256=hashlib.sha256(DEFAULT.read_bytes()).hexdigest(),checks=checks),indent=2))

