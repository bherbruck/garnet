// Evaluate the active construction's distance and gradient at the raster
// sample. This keeps the edge detector independent of triangle diagonals.
uniform highp sampler2D tools;
uniform int toolCount;
uniform mat3 camera;
in vec3 world;
vec4 recordAt(int k){return texelFetch(tools,ivec2(k&255,k>>8),0);}
vec4 hardMax(vec4 a,vec4 b){return a.w>b.w?a:b;}
vec4 fillet(vec4 a,vec4 b,float r){
  vec2 v=vec2(a.w,b.w)+r;
  if(min(v.x,v.y)<=0.)return hardMax(a,b);
  float d=length(v);
  return vec4((v.x*a.xyz+v.y*b.xyz)/d,d-r);
}
vec4 combine(vec4 a,vec4 b,vec3 op){
  if(op.x==0.)return b;
  bool cut=op.x==2.;
  if(!cut)a=-a;
  b=-b;
  vec4 q=hardMax(a,b);
  if(op.z>0.)q=hardMax(q,(a+b+vec4(0.,0.,0.,op.z))*.70710678118);
  else if(op.y>0.)q=fillet(a,b,op.y);
  return cut?q:-q;
}
vec4 profile(vec3 p,vec4 info,vec4 lower,float h,bool loft){
  float span=max(1.e-6,2.*h-lower.w-info.x);
  float z=loft?clamp((p.z+h-lower.w)/span,0.,1.):0.;
  float u=z*z*z*(10.+z*(-15.+6.*z));
  float slope=30.*z*z*(1.-z)*(1.-z)/span;
  int first=toolCount*9+int(info.z),count=int(info.w);
  vec4 a=recordAt(first+count-1);
  float best=1.e20;
  vec3 gradient=vec3(0.);
  bool inside=false;
  for(int j=0;j<count;j++){
    vec4 b=recordAt(first+j);
    vec2 x=mix(a.xy,a.zw,u),v=mix(b.xy,b.zw,u)-x;
    vec2 t=p.xy-x;
    if((t.y<0.)!=(v.y>t.y)&&(t.x*v.y<t.y*v.x)==(v.y>0.))inside=!inside;
    float r=clamp(dot(t,v)/max(1.e-16,dot(v,v)),0.,1.);
    vec2 d=t-v*r;
    float f=dot(d,d);
    if(f<best){
      // On the chord, use its perpendicular. Normalizing a tiny
      // subtraction near the surface amplifies floating point noise.
      vec2 normal=vec2(v.y,-v.x)/max(length(v),1.e-12);
      if(r<=0.||r>=1.)normal=d/max(length(d),1.e-12);
      if(dot(normal,d)<0.)normal=-normal;
      gradient=vec3(normal,-slope*dot(normal,mix(a.zw-a.xy,b.zw-b.xy,r)));
      best=f;
    }
    a=b;
  }
  float dist=sqrt(best)*(inside?-1.:1.);
  return vec4(inside?-gradient:gradient,dist);
}
vec4 sampleTool(int i,vec3 point,float opened){
  int k=i*9;
  vec4 a=recordAt(k),b=recordAt(k+1),c=recordAt(k+2),size=recordAt(k+3),trim=recordAt(k+4);
  vec3 t=point-a.xyz;
  if(size.x==2.)return vec4(normalize(t),length(t)-size.y);
  mat3 axes=mat3(a.w,b.xy,b.zw,c.x,c.yzw);
  vec3 p=t*axes;
  vec4 wall;
  if(size.x==0.)wall=fillet(vec4(sign(p.x),0.,0.,abs(p.x)-size.y),vec4(0.,sign(p.y),0.,abs(p.y)-size.z),0.);
  else if(size.x==1.)wall=vec4(p.xy/max(length(p.xy),1.e-9),0.,length(p.xy)-size.y);
  else wall=profile(p,recordAt(k+5),trim,size.w,size.x==4.);
  float side=opened!=0.?opened:sign(p.z);
  vec4 q=fillet(wall,vec4(0.,0.,side,p.z*side-size.w),trim.y*p.z>=0.?trim.x:0.);
  if(trim.z>0.)q=hardMax(q,vec4(1.,0.,1.,p.x-size.y+p.z-size.w+trim.z)*.70710678118);
  return vec4(axes*q.xyz,q.w);
}
vec3 surfaceNormal(vec3 fallback){
  if(toolCount==0)return fallback;
  vec4 root=vec4(0.),parent=root,stock=root;
  vec3 body=vec3(0.);
  for(int i=0;i<toolCount;i++){
    vec4 op=recordAt(i*9+7),group=recordAt(i*9+8);
    if(group.w!=0.){
      stock=combine(stock,root,body);
      body=vec3(group.w,op.yz);
    }
    if(op.x==0.)parent=root;
    root=combine(root,sampleTool(i,world,0.),op.xyz);
    if(op.w!=0.){
      vec4 seam=hardMax(sampleTool(i-1,world,-1.),sampleTool(i,world,1.));
      root=-hardMax(-root,-seam);
    }
    if(group.x!=0.)root=combine(parent,root,group.xyz);
  }
  vec4 q=combine(stock,root,body);
  vec3 n=camera*q.xyz;
  if(dot(n,n)<1.e-8)return fallback;
  n=normalize(n);
  // A sample at a silhouette may select the back of the adjacent
  // fillet. Flipping it would invent a second, brightly lit edge.
  if(n.z<0.&&dot(n,fallback)<.5)return fallback;
  return n;
}
