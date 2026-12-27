#ifndef GARNET_LIVE_H
#define GARNET_LIVE_H

// Interactive dual contouring on a uniform lattice, with octree rejection.
// Reuses the ray caster's scratch planes. Consume or copy the returned arrays
// before the next mesh, begin, peel or draw call. No persistent allocations.
#define LIVE_API(name) API __attribute__((export_name(#name)))
#define LIVE_CELLS 155000
#define LIVE_INDICES (LIVE_CELLS*9)
#define LIVE_MARK 0x80000000u

typedef struct {
    P sum, rhs;
    float xx, xy, xz, yy, yz, zz;
    int count, head, index;
} LiveCell;
static LiveCell lc[LIVE_CELLS];
static u32 li[LIVE_INDICES];
static int lnv, lnc, lni, lsy, lsz, lfail, lxmax, lymax, lzmax;
static P lbase;
static float ls;

LIVE_API(vertices) float *vertices(void){return previous;}
LIVE_API(indices) u32 *indices(void){return li;}
LIVE_API(vertexCount) int vertexCount(void){return lnv;}

static inline P liveUnit(P g) {
    return mul(g,1.f/max(1e-20f,len(g)));
}
static inline P livePoint(P q) {
    return add(lbase,mul(q,ls));
}

// Derivative of the rounded maximum used for both primitives and Booleans.
typedef struct { P n; float d; } LiveJet;
static inline LiveJet liveMax(LiveJet x,LiveJet y,float r,float c) {
    if(c>0){
        float d=(x.d+y.d+c)*.707106781186548f;
        if(d>max(x.d,y.d))return (LiveJet){mul(add(x.n,y.n),.707106781186548f),d};
    }else if(x.d+r>0 && y.d+r>0){
        float a=x.d+r,b=y.d+r,h=SQ(a*a+b*b);
        return (LiveJet){mul(add(mul(x.n,a),mul(y.n,b)),1.f/h),h-r};
    }
    return x.d>y.d?x:y;
}
static inline LiveJet liveTool(const Node *node,P p) {
    const Tool *t=tools+node->id;
    P d=sub(p,t->c);
    if(t->kind==2)return (LiveJet){liveUnit(d),len(d)-t->r};
    if(t->kind>=3){
        float h=max(.0001f,ls*.004f);
        float f=evalTool(node->id,p,node->open);
        P n={evalTool(node->id,add(p,(P){h,0,0}),node->open)-f,
             evalTool(node->id,add(p,(P){0,h,0}),node->open)-f,
             evalTool(node->id,add(p,(P){0,0,h}),node->open)-f};
        return (LiveJet){mul(n,1.f/h),f};
    }
    float x=dot(d,t->x),y=dot(d,t->y),z=dot(d,t->z);
    LiveJet wall;
    if(!t->kind){
        LiveJet a={x<0?mul(t->x,-1):t->x,absf(x)-t->r};
        LiveJet b={y<0?mul(t->y,-1):t->y,absf(y)-t->w};
        wall=liveMax(a,b,0,0);
    }else{
        float r=SQ(x*x+y*y);
        wall=(LiveJet){mul(add(mul(t->x,x),mul(t->y,y)),1.f/max(1e-20f,r)),r-t->r};
    }
    int lower=node->open?node->open==1:z<0;
    LiveJet cap={lower?mul(t->z,-1):t->z,(lower?-z:z)-t->h};
    LiveJet q=liveMax(wall,cap,t->edge*z>=0?t->rim:0,0);
    if(t->chamfer>0){
        float d=(x-t->r+z-t->h+t->chamfer)*.707106781186548f;
        if(d>q.d)return (LiveJet){mul(add(t->x,t->z),.707106781186548f),d};
    }
    return q;
}
static LiveJet liveJet(const Node *tree,int e,P p) {
    const Node *n=tree+pos(e);
    LiveJet q;
    if(n->a) {
        LiveJet a=liveJet(tree,n->a,p),b=liveJet(tree,n->b,p);
        if(!n->r&&!n->bevel)q=a.d>b.d?a:b;
        else q=liveMax(a,b,n->r,n->bevel);
    }else q=liveTool(n,p);
    return e<0?(LiveJet){mul(q.n,-1),-q.d}:q;
}

// A cell has a single geometric vertex. Keep separate shading vertices for
// incident sheets whose normals disagree by more than about 42 degrees.
static inline int liveAdd(int i,P p,P n,float b) {
    u32 k=pixels[i]&~LIVE_MARK;
    if(!k){
        if(lnc>=LIVE_CELLS){lfail=1;return 0;}
        pixels[i]|=++lnc;
        k=lnc;
        lc[k-1]=(LiveCell){.head=-1,.index=i};
    }
    LiveCell *a=lc+k-1;
    a->sum=add(a->sum,p);
    a->rhs=add(a->rhs,mul(n,b));
    a->xx+=n.x*n.x;a->xy+=n.x*n.y;a->xz+=n.x*n.z;
    a->yy+=n.y*n.y;a->yz+=n.y*n.z;a->zz+=n.z*n.z;
    ++a->count;
    for(int j=a->head;j>=0;){
        float *v=previous+6*j;
        P m={v[3],v[4],v[5]};
        float c=dot(m,n);
        if(c>0&&c*c>.555f*dot(m,m)){
            v[3]+=n.x;v[4]+=n.y;v[5]+=n.z;
            return j;
        }
        j=(int)v[0];
    }
    if(6*lnv+6>PIXELS){lfail=1;return 0;}
    float *v=previous+6*lnv;
    v[0]=(float)a->head;
    v[3]=n.x;v[4]=n.y;v[5]=n.z;
    return a->head=lnv++;
}

// Solve the Hermite plane fit around the edge-hit centroid. Regularization
// anchors the unconstrained directions of planar and crease cells.
static void liveSolve(LiveCell *q) {
    P m=mul(q->sum,1.f/q->count);
    float a=q->xx,b=q->xy,c=q->xz,d=q->yy,e=q->yz,f=q->zz;
    P rhs=sub(q->rhs,(P){a*m.x+b*m.y+c*m.z,b*m.x+d*m.y+e*m.z,c*m.x+e*m.y+f*m.z});
    float reg=.009f*q->count;
    a+=reg;d+=reg;f+=reg;
    P u={d*f-e*e,c*e-b*f,b*e-c*d};
    P v={u.y,a*f-c*c,b*c-a*e};
    P w={u.z,v.z,a*d-b*b};
    float det=a*u.x+b*u.y+c*u.z;
    P off=mul((P){dot(u,rhs),dot(v,rhs),dot(w,rhs)},1.f/det);
    P fit=add(m,off);
    // Bound the fit without snapping a nearly valid edge back to
    // the centroid. Keep the fitted crease even in a grazing cell.
    if(min(fit.x,min(fit.y,fit.z))<-.02f||max(fit.x,max(fit.y,fit.z))>1.02f){
        for(int j=0;j<5;j++){
            fit.x=max(0,min(1,m.x+(rhs.x-b*(fit.y-m.y)-c*(fit.z-m.z))/a));
            fit.y=max(0,min(1,m.y+(rhs.y-b*(fit.x-m.x)-e*(fit.z-m.z))/d));
            fit.z=max(0,min(1,m.z+(rhs.z-c*(fit.x-m.x)-e*(fit.y-m.y))/f));
        }
    }
    int k=q->index/lsz,j=(q->index-k*lsz)/lsy;
    P p=livePoint(add(fit,(P){q->index-k*lsz-j*lsy,j,k}));
    for(int j=q->head;j>=0;){
        float *out=previous+6*j;
        j=(int)out[0];
        P n=liveUnit((P){out[3],out[4],out[5]});
        out[0]=p.x;out[1]=p.y;out[2]=p.z;
        out[3]=n.x;out[4]=n.y;out[5]=n.z;
    }
}

// Workers traverse the same tree in the same order. A two-cell halo
// makes Hermite samples and crease groups identical at tile boundaries.
// Only the worker owning an edge emits its two triangles.
static int workerTile,workerCount=1,ax,ay,az,bx,by,bz;
LIVE_API(partition) void partition(int tile,int count){
    workerTile=tile;
    workerCount=count;
}

static void liveEdge(const Node *tree,int e,int i,int s,int u,int v,P start,P dir) {
    float a=depths[i],b=depths[i+s];
    float t=a/(a-b);
    P p=add(start,mul(dir,t));
    LiveJet q=liveJet(tree,e,livePoint(p));
    float slope=dot(q.n,dir);
    if((a<0?slope:-slope)<.09f){
        // A sharp crease can make the first estimate select a face parallel
        // to the edge. Retry from the outside of the bracket in that case.
        float u=a<0?1.f:0.f;
        LiveJet q2=liveJet(tree,e,livePoint(add(start,mul(dir,u))));
        float slope2=dot(q2.n,dir);
        if((a<0?slope2:-slope2)>.09f){
            q=q2;slope=slope2;
            float r=u-q.d/(slope*ls);
            if(r>=0&&r<=1)t=r;
        }
    }else{
        float r=t-q.d/(slope*ls);
        if(r>=0&&r<=1)t=r;
    }
    // At a trimmed edge the first derivative can belong to the other
    // side of the crease. A bracketed root keeps the hit on the sheet.
    if(absf(q.d)>ls*.012f||absf(slope)<.2f){
        float lo=0,hi=1;
        for(int step=0;step<6;step++){
            P hit=livePoint(add(start,mul(dir,t)));
            float d=field(tree,e,hit);
            if(absf(d)<ls*.0001f)break;
            if((d<0)==(a<0)){lo=t;a=d;}else{hi=t;b=d;}
            float u=a/(a-b);
            t=lo+(hi-lo)*(step%2==0?.5f:u);
        }
        q=liveJet(tree,e,livePoint(add(start,mul(dir,t))));
    }
    P n=dot(q.n,q.n)>1e-10f?liveUnit(q.n):mul(dir,a<0?1:-1);
    p=mul(dir,t);
    P du={dir.z,dir.x,dir.y},dv={dir.y,dir.z,dir.x};
    float h=dot(p,n),hu=dot(du,n),hv=dot(dv,n);
    if(i<u+v||lni+6>LIVE_INDICES){lfail=1;return;}
    int A=liveAdd(i,p,n,h),B=liveAdd(i-u,add(p,du),n,h+hu);
    int C=liveAdd(i-u-v,add(add(p,du),dv),n,h+hu+hv),D=liveAdd(i-v,add(p,dv),n,h+hv);
    if(a>=0){int tmp=B;B=D;D=tmp;}
    if(start.x<ax||start.x>=bx||start.y<ay||start.y>=by||start.z<az||start.z>=bz)return;
    u32 *o=li+lni;
    o[0]=A;o[1]=B;o[2]=C;o[3]=A;o[4]=C;o[5]=D;
    lni+=6;
}

static void liveBlock(const Node *tree,int e,int x,int y,int z,int X,int Y,int Z,int level) {
    if(X+1<ax||Y+1<ay||Z+1<az||x>bx+1||y>by+1||z>bz+1)return;
    if(lfail||x==X||y==Y||z==Z)return;
    P mid={.5f*(x+X),.5f*(y+Y),.5f*(z+Z)};
    float radius=.5f*ls*len((P){X-x,Y-y,Z-z});
    int used=0;
    Node *local=levels[level];
    Bound b=reduce(tree,e,livePoint(mid),radius,local,&used);
    if(b.lo>0||b.hi<0)return;
    if(X-x>2||Y-y>2||Z-z>2){
        int mx=(X+x)>>1,my=(Y+y)>>1,mz=(Z+z)>>1;
        for(int k=0;k<8;k++)
            liveBlock(local,b.e,k&1?mx:x,k&2?my:y,k&4?mz:z,
                      k&1?X:mx,k&2?Y:my,k&4?Z:mz,level+1);
        return;
    }
    for(int k=z;k<=Z;k++)for(int j=y;j<=Y;j++){
        int i=x+lsy*j+lsz*k;
        for(int a=x;a<=X;a++,i++)if(!(pixels[i]&LIVE_MARK)){
            pixels[i]|=LIVE_MARK;
            depths[i]=field(local,b.e,livePoint((P){a,j,k}));
            if(depths[i]<0 && (!a||!j||!k||a==lxmax||j==lymax||k==lzmax)){
                lfail=1;return;
            }
        }
    }
    for(int k=z;k<Z;k++)for(int j=y;j<Y;j++){
        int i=x+lsy*j+lsz*k;
        for(int a=x;a<X;a++,i++){
            int sign=depths[i]<0;
            P p={a,j,k};
            if((depths[i+1]<0)!=sign)liveEdge(local,b.e,i,1,lsy,lsz,p,(P){1,0,0});
            if((depths[i+lsy]<0)!=sign)liveEdge(local,b.e,i,lsy,lsz,1,p,(P){0,1,0});
            if((depths[i+lsz]<0)!=sign)liveEdge(local,b.e,i,lsz,1,lsy,p,(P){0,0,1});
        }
    }
}


// Bounded simplification of paired contour chords for the live mesh. A
// common parameter k/(e-a) bounds the residual for both endpoint curves.
// Every intermediate section is their convex combination, so every chord
// remains within the same spatial bound throughout a moving transition.
static float livePairs[4*32768];
static int liveCounts[MAXTOOLS];
static void liveSimplify(float h) {
    for(int i=0;i<MAXTOOLS;i++)liveCounts[i]=0;
    // Encoded contours normally occupy disjoint sequential spans. Leave
    // them alone if a caller reuses or aliases any source intervals.
    int limit=0;
    for(int i=1;i<=nn;i++){
        if(nodes[i].a||nodes[i].open)continue;
        Tool *t=tools+nodes[i].id;
        if(t->count<=0)continue;
        if(t->start<limit)return;
        limit=(int)(t->start+t->count);
    }
    for(int i=1;i<=nn;i++){
        if(nodes[i].a)continue;
        int id=nodes[i].id;
        Tool *t=tools+id;
        if((t->kind!=3 && t->kind!=4)||liveCounts[id]||t->count<32)continue;
        int n=(int)t->count,start=(int)t->start*4;
        float *dst=pairs+start,*src=livePairs+start;
        for(int j=0;j<n*4;j++)src[j]=dst[j];
        int total=0;
        for(int a=0;a<n;){
            float *p=src+4*a;
            for(int k=0;k<4;k++)dst[total*4+k]=p[k];
            ++total;
            int e=a+2;
            for(;e<=n && e<=a+24;e++){
                float *q=src+(e==n?0:4*e);
                int ok=1;
                for(int b=a+1;b<e && ok;b++){
                    float t=(float)(b-a)/(e-a);
                    float *r=src+4*b;
                    for(int k=0;k<4;k+=2){
                        float x=r[k]-(p[k]+(q[k]-p[k])*t);
                        float y=r[k+1]-(p[k+1]+(q[k+1]-p[k+1])*t);
                        if(x*x+y*y>h*h)ok=0;
                    }
                }
                if(!ok)break;
            }
            a=e-1;
        }
        if(total<3){
            for(int j=0;j<n*4;j++)dst[j]=src[j];
            continue;
        }
        liveCounts[id]=n;
        t->count=total;
        prepareContour(id,dst,total);
    }
}
static void liveRestore(void) {
    for(int id=0;id<MAXTOOLS;id++){
        if(!liveCounts[id])continue;
        Tool *t=tools+id;
        int n=liveCounts[id],start=(int)t->start*4;
        for(int j=0;j<n*4;j++)pairs[start+j]=livePairs[start+j];
        t->count=n;
        prepareContour(id,pairs+start,n);
    }
}

static inline float liveFacing(int a,int b,int c) {
    const float *p=previous+6*a,*q=previous+6*b,*r=previous+6*c;
    P u={q[0]-p[0],q[1]-p[1],q[2]-p[2]};
    P v={r[0]-p[0],r[1]-p[1],r[2]-p[2]};
    P g={u.y*v.z-u.z*v.y,u.z*v.x-u.x*v.z,u.x*v.y-u.y*v.x};
    P n={p[3]+q[3]+r[3],p[4]+q[4]+r[4],p[5]+q[5]+r[5]};
    return dot(g,n);
}

// A nonplanar quadrilateral near a thin wall may fold across one diagonal.
// Prefer a split with both faces pointing out along the Hermite normals.
static void liveDiagonals(void) {
    for(int i=0;i<lni;i+=6){
        u32 *q=li+i;
        int a=q[0],b=q[1],c=q[2],d=q[5];
        float f=min(liveFacing(a,b,c),liveFacing(a,c,d));
        if(f<=0 && min(liveFacing(b,c,d),liveFacing(b,d,a))>f){
            q[0]=b;q[1]=c;q[2]=d;
            q[3]=b;q[4]=d;q[5]=a;
        }
    }
}

LIVE_API(mesh) int mesh(float x0,float y0,float z0,float x1,float y1,float z1,int divisions) {
    lnc=lnv=lni=lfail=0;
    if(!root||divisions<4||divisions>128||x1<=x0||y1<=y0||z1<=z0)return 0;
    P size={x1-x0,y1-y0,z1-z0};
    ls=max(size.x,max(size.y,size.z))/divisions;
    if(!(ls>0&&ls<1.e15f))return 0;
    int x=(int)(size.x/ls)+5,y=(int)(size.y/ls)+5,z=(int)(size.z/ls)+5;
    lxmax=x;lymax=y;lzmax=z;
    lsy=x+1;lsz=lsy*(y+1);
    int count=lsz*(z+1);
    if(count>PIXELS)return 0;
    lbase=sub((P){x0,y0,z0},mul((P){2.13f,2.23f,2.31f},ls));
    for(int i=0;i<count;i++)pixels[i]=0;
    liveSimplify(.02f*ls);
    ax=ay=az=0;bx=x;by=y;bz=z;
    if(workerCount>=2){if(workerTile&1)ax=x/2;else bx=x/2;}
    if(workerCount>=4){if(workerTile&2)ay=y/2;else by=y/2;}
    if(workerCount>=8){if(workerTile&4)az=z/2;else bz=z/2;}
    liveBlock(nodes,root,0,0,0,x,y,z,0);
    liveRestore();
    if(lfail){lnv=0;return -1;}
    for(int i=0;i<lnc;i++)liveSolve(lc+i);
    liveDiagonals();
    return lni;
}

#endif
