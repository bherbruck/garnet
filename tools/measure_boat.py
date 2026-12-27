"""Survey analytic curves and untrimmed support sections in a FreeCAD Part 21 file.

This standalone, offline measuring tool never reads an answer or a mesh.
It accepts the CC0 2025 FreeCAD STEP release. No loop, surface identifier,
face, endpoint index, trim parameter or STEP record is present in the result.
Run with Python, NumPy and SciPy. See docs/boat-survey.md for the format.
"""
import argparse
import ast
from collections import Counter, defaultdict
import gzip
import hashlib
from pathlib import Path
import re
import numpy as np
from scipy.interpolate import BSpline

def signal(x):
    if abs(x)<1e-14:
        return "0"
    return f"{x:.16g}"

def fmt(*parts):
    return " ".join(signal(x) for part in parts for x in np.asarray(part).ravel())

def unit(x):
    return x/np.linalg.norm(x)

def knots(d,multiplicity,t):
    v=np.repeat(t,multiplicity)
    # Survey only the active range. Periodic sheets may extend the
    # knot vector by an extra interval on both ends.
    v=(v-v[d])/(v[-d-1]-v[d])
    assert np.allclose(v[1:d+1],0) and np.allclose(v[-d-1:-1],1)
    v[:d+1]=0
    v[-d-1:]=1
    assert min(v)>=0 and max(v)<=1
    assert np.all(v[d+1:-d-1]>0) and np.all(v[d+1:-d-1]<1)
    return v

def basis(d,t):
    return BSpline(t,np.eye(len(t)-d-1),d)

def stations(d,t):
    return np.array([np.mean(t[j+1:j+d+1]) for j in range(len(t)-d-1)])

def as_spline(d,points,t):
    a=basis(d,t)
    pts=a(stations(d,t)) @ points
    return fmt(d,len(pts),t[d+1:-d-1],pts),a

class Survey:
    def __init__(self,path):
        data=path.read_bytes()
        if data[:2]==b'\x1f\x8b':
            data=gzip.decompress(data)
        print("Survey source SHA-256", hashlib.sha256(data).hexdigest())
        text=data.decode("latin-1")
        self.raw={int(i):re.sub(r"\s+","",s) for i,s in re.findall(r"#(\d+)\s*=\s*([^;]+);",text)}
        self.refs={k:list(map(int,re.findall(r"#(\d+)",s))) for k,s in self.raw.items()}
        self.xyz={k:np.asarray(self.data(k)[1]) for k,s in self.raw.items()
                  if s.startswith(("CARTESIAN_POINT(","DIRECTION("))}

    def data(self,i,subtype=""):
        s=self.raw[i]
        if subtype:
            s=s[s.index(subtype)+len(subtype)-1:]
        i=s.index('(')
        level=0
        for j in range(i,len(s)):
            level+=(s[j]=="(")-(s[j]==")")
            if level==0:
                break
        s=s[i:j+1].replace("#","").replace(".F.","False").replace(".T.","True")
        return ast.literal_eval(re.sub(r"\.[A-Z_]+\.","0",s))

    def ids(self,name):
        return [i for i,s in self.raw.items() if s.startswith(name+'(')]

    def axis(self,i):
        o,z,x=[self.xyz[j] for j in self.refs[i]]
        z=unit(z)
        return o,z,unit(x-z*(x@z))

    def spline(self,i):
        _,d,c,_,_,_,m,t,_=self.data(i)
        xyz=np.stack([self.xyz[j] for j in c])
        v=knots(d,m,t)
        text,_=as_spline(d,xyz,v)
        return text,BSpline(v,xyz,d)

    def rail(self,i):
        e,f,curve=self.refs[i]
        a,b=[self.xyz[self.refs[j][0]] for j in [e,f]]
        text=self.raw[curve]
        assert self.raw[i].endswith(".T.)")
        if text.startswith("LINE("):
            tangent=unit(self.xyz[self.refs[self.refs[curve][1]][0]])
            center=self.xyz[self.refs[curve][0]]
            mid=center+tangent*(((a+b)*.5-center)@tangent)
            code=fmt(0,a,b,mid,tangent)
        elif text.startswith(("CIRCLE(","ELLIPSE(")):
            origin,z,x=self.axis(self.refs[curve][0])
            y=np.cross(z,x)
            radius=self.data(curve)[2:]
            r,s=radius[0],radius[-1]
            alpha,beta=[np.arctan2((p-origin)@y/s,(p-origin)@x/r) for p in [a,b]]
            t=(alpha+beta)*.5+(np.pi if beta<=alpha else 0)
            mid=origin+r*np.cos(t)*x+s*np.sin(t)*y
            code=fmt(len(radius),a,b,origin,z,x,r,s)
        elif text.startswith("B_SPLINE_CURVE_WITH_KNOTS("):
            survey,curve=self.spline(curve)
            mid=curve(.5)
            code=fmt(3,a,b)+" "+survey
        else:
            raise ValueError(text[:60])
        return code,mid

    def net(self,i):
        if not self.raw[i].startswith("("):
            _,p,q,ids,_,_,_,_,a,b,u,v,_=self.data(i)
            w=np.ones((len(ids),len(ids[0])))
        else:
            p,q,ids,*_=self.data(i,"B_SPLINE_SURFACE(")
            a,b,u,v,_=self.data(i,"B_SPLINE_SURFACE_WITH_KNOTS(")
            w=np.asarray(self.data(i,"RATIONAL_B_SPLINE_SURFACE("))
        pts=np.stack([[self.xyz[j] for j in row]for row in ids])
        H=np.concatenate((pts*w[:,:,None],w[:,:,None]),axis=2)
        u=knots(p,a,u)
        v=knots(q,b,v)
        bu,bv=basis(p,u),basis(q,v)
        m=stations(p,u)
        n=stations(q,v)
        samples=np.einsum("ij,kl,jlr->ikr",bu(m),bv(n),H,optimize=True)
        assert samples.shape==H.shape
        rational=not np.all(w==1)
        if not rational:
            samples=samples[:,:,:3]
        text=fmt(6,p,len(m),u[p+1:-p-1],q,len(n),v[q+1:-q-1],int(rational),samples)
        U=np.unique(np.r_[m,np.linspace(0,1,7)])
        V=np.unique(np.r_[n,np.linspace(0,1,7)])
        positions=np.einsum("ij,kl,jlr->ikr",bu(U),bv(V),H,optimize=True)
        positions=positions[:,:,:3]/positions[:,:,3:]
        def probe(p):
            # Start near a measured edge, move slightly into the supporting
            # sheet, and measure a point and its local normal there. No u/v
            # coordinates or surface identifiers are recorded in the rail.
            j,k=np.unravel_index(np.argmin(((positions-p)**2).sum(axis=2)),positions.shape[:2])
            x,y=.92*U[j]+.04,.92*V[k]+.04
            A,B=bu(x),bv(y)
            point=lambda a,b:np.einsum("i,j,ijr->r",a,b,H)
            g=point(A,B)
            def tangent(d):
                return d[:3]-g[:3]*d[3]/g[3]
            normal=unit(np.cross(tangent(point(bu(x,1),B)),tangent(point(A,bv(y,1)))))
            return g[:3]/g[3],normal
        return text,6,probe

    def profile(self,i):
        curve,vector=self.refs[i]
        z=unit(self.xyz[self.refs[vector][0]])
        values,spline=self.spline(curve)
        def probe(p):
            u=np.linspace(.05,.95,9)
            dif=p-spline(u)
            axial=dif@z
            k=np.argmin((dif*dif).sum(axis=1)-axial*axial)
            return spline(u[k])+z*axial[k],unit(np.cross(spline(u[k],1),z))
        return fmt(5,z)+" "+values,5,probe

    def support(self,i):
        s=self.raw[i]
        if s.startswith("SURFACE_OF_LINEAR_EXTRUSION("):
            return self.profile(i)
        if s.startswith(("B_SPLINE_SURFACE_WITH_KNOTS(","(BOUNDED_SURFACE(")):
            return self.net(i)
        names=["PLANE","CYLINDRICAL_SURFACE","SPHERICAL_SURFACE","TOROIDAL_SURFACE","CONICAL_SURFACE"]
        tag=names.index(s.split("(")[0])
        o,z,x=self.axis(self.refs[i][0])
        parameters=self.data(i)[2:]
        if tag in (0,1):
            if z[np.argmax(np.abs(z))]<0:
                z=-z
        def probe(p):
            v=p-o
            if tag==0:
                return p-z*(v@z),unit(self.xyz[self.refs[self.refs[i][0]][1]])
            middle=o+z*(v@z)
            u=unit(p-middle)
            # Offset the angular station so that two tangent cylinders,
            # with coincident normals *on* a rail, are distinguishable.
            if tag==1:
                u=np.cos(.04)*u+np.sin(.04)*np.cross(z,u)
            radius=parameters[0]
            if tag==1:
                return middle+u*radius,u
            if tag==2:
                normal=unit(v)
                return o+normal*radius,normal
            if tag==3:
                center=o+u*radius
                normal=unit(p-center)
                return center+parameters[1]*normal,normal
            angle=parameters[1]
            return middle+u*(radius+(v@z)*np.tan(angle)),u*np.cos(angle)-z*np.sin(angle)
        if tag==0:
            # Planes need no catalogue. Solve them directly from the gauge.
            return None,tag,probe
        if tag==1:
            o=o-z*(o@z)
            axis=np.eye(3)[np.argmin(np.abs(z))]
            x=unit(np.cross(z,axis))
        return fmt(tag,o,z,x,*parameters),tag,probe

    def run(self):
        measurements={k:self.rail(k) for k in self.ids("EDGE_CURVE")}
        gauges=defaultdict(dict)
        supports=set()
        # Walk the original entities only to identify which two *sides*
        # of each physical curve to measure. Discard order and grouping.
        for f in self.ids("ADVANCED_FACE"):
            sheet=self.refs[f][-1]
            outward=1 if self.raw[f].endswith(".T.)") else -1
            text,tag,probe=self.support(sheet)
            if text:
                supports.add(text)
            for bound in self.refs[f][:-1]:
                direct=self.raw[bound].endswith(".T.)")
                for oriented in self.refs[self.refs[bound][0]]:
                    forward=direct==self.raw[oriented].endswith(".T.)")
                    key=self.refs[oriented][0]
                    point,normal=probe(measurements[key][1])
                    if forward in gauges[key] or not np.isfinite([point,normal]).all():
                        raise ValueError("Nonmanifold or singular rail survey")
                    gauges[key][forward]=fmt(tag,point,outward*normal)
        rails=sorted(value+" "+gauges[i][True]+" "+gauges[i][False]
                     for i,(value,_) in measurements.items())
        print("Independent supports",Counter(row.split()[0] for row in supports))
        print("Rail surveys",Counter(row.split()[0] for row in rails))
        return sorted(supports),rails

def generate(path,surfaces,rails):
    chunks=[]
    for category,lines in [('supports',surfaces),('profiles',rails)]:
        fn=f'priv fn hull_{category}() -> str '+'{\n    let text=""\n'
        buf=""
        for line in lines:
            if len(buf)+len(line)>12000:
                fn+='    text.push("'+buf+'")\n'
                buf=""
            buf+=line+'\\n'
        fn+='    text.push("'+buf+'")\n    text\n}\n'
        chunks.append(fn)
    path.write_text("namespace garnet.vessel\n\n"
        "// Numeric measurements from the CC0 #3DBenchy CAD release by Daniel Noree.\n"
        "// Regenerate with tools/measure_boat.py. Format in docs/boat-survey.md.\n"
        "// Survey rows are sorted independently. All dimensions are in mm.\n\n"
        +"\n".join(chunks),encoding="ascii")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    generate(args.output,*Survey(args.source).run())

