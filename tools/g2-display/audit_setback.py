"""Compare a preview with an independent G2 solution for a rectangular stock.
Usage: python3 audit_setback.py history.jsonl.gz cache_root case_id
"""
from pathlib import Path
import gzip, json, math, sys

history, root, case = sys.argv[1:]
with gzip.open(history, 'rt') as stream:
    row = next(record for record in map(json.loads, stream) if record['case'] == case)
op = next(node for node in row['nodes'] if node['cmd'] == 'fillet_setback_g2')
stock = next(node for node in row['nodes'] if node['id'] == op['s'])
if stock['cmd'] != 'box':
    raise ValueError('Requires a setback operation on a box')
with gzip.open(Path(root) / case / (op['id'] + '.json.gz'), 'rt') as stream:
    vertices, triangles = json.load(stream)
frame = stock['frame']
size = stock['size']
def local(point):
    return [sum((x-y)*a for x,y,a in zip(point, frame['origin'], frame[k])) for k in 'xyz']
# The two edge marks lying on a given face agree on its coordinate.
corner = [sorted(xs)[1] for xs in zip(*map(local, op['edges']))]
points = [tuple(x if abs(c)<1e-8 else h-x for x,c,h in zip(local(p), corner, size)) for p in vertices]
radius, extent = op['radius'], op['setback']
core = radius + 0.3 * (extent - radius)

# Composite Simpson integration provides an independent check of the
# order-two section weight chosen by Gaussian quadrature in the kernel.
def area(weight):
    def integrand(t):
        u = 1-t
        leg = t+u*weight
        cub = u**3+t**3
        denom = cub*leg
        num = weight*u**4
        derivative = (6*t-3)*leg+cub*(1-weight)
        da = (-4*weight*u**3 - derivative*num/denom)/denom
        return -da*weight*t**4/(cub*(u+t*weight))
    n = 4096
    return sum((4 if i%2 else 2)*integrand(i/n) for i in range(1,n))/(3*n)

low, high = 0.25, 4.
for _ in range(50):
    w = (high + low)/2
    if area(w)>1-math.pi/4:
        high = w
    else:
        low = w

def alpha(t):
    return w*(1-t)**4/(((1-t)**3+t**3)*(t+(1-t)*w))

def field(x):
    if x>=1:
        return 0
    if x<=0:
        return 1-x/w
    lo, hi = 0., 1.
    for _ in range(60):
        t = (lo+hi)/2
        if alpha(t)>x:
            lo = t
        else:
            hi = t
    return t**4/(t**4+(1-t)**4)

def inverse(y):
    return alpha(y**.25/(y**.25+(1-y)**.25))

def residual(point):
    u = max(0,min(1,(max(point)-core)/(extent-core)))
    r = core+(radius-core)*u**3*(10+u*(6*u-15))
    return sum(field(x/r) for x in point)-1

def on_corner(p):
    return max(p)<=core+1e-9

face_errors = []
for tri in triangles:
    patch = [points[i] for i in tri]
    if all(map(on_corner, patch)):
        x,y,z = sorted(sum(values)/3 for values in zip(*patch))
        expected = inverse(max(0,min(1,1-field(y/core)-field(z/core))))*core
        face_errors.append(abs(x-expected))

curved = [p for p in points if all(x<h-1e-8 for x,h in zip(p,size))]
peak = max(abs(residual(p)) for p in curved)
exact = inverse(1/3)*core*math.sqrt(3)
sampled = min(sum(p) for p in curved if on_corner(p))/math.sqrt(3)
print('Mesh vertices and triangles', len(vertices), len(triangles))
print('Dimensionless surface residual', peak)
print('Diagonal depth, exact and sampled', exact, sampled)
print('Maximum central face centroid coordinate error', max(face_errors))
print('Edge bisector inset at stock and at core', alpha(.5)*radius, alpha(.5)*core)
if peak>1e-8 or abs(sampled-exact)>1e-8:
    raise SystemExit('Surface or central extremum mismatch')
