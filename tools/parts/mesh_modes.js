// Immediate CAD-style edges from the same VAOs as the shaded view.
// Geometry is sampled at drawing-buffer resolution, with no triangle grid.
// A second depth target lets the wire view peel occluded surfaces.
function meshModes(list,rotation,center,depth,pixels,w,h,amount,mode,surface){
  const rot=basis(rotation);
  const state=meshModes.cache??=makeMeshInk();
  const {geometry,finish,frame,normal,lit,z,empty}=state;
  const bind=(unit,texture)=>{
    gl.activeTexture(gl.TEXTURE0+unit);
    gl.bindTexture(gl.TEXTURE_2D,texture);
  };
  gl.bindFramebuffer(gl.FRAMEBUFFER,frame);
  if(w!==state.width||h!==state.height){
    for(const t of [normal,lit,...z]){
      bind(0,t);
      const isDepth=z.includes(t);
      gl.texImage2D(gl.TEXTURE_2D,0,isDepth?gl.DEPTH_COMPONENT24:gl.RGBA8,
        w,h,0,isDepth?gl.DEPTH_COMPONENT:gl.RGBA,isDepth?gl.UNSIGNED_INT:gl.UNSIGNED_BYTE,null);
    }
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,normal,0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT1,gl.TEXTURE_2D,lit,0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,z[0],0);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0,gl.COLOR_ATTACHMENT1]);
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      throw Error('Edge rendering needs an RGBA8 and 24-bit depth framebuffer.');
    }
    state.width=w;state.height=h;
  }
  gl.viewport(0,0,w,h);
  const matrix=rot[0].flatMap((_,i)=>rot.map(row=>row[i]));
  const ratio=w/canvas.clientWidth;
  const layers=mode===3?4:1;
  gl.useProgram(geometry.id);
  gl.uniformMatrix3fv(geometry.camera,false,matrix);
  gl.uniform3f(geometry.scale,2*pixels/w,2*pixels/h,-.78/depth);
  gl.uniform2f(geometry.pan,2*dx/canvas.clientWidth,-2*dy/canvas.clientHeight);
  gl.uniform1i(geometry.previous,0);
  gl.uniform1i(geometry.shade,mode===1);
  gl.useProgram(finish.id);
  gl.uniform1i(finish.normals,0);
  gl.uniform1i(finish.depthMap,1);
  gl.uniform1i(finish.material,2);
  gl.uniform1f(finish.depthScale,depth*pixels/.39);
  // Screen space error of the live contour grows with magnification.
  // Only apply its tolerance to this body's mesh, never to a ray hit.
  const cellPixels=new Float32Array(32);
  if(!surface)list.slice(0,32).forEach((p,i)=>{
    cellPixels[i]=pixels*(liveView.get(p)?.cell||0);
  });
  gl.uniform1fv(finish['cellPixels[0]'],cellPixels);
  gl.uniform1f(finish.strength,Math.min(1.04,ratio*.54));
  gl.uniform2i(finish.last,w-1,h-1);
  gl.uniform1i(finish.mode,mode);
  gl.uniform1f(finish.radius,Math.min(28,Math.max(6,ratio*6)));
  gl.uniform1f(finish.focus,selected<0?-1:(selected%255+1)/255);
  for(let layer=0;layer<layers;layer++){
    // The last pass captures the far outline also on deep assemblies.
    const far=layer===3;
    const current=z[layer%2],other=z[1-layer%2];
    gl.bindFramebuffer(gl.FRAMEBUFFER,frame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,current,0);
    bind(0,other);bind(1,null);bind(2,null);
    gl.useProgram(geometry.id);
    gl.uniform1i(geometry.peel,layer>0);
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    gl.depthFunc(far?gl.GREATER:gl.LESS);
    gl.clearDepth(far?0:1);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    if(surface)surface.paint(false,true,layer);
    else list.forEach((p,i)=>{
      if(hidden.has(i))return;
      const m=meshes[p.mesh],d=mul(p.explode||[0,0,0],amount);
      const c=parseInt(p.color.slice(1),16);
      gl.uniform1f(geometry.sampled,m.sampled&&!liveView.get(p) ? .5 : 1);
      gl.uniform4f(geometry.base,(c>>16)/255,((c>>8)&255)/255,(c&255)/255,(i%255+1)/255);
      gl.uniform1f(geometry.selection,selected<0?0:i===selected?1:-1);
      liveView.normals(geometry,m,p);
      liveView.paint(m,p,geometry.span,geometry.offset,center,d);
    });
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    if(!layer)gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(finish.id);
    gl.uniform1i(finish.occluded,layer>0);
    bind(0,normal);bind(1,current);bind(2,lit);
    gl.bindVertexArray(empty);
    if(layer){
      // Premultiplied hidden ink under the front linework.
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE_MINUS_DST_ALPHA,gl.ONE);
    }
    gl.drawArrays(gl.TRIANGLES,0,3);
  }
  gl.disable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ZERO);
  gl.clearDepth(1);gl.depthFunc(gl.LESS);gl.enable(gl.DEPTH_TEST);
  bind(2,null);bind(1,null);bind(0,null);
  gl.bindVertexArray(null);
  gl.useProgram(program);
  return rot;
}

function makeMeshInk(){
  function link(vs,fs){
    const id=gl.createProgram();
    for(const [kind,code] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
      const s=gl.createShader(kind);
      gl.shaderSource(s,'#version 300 es\nprecision highp float;\nprecision highp int;\n'+code);
      gl.compileShader(s);
      if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
      gl.attachShader(id,s);
      gl.deleteShader(s);
    }
    gl.linkProgram(id);
    if(!gl.getProgramParameter(id,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(id));
    const out={id};
    for(let i=0;i<gl.getProgramParameter(id,gl.ACTIVE_UNIFORMS);i++){
      const name=gl.getActiveUniform(id,i).name;
      out[name]=gl.getUniformLocation(id,name);
    }
    return out;
  }
  const geometry=link(`
    layout(location=0) in vec3 pos;
    layout(location=1) in vec3 norm;
    uniform vec3 span,offset,scale;
    uniform vec4 base;
    uniform mat3 camera;
    uniform vec2 pan;
    out vec3 N,world;
    void main(){
      N=camera*norm;world=pos;
      vec3 p=camera*(pos*span+offset);
      // Stable ordering for mating faces shared by different parts.
      gl_Position=vec4(p*scale+vec3(pan,base.a*.00042),1.);
    }`,`
    in vec3 N;
    @@NORMALS@@
    uniform highp sampler2D previous;
    uniform bool peel,shade;
    uniform vec4 base;
    uniform float selection,sampled;
    layout(location=0) out vec4 surface;
    layout(location=1) out vec4 color;
    void main(){
      if(peel && gl_FragCoord.z<=texelFetch(previous,ivec2(gl_FragCoord.xy),0).r+2.e-5)discard;
      vec3 n=surfaceNormal(normalize(N)*(gl_FrontFacing?1.:-1.));
      surface=vec4(n*.5+.5,base.a);
      color=vec4(0.,0.,0.,sampled);
      if(!shade)return;
      float key=max(0.,dot(n,normalize(vec3(-.45,.74,.64))));
      float soft=.5+.5*n.y;
      float rim=pow(max(0.,1.-abs(n.z)),3.);
      float shine=pow(max(0.,dot(n,normalize(vec3(-.32,.49,.81)))),24.);
      float fill=pow(max(0.,dot(n,normalize(vec3(.83,.47,.39)))),14.);
      vec3 rgb=base.rgb*(.55+.30*soft+.42*key)+vec3(.02,.033,.058)*(1.-soft);
      rgb+=vec3(.22,.23,.26)*shine+vec3(.22,.21,.19)*fill+vec3(.10,.13,.16)*rim;
      rgb=mix(rgb,vec3(1.,.72,.24),max(selection,0.)*(.18+.50*rim));
      rgb=mix(rgb,vec3(dot(rgb,vec3(.3,.59,.11))*.65+.26),max(-selection,0.)*.52);
      color=vec4(rgb,sampled);
    }`);
  const finish=link(`
    void main(){
      vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
      gl_Position=vec4(p,0.,1.);
    }`,`
    uniform highp sampler2D normals,depthMap,material;
    uniform float depthScale,strength,focus,radius;
    uniform int mode;
    uniform float cellPixels[32];
    uniform ivec2 last;
    uniform bool occluded;
    out vec4 color;
    vec4 face;
    vec3 n;
    float z;
    ivec2 pt;
    float discontinuity(int i,int j){
      ivec2 q=clamp(pt+ivec2(i,j),ivec2(0),last);
      vec4 neighbor=texelFetch(normals,q,0);
      if(abs(neighbor.a-face.a)>.001)return 1.;
      if(face.a==0.)return 0.;
      vec3 m=neighbor.rgb*2.-1.;
      float crease=1.-dot(n,m);
      float dz=(z-texelFetch(depthMap,q,0).r)*depthScale;
      // Compare displacement against both tangent planes. A sloped face
      // can have a large raw depth derivative with zero discontinuity.
      vec3 v=vec3(vec2(q-pt),dz);
      float gap=min(abs(dot(v,n)),abs(dot(v,m)));
      // Project both one-sided depth slopes. A very narrow, steep
      // triangle can cross many depth units per pixel on a smooth fillet.
      // Require a discontinuity relative to both adjacent runs.
      float jump=0.;
      if(gap>1.45){
        ivec2 stepDir=q-pt;
        float before=texelFetch(depthMap,clamp(pt-stepDir,ivec2(0),last),0).r;
        float after=texelFetch(depthMap,clamp(q+stepDir,ivec2(0),last),0).r;
        float da=(before-z)*depthScale;
        float db=(z-after)*depthScale-dz;
        float residual=min(abs(dz-da),abs(dz-db));
        // Preserve small steps viewed square-on, even when both faces
        // are parallel. A sliver has a steep continuation on one side.
        float parallelFaces=1.-smoothstep(.35,1.5,max(abs(da),abs(db)));
        float grazing=1.-smoothstep(.08,.28,min(n.z,m.z));
        float support=max(max(parallelFaces,grazing),smoothstep(12.,20.,gap));
        int owner=clamp(int(face.a*255.+.5)-1,0,31);
        float tolerance=max(1.45,.12*cellPixels[owner]*(1.-parallelFaces));
        jump=smoothstep(tolerance,tolerance+1.3,gap)*smoothstep(1.45,2.75,residual)*support;
      }
      return max(smoothstep(.12,.27,crease),jump);
    }
    // A tessellated field rounds a nominal corner over several samples.
    // Look for its angular bisector, requiring a concentrated turn rather
    // than the uniform rotation of normals on a cylinder or sphere.
    vec4 patchAt(vec2 d){
      return textureLod(normals,(gl_FragCoord.xy+d)/(vec2(last)+1.),0.);
    }
    float bend(){
      vec4 a0=patchAt(vec2(-1.5,-1.5)),a1=patchAt(vec2(1.5,-1.5));
      vec4 b0=patchAt(vec2(-1.5,1.5)),b1=patchAt(vec2(1.5,1.5));
      if(any(greaterThan(abs(vec4(a0.a,a1.a,b0.a,b1.a)-face.a),vec4(.0007))))return 0.;
      vec3 smoothN=(a0.rgb+a1.rgb+b0.rgb+b1.rgb)*.5-1.;
      vec3 sx=((a1.rgb-a0.rgb)+(b1.rgb-b0.rgb))/3.;
      vec3 sy=((b0.rgb-a0.rgb)+(b1.rgb-a1.rgb))/3.;
      float xx=dot(sx,sx),yy=dot(sy,sy),xy=dot(sx,sy);
      if(max(xx,yy)<.00020)return 0.;
      vec2 dir=normalize(xx>yy?vec2(xx,xy):vec2(xy,yy));
      vec2 off=dir*radius;
      vec4 a=patchAt(-off);
      vec4 b=patchAt(off);
      float reach=radius;
      if(abs(a.a-face.a)+abs(b.a-face.a)>.0007){
        reach*=.52;off=dir*reach;
        a=patchAt(-off);
        b=patchAt(off);
        if(abs(a.a-face.a)+abs(b.a-face.a)>.0007)return 0.;
      }
      vec3 left=a.rgb*2.-1.,right=b.rgb*2.-1.;
      vec3 turn=right-left;
      float arc=length(turn);
      if(arc<.55||arc>1.85)return 0.;
      vec3 axis=turn/arc;
      vec2 g=vec2(dot(sx,axis),dot(sy,axis));
      float speed=length(g);
      float width=speed*reach/arc;
      float distance=abs(dot(mix(n,smoothN,.75),axis))/max(speed,.0001);
      float weight=mode==1?.38*smoothstep(1.15,1.8,width):1.;
      return weight*(1.-smoothstep(.52,1.86,distance))*smoothstep(.55,.89,arc)*smoothstep(.61,.85,width);
    }
    void main(){
      pt=ivec2(gl_FragCoord.xy);
      face=texelFetch(normals,pt,0);
      n=face.rgb*2.-1.;
      z=texelFetch(depthMap,pt,0).r;
      float l=discontinuity(-1,0),r=discontinuity(1,0);
      float b=discontinuity(0,-1),t=discontinuity(0,1);
      float bl=discontinuity(-1,-1),br=discontinuity(1,-1);
      float tl=discontinuity(-1,1),tr=discontinuity(1,1);
      // Isotropic line weights. A one-pixel web can have a zero gradient,
      // so retain center contrast as well.
      vec2 g=vec2(2.*(r-l)+tr+br-bl-tl,2.*(t-b)+tr+tl-bl-br);
      float edge=clamp(strength*max(length(g)*.25,.72*max(max(l,r),max(b,t))),0.,1.);
      vec4 base=texelFetch(material,pt,0);
      if(base.a>.25&&base.a<.75)edge=max(edge,strength*.94*bend());
      bool activePart=abs(face.a-focus)<.001;
      vec3 ink=activePart?vec3(.68,.075,.23):vec3(.087,.112,.17);
      if(occluded){
        float a=edge*.37;
        color=vec4(vec3(.22,.29,.404)*a,a);
      }else if(mode==1){
        base.a=face.a>0.?1.:0.;
        color=mix(base,vec4(ink,1.),edge*.87);
      }else{
        float tint=activePart?.13:0.;
        color=mix(vec4(vec3(.93,.46,.34)*tint,tint),vec4(ink,1.),edge);
      }
    }`);
  function texture(filter=gl.NEAREST){
    const t=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,filter);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,filter);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    return t;
  }
  return {geometry,finish,frame:gl.createFramebuffer(),normal:texture(gl.LINEAR),lit:texture(),
    z:[texture(),texture()],empty:gl.createVertexArray()};
}
