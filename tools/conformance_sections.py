"""Cross-check native Blood sections against an independent chord integral.

Run with Python 3 and scipy in the executable's environment.
    python3 tools/conformance_sections.py ./bin/garnet-linux-x86_64
The executable receives only native geometric requests over its JSON stream.
"""
import argparse
import json
import math
import random
import subprocess

from scipy.integrate import quad


def chord_area(kind, normal, distance):
    """Solve y on the section plane, integrate common z intervals over x."""
    a, b, c = normal
    sine, cosine = {"right": (1., 0.), "oblique": (math.sqrt(3.)/2., .5),
                    "parallel": (0., 1.)}[kind]

    def length(x):
        t = distance - a*x
        half = b*math.sqrt(max(0., 1.-x*x))
        lo = max(-2., (t-half)/c)
        hi = min(2., (t+half)/c)
        # The second radius satisfies y^2 + ((x-shift) cos - z sin)^2 <= 1.
        u = cosine*(x - (1. if kind == "parallel" else 0.))
        k = b*b*sine*sine+c*c
        v = sine*t-u*c
        if k <= v*v:
            return 0.
        delta = b*math.sqrt(k-v*v)
        mid = u*sine*b*b + c*t
        return max(0., min(hi, (mid+delta)/k)-max(lo, (mid-delta)/k))

    # Both crossing cylinders contain the entire untruncated intersection
    # within their cap span. Parallel cylinders have identical z intervals.
    # Locate changes of the active chord before adaptive integration.
    breaks = {0.}

    def roots(ax, rhs, shift):
        # Solve (rhs - ax*x)^2 + b^2*(x-shift)^2 = b^2.
        s = rhs - ax*shift
        k = ax*ax+b*b
        if k > s*s:
            t = b*math.sqrt(k-s*s)
            breaks.update([shift+(s*ax-t)/k, shift+(s*ax+t)/k])

    if sine == 0.:
        breaks.add(.5)
        for z in (-2., 2.):
            for shift in (0., 1.):
                roots(a, distance-c*z, shift)
    else:
        for sign in (-1., 1.):
            slope = (cosine+sign)/sine
            roots(a+c*slope, distance, 0.)
            boundary = sine*distance+sign*math.hypot(b*sine,c)
            breaks.add(boundary/(sine*a+cosine*c))
    points = sorted(x for x in breaks if -1. < x < 1.)
    area, err = quad(length, -1., 1., points=points,
                     epsabs=2e-12, epsrel=2e-12, limit=200)
    jacobian = math.hypot(a,b,c)/b
    return area*jacobian, err*jacobian


def exercise(path):
    rng = random.Random(301)
    results = []
    with subprocess.Popen([path, "--conformance"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as kernel:
        def call(cmd, **payload):
            print(json.dumps(dict(cmd=cmd, **payload)), file=kernel.stdin, flush=True)
            answer = json.loads(kernel.stdout.readline())
            if "ok" not in answer:
                raise RuntimeError((cmd, answer))
            return answer["ok"]

        try:
            base = dict(origin=[0,0,-2], x=[1,0,0], y=[0,1,0], z=[0,0,1])
            t = math.sqrt(3.)/2.
            other = dict(
                parallel=dict(base, origin=[1,0,-2]),
                right=dict(origin=[-2,0,0], x=[0,1,0], y=[0,0,1], z=[1,0,0]),
                oblique=dict(origin=[-2*t,0,-1], x=[0,1,0], y=[-.5,0,t], z=[t,0,.5]))
            for kind, frame in other.items():
                call("reset")
                first = call("cylinder", frame=base, radius=1, height=4)
                second = call("cylinder", frame=frame, radius=1, height=4)
                lens = call("intersection", a=first, b=second)
                for _ in range(12):
                    normal = [rng.uniform(.07,1.3) for _ in range(3)]
                    distance = rng.uniform(-.9,.9)
                    actual = call("section_area", s=lens, normal=normal,
                                  origin=[0,0,distance/normal[2]])
                    reference, err = chord_area(kind, normal, distance)
                    if not all(map(math.isfinite, (actual, reference, err))):
                        raise ValueError("Nonfinite section")
                    results.append((abs(actual-reference), err))
        finally:
            kernel.stdin.close()
    if kernel.returncode:
        raise RuntimeError(kernel.returncode)
    max_error = max(x for x,_ in results)
    print(json.dumps(dict(sections=len(results), worst_difference_mm2=max_error,
                          largest_quadrature_estimate_mm2=max(e for _,e in results))))
    if max_error > 1e-8 or max(e for _, e in results) > 1e-8:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable")
    exercise(parser.parse_args().executable)

