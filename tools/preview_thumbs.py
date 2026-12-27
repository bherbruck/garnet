"""Render transparent isometric STL previews. Requires numpy, Pillow and moderngl.
Run python tools/preview_thumbs.py PATH_TO_STLS [--watch 90] [--replace].
The renderer needs a desktop OpenGL 3.3 context or EGL.
"""
import argparse
import math
import os
from pathlib import Path
import re
import struct
import time

import moderngl as gl
import numpy as np
from PIL import Image

VERT = """#version 330
in vec3 p;
uniform mat3 view;
uniform vec3 center;
uniform vec3 scale;
out vec3 eye;
void main() {
    eye = view*p-center;
    gl_Position = vec4(eye*scale,1.);
}"""
FRAG = """#version 330
in vec3 eye;
out vec4 outColor;
void main(){
    vec3 n=normalize(cross(dFdx(eye),dFdy(eye)));
    if(n.z<0.) n=-n;
    outColor=vec4(n,eye.z);
}"""
QUAD = """#version 330
void main(){
    gl_Position=vec4(vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.-1.,0.,1.);
}"""
SHADE = """#version 330
uniform sampler2D surface;
uniform float px;
uniform int aa;
out vec4 image;
const int N=18;
vec3 light(ivec2 p,vec4 here){
    vec3 n=here.xyz;
    // Smooth shallow facet transitions while retaining sharp boundaries.
    vec3 mean=n;
    float occ=0., line=0.;
    vec2 u=vec2(1.,0.);
    for(int i=0;i<N;++i){
        float t=float(i)/float(N);
        float radius=(1.15+22.*t*t)*float(aa);
        ivec2 shift=ivec2(round(u*radius));
        u=mat2(-0.737369,0.675490,-0.675490,-0.737369)*u;
        vec4 other=texelFetch(surface,p+shift,0);
        vec3 delta=vec3(vec2(shift),(other.w-here.w)/px);
        float near=step(.1,dot(other.xyz,other.xyz));
        float diff=dot(n,other.xyz);
        float crease=1.-smoothstep(.72,.94,diff);
        if(i<5) {
            line=max(line,(1.-near)*.90);
            line=max(line, near*crease*(1.-smoothstep(2.,12.,abs(delta.z)/radius)));
        }
        float r=length(delta);
        float elevation=dot(delta,n)/max(r,1.);
        occ+=near*max(0.,elevation-.06)/(1.+r*r/(1600.*float(aa*aa)));
        mean+=near*smoothstep(.93,.99,diff)*(1.-t)*other.xyz;
    }
    n=normalize(mean);
    vec3 L=normalize(vec3(-.72,.86,.53));
    vec3 F=normalize(vec3(.74,.16,.3));
    float key=clamp(.08+.92*dot(n,L),0.,1.);
    float fill=max(dot(n,F),0.);
    float rim=pow(clamp(1.-n.z,0.,1.),3.);
    vec3 c=vec3(.16,.29,.40)+vec3(.42,.47,.49)*key+
         vec3(.08,.12,.16)*fill+vec3(.085,.095,.10)*(n.y*.5+.5);
    c+=vec3(.21,.22,.21)*pow(max(dot(n,normalize(L+vec3(0,0,1))),0.),20.);
    c+=vec3(.15,.21,.24)*rim;
    c*=max(.39,1.-occ*1.55/float(N));
    return mix(c,vec3(.07,.18,.25),.40*line);
}
void main(){
    ivec2 p=ivec2(gl_FragCoord.xy)*aa;
    vec3 color=vec3(0.);
    float coverage=0.;
    for(int y=0;y<aa;++y) for(int x=0;x<aa;++x){
        ivec2 q=p+ivec2(x,y);
        vec4 sample0=texelFetch(surface,q,0);
        if(dot(sample0.xyz,sample0.xyz)>.1){
            color+=light(q,sample0);
            coverage+=1.;
        }
    }
    image=vec4(color/max(1.,coverage),coverage/float(aa*aa));
}"""


def read_stl(path):
    raw = path.read_bytes()
    if len(raw) >= 84 and 84 + struct.unpack_from('<I',raw,80)[0]*50 == len(raw):
        p = np.ndarray(((len(raw)-84)//50,3,3),dtype='<f4',buffer=raw,offset=96,strides=(50,12,4))
    else:
        lines = re.findall(rb'(?i)\bvertex\s+(\S+\s+\S+\s+\S+)',raw)
        p = np.fromstring(b' '.join(lines),sep=' ',dtype=np.float64).reshape(-1,3,3)
        if raw.count(b'facet normal') and raw.count(b'facet normal')!=len(p):
            raise ValueError("incomplete ASCII STL")
    p=np.ascontiguousarray(p.reshape(-1,3))
    if len(p)==0 or not np.all(np.isfinite(p)):
        raise ValueError("empty or nonfinite STL")
    lo,hi=p.min(axis=0),p.max(axis=0)
    d=float(np.max(hi-lo))
    if d==0:
        raise ValueError("zero extent")
    return np.asarray((p-(lo+(hi-lo)*.5))/d,dtype='f4')


class Renderer:
    def __init__(self,width=440,height=348,aa=3):
        try:
            c=gl.create_standalone_context(require=330)
        except Exception:
            c=gl.create_standalone_context(backend='egl',require=330)
        self.ctx=c
        self.size=(width,height)
        wh=(width*aa,height*aa)
        self.aa=aa
        self.prog=c.program(vertex_shader=VERT,fragment_shader=FRAG)
        self.shader=c.program(vertex_shader=QUAD,fragment_shader=SHADE)
        self.quad=c.vertex_array(self.shader,[])
        self.map=c.texture(wh,4,dtype='f4')
        self.gbuffer=c.framebuffer([self.map], c.depth_renderbuffer(wh))
        self.final=c.framebuffer([c.texture(self.size,4,dtype='f1')])
        self.shader['aa']=aa
        self.shader['surface']=0

    def render(self,path):
        p=read_stl(path)
        w,h=self.size
        elev=math.radians(31)
        az=math.radians(35)
        x,y=math.sin(az),math.cos(az)
        z,c=math.sin(elev),math.cos(elev)
        view=np.array([[y,x,0],[-x*z,y*z,c],[x*c,-y*c,z]],dtype='f4')
        cloud=p @ view.T
        lo,hi=cloud.min(0),cloud.max(0)
        px=max((hi[0]-lo[0])/(w*.91),(hi[1]-lo[1])/(h*.89))
        if not px>0: raise ValueError("no projected area")
        self.prog['center']=tuple((hi+lo)*.5)
        self.prog['view'].write(view.T.tobytes())
        self.prog['scale']=(2/(px*w),2/(px*h),-.95)
        self.shader['px']=px/self.aa
        ctx=self.ctx
        vbo=ctx.buffer(p)
        vao=ctx.vertex_array(self.prog,[(vbo,'3f','p')])
        try:
            self.gbuffer.use()
            ctx.enable_only(gl.DEPTH_TEST)
            self.gbuffer.clear(0.,0.,0.,0.,depth=1.)
            vao.render(gl.TRIANGLES)
            self.final.use()
            ctx.enable_only(0)
            self.map.use(0)
            self.quad.render(gl.TRIANGLES,vertices=3)
            img=Image.frombytes('RGBA',self.size,self.final.read(components=4))
            if not img.getbbox(): raise ValueError("empty rendering")
            return img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        finally:
            vao.release()
            vbo.release()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--watch',type=float,default=0,help='poll for newly exported models for this many seconds')
    cli.add_argument('--aa',type=int,choices=range(1,6),default=3)
    cli.add_argument('--replace',action='store_true')
    args=cli.parse_args()
    renderer=Renderer(aa=args.aa)
    start=time.monotonic()
    completed={}
    failed={}
    while True:
        for path in sorted(args.root.glob('*/*.stl')):
            dst=path.with_suffix('.png')
            ts=path.stat().st_mtime_ns
            if completed.get(path)==ts or (not args.replace and dst.is_file() and dst.stat().st_mtime_ns>=ts):
                continue
            try:
                image=renderer.render(path)
                tmp=dst.with_suffix('.png.tmp')
                image.save(tmp,format='PNG',compress_level=3)
                os.replace(tmp,dst)
                completed[path]=ts
                failed.pop(path,None)
                if len(completed)%25==0:
                    print(f'{len(completed)} previews in {time.monotonic()-start:.1f}s',flush=True)
            except Exception as exc:
                if path not in failed: print(path,exc,flush=True)
                failed[path]=str(exc)
        if time.monotonic()-start>=args.watch: break
        time.sleep(1)
    print(f'{len(completed)} rendered, {len(failed)} failures')
    if failed: raise SystemExit(1)


if __name__=='__main__':
    main()
