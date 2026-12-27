// Temporary view mesh during interaction. The stationary pass samples the STEP
// supports. Never change a download or replace a planar facet with a rounded one.
'use strict';
let base;
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const minus=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const mean=(a,b)=>[(a[0]+b[0])*.5,(a[1]+b[1])*.5,(a[2]+b[2])*.5];
const scale=(a,t)=>[a[0]*t,a[1]*t,a[2]*t];
const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]];
function unit(a){return scale(a,1/(Math.sqrt(dot(a,a))||1))}
function init({points,indices,normals}){
  // Coincident coordinates share a split decision. Shading normals remain
  // per-face. Keys are exact IEEE positions, without a model-space weld radius.
  const ids=new Uint32Array(points.length/3),groups=new Map(),bits=new Uint32Array(points.buffer,points.byteOffset,points.length);
  for(let i=0;i<ids.length;i++){
    const j=i*3;
    const key=(points[j]===0?0:bits[j])+','+(points[j+1]===0?0:bits[j+1])+','+(points[j+2]===0?0:bits[j+2]);
    if(!groups.has(key))groups.set(key,groups.size);
    ids[i]=groups.get(key);
  }
  base={points,indices,normals,ids,first:groups.size};
}
function refine({s,offset,right,up,w,h,key}){
  const {points,indices,normals,ids}=base;
  const ww=w*.68/s,hh=h*.68/s;
  let next=base.first;
  // Localize to a guarded viewport before allocating a refinement graph.
  const X=new Float64Array(ids.length),Y=new Float64Array(ids.length);
  for(let i=0;i<ids.length;i++){
    const x=points[i*3]-offset[0],y=points[i*3+1]-offset[1],z=points[i*3+2]-offset[2];
    X[i]=right[0]*x+right[1]*y+right[2]*z;
    Y[i]=up[0]*x+up[1]*y+up[2]*z;
  }
  const p=[],n=[],g=[],idx=new Int32Array(ids.length).fill(-1);
  function copy(i){
    if(idx[i]!==-1)return idx[i];
    idx[i]=p.length;
    const j=3*i;
    p.push([points[j]-offset[0],points[j+1]-offset[1],points[j+2]-offset[2]]);
    n.push([normals[j],normals[j+1],normals[j+2]]);g.push(ids[i]);return idx[i];
  }
  let t=[];
  const xlim=ww+.002,ylim=hh+.002;
  for(let i=0;i<indices.length;i+=3){
    const a=indices[i],b=indices[i+1],c=indices[i+2];
    if(Math.min(X[a],X[b],X[c])>xlim||Math.max(X[a],X[b],X[c])< -xlim||
       Math.min(Y[a],Y[b],Y[c])>ylim||Math.max(Y[a],Y[b],Y[c])< -ylim)continue;
    t.push(copy(a),copy(b),copy(c));
    if(t.length>270000)return null;
  }
  if(!t.length)return null;
  const edge=(a,b)=>Math.min(a,b)*16777216+Math.max(a,b);
  let changed=false;
  for(let level=0;level<10;level++){
    const edges=new Map(),out=[];
    function visit(a,b){
      const k=edge(g[a],g[b]),e=edges.get(k);
      if(e&&(e.a===a||e.a===b))return;
      const u=n[a],v=n[b],d=minus(p[b],p[a]),c=dot(u,v);
      const len2=dot(d,d);
      // Normal curvature from the change of the Gauss map along the chord.
      // The half-angle denominator reproduces a circular section exactly.
      const f=mean(u,v),l=Math.sqrt(dot(f,f));
      const normal=l>1e-6?scale(f,1/l):u;
      const sag=c>.7?dot(d,minus(v,u))/(4*l*(1+l)):0;
      if(!e){edges.set(k,{a,b,normal,sag,len2});return}
      const align=dot(normal,e.normal);
      if(Math.abs(align)<.9998){
        // Solve both normal constraints at the intersection of two faces.
        const inv=1/(1-align*align);
        e.delta=add(scale(e.normal,(e.sag-sag*align)*inv),scale(normal,(sag-e.sag*align)*inv));
      }
    }
    for(let i=0;i<t.length;i+=3){
      const a=t[i],b=t[i+1],c=t[i+2];visit(a,b);visit(b,c);visit(c,a);
    }
    let splits=0;
    for(const e of edges.values()){
      const d=e.delta||scale(e.normal,e.sag);
      if(dot(d,d)>e.len2*.0036||dot(d,d)*s*s<=.14*.14)continue;
      const point=add(mean(p[e.a],p[e.b]),d);
      e.split=next++;e.point=point;splits++;
    }
    if(!splits)break;
    if(splits>75000||p.length+2*splits>200000)break;
    changed=true;
    const local=new Map();
    function mid(a,b){
      const e=edges.get(edge(g[a],g[b]));
      if(e.split===undefined)return -1;
      const k=edge(a,b);
      if(local.has(k))return local.get(k);
      const i=p.length;local.set(k,i);
      p.push(e.point);n.push(unit(mean(n[a],n[b])));g.push(e.split);
      return i;
    }
    function emit(a,b,c){
      const x=dot(p[a],right),y=dot(p[b],right),z=dot(p[c],right);
      if(Math.min(x,y,z)>ww||Math.max(x,y,z)< -ww)return;
      const u=dot(p[a],up),v=dot(p[b],up),w=dot(p[c],up);
      if(Math.min(u,v,w)>hh||Math.max(u,v,w)< -hh)return;
      out.push(a,b,c);
    }
    function two(a,b,c,ab,bc){
      emit(ab,b,bc);
      const x=minus(p[a],p[bc]),y=minus(p[c],p[ab]);
      if(dot(x,x)<dot(y,y)){emit(a,ab,bc);emit(a,bc,c)}
      else{emit(a,ab,c);emit(ab,bc,c)}
    }
    for(let i=0;i<t.length;i+=3){
      const a=t[i],b=t[i+1],c=t[i+2],ab=mid(a,b),bc=mid(b,c),ca=mid(c,a);
      switch((ab>=0?1:0)|(bc>=0?2:0)|(ca>=0?4:0)){
        case 0:emit(a,b,c);break;
        case 1:emit(a,ab,c);emit(ab,b,c);break;
        case 2:emit(b,bc,a);emit(bc,c,a);break;
        case 4:emit(c,ca,b);emit(ca,a,b);break;
        case 3:two(a,b,c,ab,bc);break;
        case 6:two(b,c,a,bc,ca);break;
        case 5:two(c,a,b,ca,ab);break;
        case 7:emit(a,ab,ca);emit(ab,b,bc);emit(ca,bc,c);emit(ab,bc,ca);break;
      }
    }
    t=out;
    if(!t.length||t.length>300000)break;
  }
  if(!changed||!t.length)return null;
  const pos=new Float32Array(p.length*3),nor=new Float32Array(p.length*3);
  for(let i=0;i<p.length;i++){pos.set(p[i],3*i);nor.set(n[i],3*i)}
  return {points:pos,normals:nor,indices:new Uint32Array(t),nt:t.length/3};
}
onmessage=({data})=>{
  if(data.points){init(data);return}
  try{
    const m=refine(data);
    postMessage({key:data.key,m},m?[m.points.buffer,m.normals.buffer,m.indices.buffer]:[]);
  }catch(e){postMessage({key:data.key,m:null})}
};
