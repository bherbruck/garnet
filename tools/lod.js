// Inlined into the standalone and localhost viewers. Only display buffers change.
function garnetDetailWorker(){
  'use strict';
  let base,offsets;
  const next=j=>j%3===2?j-2:j+1;
  const length=(x,y,z)=>Math.sqrt(x*x+y*y+z*z);

  // Each shared side has a single quadratic midpoint displacement, copied to
  // both oriented half-edges. Keep the two corner normal fans independent.
  function setup({data,tri,normal,first,link,cadMids,center,r}){
    base=data;
    offsets=new Float32Array(tri.length*3);
    function altitude(i,j,k){
      const x=data[j]-data[i],y=data[j+1]-data[i+1],z=data[j+2]-data[i+2];
      const X=data[k]-data[i],Y=data[k+1]-data[i+1],Z=data[k+2]-data[i+2];
      return length(y*Z-z*Y,z*X-x*Z,x*Y-y*X)/
        (Math.max(length(x,y,z),length(X,Y,Z),length(X-x,Y-y,Z-z))||1);
    }
    for(let i=0;i<tri.length;i++){
      const j=next(i);
      let t=first[tri[j]],tries=0;
      while(t>=0&&tri[next(t)]!==tri[i]&&tries++<128)t=link[t];
      if(t<0||t<=i||tries>=128)continue;
      const a=6*i,b=6*j,f=i-i%3,g=t-t%3;
      const dx=data[b]-data[a],dy=data[b+1]-data[a+1],dz=data[b+2]-data[a+2];
      let x,y,z;
      if(cadMids){
        // Samples lie on the original boundary or patch, in model units.
        x=(cadMids[3*i]-center[0])/r-(data[a]+data[b])*.5;
        y=(cadMids[3*i+1]-center[1])/r-(data[a+1]+data[b+1])*.5;
        z=(cadMids[3*i+2]-center[2])/r-(data[a+2]+data[b+2])*.5;
      }else{
        // Cubic Hermite midpoint from endpoint tangent planes. Keep sharp
        // edges straight and avoid coupling normals from opposite crease fans.
        if(normal[f]*normal[g]+normal[f+1]*normal[g+1]+normal[f+2]*normal[g+2]<.766)continue;
        const u=6*next(t),v=6*t;
        if(data[a+3]*data[u+3]+data[a+4]*data[u+4]+data[a+5]*data[u+5]<.97||
           data[b+3]*data[v+3]+data[b+4]*data[v+4]+data[b+5]*data[v+5]<.97)continue;
        const A=dx*data[a+3]+dy*data[a+4]+dz*data[a+5];
        const B=dx*data[b+3]+dy*data[b+4]+dz*data[b+5];
        x=(B*data[b+3]-A*data[a+3])*.125;
        y=(B*data[b+4]-A*data[a+4])*.125;
        z=(B*data[b+5]-A*data[a+5])*.125;
      }
      const d=length(x,y,z);
      if(!Number.isFinite(d)||d===0)continue;
      // Restrict the perturbation on both sides of a thin triangle.
      const limit=.11*Math.min(altitude(a,b,6*next(j)),altitude(a,b,6*next(next(t))));
      const w=Math.min(1,limit/d);
      offsets[3*i]=offsets[3*t]=x*w;
      offsets[3*i+1]=offsets[3*t+1]=y*w;
      offsets[3*i+2]=offsets[3*t+2]=z*w;
    }
  }

  // If a budget is hit, retry with a coarser pixel target for the *whole*
  // request. Never truncate midway through a shared edge.
  function refine({right,up,s,dx,dy,width,height},factor){
    const limit=base.length+18*260000;
    const edge2=(18*factor)**2,error2=(.18*factor)**2;
    const sx=width*.53+18,sy=height*.53+18;
    let result=null,used=0,unchanged=0,peak=0,patches=0;
    function reserve(n){
      if(used+n>limit)throw 'budget';
      if(!result)result=new Float32Array(Math.min(limit,base.length+18*24000));
      if(used+n>result.length){
        const bigger=new Float32Array(Math.min(limit,Math.max(used+n,result.length+18*72000)));
        bigger.set(result);result=bigger;
      }
    }
    function copy(end){
      const n=end-unchanged;
      if(n){reserve(n);result.set(base.subarray(unchanged,end),used);used+=n}
    }
    function vertex(i){
      const x=base[i],y=base[i+1],z=base[i+2];
      return [x,y,z,base[i+3],base[i+4],base[i+5],
        (x*right[0]+y*right[1]+z*right[2])*s+dx,
        (x*up[0]+y*up[1]+z*up[2])*s-dy];
    }
    function delta(i){return [offsets[i],offsets[i+1],offsets[i+2]]}
    function midpoint(a,b,o){
      const x=a[3]+b[3],y=a[4]+b[4],z=a[5]+b[5],m=length(x,y,z)||1;
      return [(a[0]+b[0])*.5+o[0],(a[1]+b[1])*.5+o[1],(a[2]+b[2])*.5+o[2],
        x/m,y/m,z/m,
        (a[6]+b[6])*.5+(o[0]*right[0]+o[1]*right[1]+o[2]*right[2])*s,
        (a[7]+b[7])*.5+(o[0]*up[0]+o[1]*up[1]+o[2]*up[2])*s];
    }
    // Decisions depend only on the projected edge, never on the third vertex.
    // Consequently the neighboring face produces the same split, recursively.
    function split(a,b,o){
      const x=a[6]-b[6],y=a[7]-b[7],len=x*x+y*y;
      const u=(o[0]*right[0]+o[1]*right[1]+o[2]*right[2])*s;
      const v=(o[0]*up[0]+o[1]*up[1]+o[2]*up[2])*s;
      if(len<=edge2&&u*u+v*v<=error2)return false;
      return Math.min(a[6],b[6])<=sx+Math.abs(u)&&Math.max(a[6],b[6])>=-sx-Math.abs(u)&&
             Math.min(a[7],b[7])<=sy+Math.abs(v)&&Math.max(a[7],b[7])>=-sy-Math.abs(v);
    }
    function put(p){for(let i=0;i<6;i++)result[used++]=p[i]}
    // Under restriction of a quadratic triangular patch, the displacement
    // scales by 1/4 on half-edges. A median has the corresponding polar form.
    const half=o=>[o[0]*.25,o[1]*.25,o[2]*.25];
    const median=(a,b,c)=>[(a[0]+b[0])*.5-c[0]*.25,(a[1]+b[1])*.5-c[1]*.25,(a[2]+b[2])*.5-c[2]*.25];
    const dist2=(a,b)=>(a[0]-b[0])**2+(a[1]-b[1])**2+(a[2]-b[2])**2;
    function visit(a,b,c,u,v,w,level,root){
      const mask=level>=9?0:(split(a,b,u)?1:0)|(split(b,c,v)?2:0)|(split(c,a,w)?4:0);
      if(!mask){
        if(!level)return;
        peak=Math.max(peak,level);
        reserve(18);put(a);put(b);put(c);
        return;
      }
      if(!level){copy(root);unchanged=root+18;patches++}
      // Rotate so the selected edge is AB, or AB and BC. Winding is unchanged.
      if(mask===2||mask===6){[a,b,c]=[b,c,a];[u,v,w]=[v,w,u]}
      if(mask===4||mask===5){[a,b,c]=[c,a,b];[u,v,w]=[w,u,v]}
      const l=level+1,p=midpoint(a,b,u),U=half(u);
      if(mask===1||mask===2||mask===4){
        const m=median(v,w,u);
        visit(a,p,c,U,m,w,l);visit(p,b,c,U,v,m,l);return;
      }
      const q=midpoint(b,c,v),V=half(v),W=half(w);
      visit(p,b,q,U,V,W,l);
      if(mask===7){
        const t=midpoint(c,a,w);
        visit(a,p,t,U,V,W,l);visit(t,q,c,U,V,W,l);visit(p,q,t,W,U,V,l);
      }else if(dist2(p,c)<dist2(a,q)){
        const m=median(v,w,u);
        visit(a,p,c,U,m,w,l);visit(p,q,c,W,V,m,l);
      }else{
        const m=median(w,u,v);
        visit(a,p,q,U,W,m,l);visit(a,q,c,m,V,w,l);
      }
    }
    for(let i=0;i<base.length;i+=18){
      const a=vertex(i),b=vertex(i+6),c=vertex(i+12);
      const j=i/2;
      visit(a,b,c,delta(j),delta(j+3),delta(j+6),0,i);
    }
    if(result)copy(base.length);
    return {data:result?result.subarray(0,used):null,level:peak,patches,factor};
  }
  self.onmessage=({data:msg})=>{
    if(msg.data){setup(msg);return}
    for(let factor=1;factor<=32;factor*=2){
      try{
        const answer=refine(msg,factor);
        self.postMessage({...answer,id:msg.id},answer.data?[answer.data.buffer]:[]);
        return;
      }catch(e){if(e!=='budget')throw e}
    }
    self.postMessage({id:msg.id,data:null,level:0,patches:0,factor:64});
  };
}

// A separate GPU buffer lets us toggle straight back to the source mesh.
// Obsolete results are discarded and at most one camera job can be in flight.
function garnetDetail(gl,source,hud,draw){
  const view=gl.createBuffer();
  let worker=null,busy=false,timer,pending=null,id=0,key='',enabled=true;
  let nt=0,count=0,level=0,cad=false,limited=false,zoom=1;
  function status(active){
    hud.dataset.state=active?'working':!worker?'unavailable':enabled?'ready':'source';
    hud.dataset.triangles=count;
    hud.dataset.level=level;
    hud.setAttribute('aria-pressed',String(enabled&&!!worker));
    hud.textContent=(enabled&&worker?(active?'Updating':limited?'Adaptive limit':'Adaptive'):'Source')+
      ' · '+count.toLocaleString('en-US')+' tri · '+Number(zoom.toPrecision(3))+'×';
    hud.title=(!worker?'Adaptive display unavailable. ':enabled?'Click for the source mesh. ':'Click for adaptive detail. ')+
      (cad?'CAD midpoints':'Estimated curvature')+'. View only. Exports and measurements use the source mesh.';
  }
  function send(){
    if(!pending||busy||!worker||timer)return;
    busy=true;worker.postMessage(pending);pending=null;
  }
  function reset(){
    clearTimeout(timer);timer=0;pending=null;
    id++;key='';count=nt;level=0;limited=false;hud.dataset.patches=0;
  }
  function stop(){
    reset();worker?.terminate();worker=null;busy=false;
    gl.bindBuffer(gl.ARRAY_BUFFER,view);gl.bufferData(gl.ARRAY_BUFFER,0,gl.DYNAMIC_DRAW);
  }
  hud.onclick=()=>{
    if(!worker)return;
    enabled=!enabled;reset();status(false);draw();
  };
  function install({data,tri,normal,first,link,cadMids,center,r}){
    nt=tri.length/3;cad=!!cadMids;
    stop();
    try{
      const url=URL.createObjectURL(new Blob(['('+garnetDetailWorker.toString()+')()'],{type:'text/javascript'}));
      try{worker=new Worker(url)}finally{URL.revokeObjectURL(url)}
      const target=worker;
      worker.onerror=()=>{if(worker===target){stop();status(false);draw()}};
      worker.onmessage=({data:msg})=>{
        if(worker!==target)return;
        busy=false;
        if(msg.id===id&&enabled){
          count=msg.data?msg.data.length/18:nt;
          level=msg.level;limited=msg.factor>1;
          if(msg.data){
            gl.bindBuffer(gl.ARRAY_BUFFER,view);
            gl.bufferData(gl.ARRAY_BUFFER,msg.data,gl.DYNAMIC_DRAW);
          }
          hud.dataset.patches=msg.patches;
          status(false);draw();
        }
        send();
      };
      // The original typed arrays may share one buffer with optional samples.
      // Transfer a private index copy, so export is independent of the worker.
      const indices=tri.slice(),mids=cadMids?.slice();
      worker.postMessage({data,tri:indices,normal,first,link,cadMids:mids,center,r},
        [data.buffer,indices.buffer,normal.buffer,first.buffer,link.buffer,...(mids?[mids.buffer]:[])]);
    }catch(e){stop()}
    status(enabled&&worker);
  }
  function bind(right,up,s,dx,dy,width,height,magnification){
    if(zoom!==magnification){
      zoom=magnification;
      if(!enabled||!worker)status(false);
    }
    if(worker&&enabled){
      const k=[...right,...up,s,dx,dy,width,height].join(',');
      if(k!==key){
        key=k;pending={id:++id,right,up,s,dx,dy,width,height};
        clearTimeout(timer);
        timer=setTimeout(()=>{timer=0;send()},72);
        status(true);
      }
    }
    gl.bindBuffer(gl.ARRAY_BUFFER,count>nt?view:source);
    return count;
  }
  return {install,bind};
}

