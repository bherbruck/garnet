// View-only interpreter for the primitive stream resolved by the Blood kernel.
// Orthographic ray casting. Each screen tile is split in depth. Interval
// evaluation removes inactive branches before we evaluate individual rays.
// No heap, libc, DOM or file access. All lengths in millimetres.
#define API __attribute__((visibility("default")))
#define SQ __builtin_sqrtf
#define absf __builtin_fabsf
#define max __builtin_fmaxf
#define min __builtin_fminf
#define MAXTOOLS 256
#define MAXN 1050
#define PI2 6.283185307179586f
#define TILE 16
#define PIXELS 3100000
typedef unsigned u32;
typedef struct {float x,y,z;} P;
static inline P add(P a,P b){return (P){a.x+b.x,a.y+b.y,a.z+b.z};}
static inline P sub(P a,P b){return (P){a.x-b.x,a.y-b.y,a.z-b.z};}
static inline P mul(P a,float k){return (P){a.x*k,a.y*k,a.z*k};}
static inline float dot(P a,P b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static inline float len(P a){return SQ(dot(a,a));}
#include "contour.h"

typedef struct {
    P c,x,y,z;
    float kind,r,w,h,rim,edge,chamfer,neck,collar,speed;
    float start,count,rise,angle,lo,hi;
} Tool;
typedef struct {int a,b,id,open;float r,bevel;} Node;
static Tool tools[MAXTOOLS];
static float pairs[4*32768];
static Node nodes[MAXN];
static int nn,root;
static u32 pixels[PIXELS];
static float depths[PIXELS],previous[PIXELS];
static int peeling;
static int width,height,py0,py1,part;
static P dx,dy,eye,origin;
static float step,tol;
static float buf[120000];
API float *input(void){return buf;}
API u32 *output(void){return pixels;}
API float *zbuffer(void){return depths;}

static float prod(float a,float b){return a>0&&b>0?SQ(a*a+b*b):max(a,b);}
static float blend(float a,float b,float r,float bevel){
    if(bevel>0)return max(max(a,b),(a+b+bevel)*.707106781186548f);
    return r>0?prod(a+r,b+r)-r:max(a,b);
}
// Distance in the radial/axial meridian. The axis closes the polygon but
// contributes no wall to a solid of revolution.
static float section(const float *xy,int n,float x,float y){
    float d=1e20f;
    int in=0;
    for(int i=0;i<n-1;i++,xy+=4){
        float u=x-xy[0],v=y-xy[1],a=xy[4]-xy[0],b=xy[5]-xy[1];
        if((xy[1]>y)!=(xy[5]>y) && (u*b<v*a)==(b>0))in=!in;
        float l=a*a+b*b;
        if(l==0||(xy[0]==0&&xy[4]==0))continue;
        float k=max(0.f,min(1.f,(u*a+v*b)/l));
        u-=a*k;v-=b*k;d=min(d,u*u+v*v);
    }
    return in?-SQ(d):SQ(d);
}
extern float angleOf(float,float);
static float evalTool(int id,P p,int open){
    const Tool *t=tools+id;
    P a=sub(p,t->c);
    int kind=(int)t->kind;
    if(kind==2)return len(a)-t->r;
    float x=dot(a,t->x),y=dot(a,t->y),z=dot(a,t->z);
    float cap=(open==1?-z:open==-1?z:absf(z))-t->h;
    float u=absf(x)-t->r,v=absf(y)-t->w,d;
    const float *xy=pairs+4*(int)t->start;
    int n=(int)t->count;
    if(kind==0)d=prod(u,v);
    else if(kind==1)d=SQ(x*x+y*y)-t->r;
    else if(kind==3||kind==4){
        float s=0;
        if(kind==4){
            s=min(1.f,max(0.f,(z+t->h-t->neck)/(2*t->h-t->neck-t->collar)));
            s=s*s*s*(10+s*(-15+6*s));
        }
        d=contour(id,xy,n,x,y,s);
    }else{
        float rad=SQ(x*x+y*y);
        if(kind==5)return section(xy,n,rad,z);
        float pitch=t->rise*PI2;
        float phase=z-angleOf(y,x)*t->rise;
        // The finite turn ends lie beyond the two clipping planes.
        float k=__builtin_floorf((phase-xy[1])/pitch);
        float q=phase-pitch*k;
        float wall=min(section(xy,n,rad,q),section(xy,n,rad,q-pitch));
        return max(wall,max(t->lo-z,z-t->hi));
    }
    float r=t->edge*z>=0?t->rim:0;
    float value=prod(d+r,cap+r)-r;
    return t->chamfer>0?max(value,(x-t->r+z-t->h+t->chamfer)*.707106781186548f):value;
}

// A negative index means complement. All Boolean nodes are monotone maxima
// in these signed operands. A shared cap is closed by intersecting the two
// uncapped solids, just as in field.blood.
static int leaf(int id,int open){
    if(nn+1>=MAXN)return 0;
    nodes[++nn]=(Node){0,0,id,open,0,0}; return nn;
}
static int join(int a,int b,int cut,float r,float bevel){
    if(!a||!b||nn+1>=MAXN)return 0;
    nodes[++nn]=(Node){cut?a:-a,-b,0,0,r,bevel};
    return cut?nn:-nn;
}
API int setup(int count,int size){
    if(count<=0||count>MAXTOOLS||size<0||size>120000||size<36*count)return 0;
    nn=0;root=0;
    int parent=0,nf=size-count*36,stock=0,mode=0;
    float blendRadius=0,bevelWidth=0;
    if(nf>4*32768)return 0;
    for(int j=0;j<nf;j++)pairs[j]=buf[count*36+j];
    for(int i=0;i<count;i++){
        float *f=buf+36*i;
        Tool *t=tools+i;
        for(int j=0;j<28;j++)((float*)t)[j]=f[j];
        int n=t->count;
        if(!(t->start>=0&&n>=0&&n<=1024&&4*(t->start+n)<=nf))return 0;
        if(t->kind==3||t->kind==4)prepareContour(i,pairs+4*(int)t->start,n);
        if(f[35]){
            if(stock)root=join(stock,root,mode==2,blendRadius,bevelWidth);
            stock=root;mode=f[35];blendRadius=f[29];bevelWidth=f[30];root=0;
        }
        int op=f[28];
        int b=leaf(i,0);
        if(op==0){parent=root;root=b;}
        else root=join(root,b,op==2,f[29],f[30]);
        if(i&&f[31]){
            int u=leaf(i-1,1),v=leaf(i,-1);
            int common=join(u,-v,1,0,0);
            root=join(root,common,0,0,0);
        }
        if(f[32])root=join(parent,root,f[32]==2,f[33],f[34]);
        if(!root)return 0;
    }
    if(stock)root=join(stock,root,mode==2,blendRadius,bevelWidth);
    return root!=0;
}
static inline int pos(int e){return e<0?-e:e;}
static float field(const Node *tree,int e,P p){
    const Node *n=tree+pos(e);
    float d=n->a?blend(field(tree,n->a,p),field(tree,n->b,p),n->r,n->bevel):evalTool(n->id,p,n->open);
    return e<0?-d:d;
}
API float probe(float x,float y,float z){return field(nodes,root,(P){x,y,z});}

typedef struct {float lo,hi,speed;int e;} Bound;
static Node levels[18][MAXN];
// Per-cell interval arithmetic. Never prune solely on signs at the centre.
static Bound reduce(const Node *tree,int e,P p,float radius,Node *out,int *used){
    const Node *n=tree+pos(e);
    Bound v;
    if(!n->a){
        Tool *t=tools+n->id;
        float d=evalTool(n->id,p,n->open);
        float span=radius*t->speed+.00003f;
        v=(Bound){d-span,d+span,t->speed,++*used};out[v.e]=*n;
    }else{
        Bound a=reduce(tree,n->a,p,radius,out,used);
        Bound b=reduce(tree,n->b,p,radius,out,used);
        float r=n->r,c=n->bevel;
        if(a.lo>=b.hi+r && (c<=0||a.lo*.41421356f>=b.hi+c))v=a;
        else if(b.lo>=a.hi+r && (c<=0||b.lo*.41421356f>=a.hi+c))v=b;
        else{
            float speed=max(a.speed,b.speed);
            if(r>0||c>0)speed=max(speed,1.415f);
            v=(Bound){blend(a.lo,b.lo,r,c),blend(a.hi,b.hi,r,c),speed,++*used};
            out[v.e]=(Node){a.e,b.e,0,0,r,c};
        }
    }
    return e<0?(Bound){-v.hi,-v.lo,v.speed,-v.e}:v;
}
static inline int channel(float f){return (int)min(4095.f,max(0.f,2048.f+2047.f*f));}
static u32 normal(const Node *tree,int e,P p){
    float h=max(.00012f,min(.0025f,step*.055f));
    P x={h,0,0},y={0,h,0},z={0,0,h};
    P g={field(tree,e,add(p,x))-field(tree,e,sub(p,x)),
         field(tree,e,add(p,y))-field(tree,e,sub(p,y)),
         field(tree,e,add(p,z))-field(tree,e,sub(p,z))};
    g=mul(g,1.f/max(.0000001f,len(g)));
    float nx=dot(g,dx)/step,ny=-dot(g,dy)/step;
    float inv=1/max(.000001f,absf(nx)+absf(ny)+absf(dot(g,eye)));
    return channel(nx*inv)|(channel(ny*inv)<<12)|((u32)part<<24);
}
static int left,right,top,bottom;
static float blockRadius;
static int cast(const Node *tree,int e,P center,float near,float far,int level){
    float mid=(near+far)*.5f,half=(near-far)*.5f;
    int used=0;
    Node *local=levels[level];
    Bound v=reduce(tree,e,add(center,mul(eye,mid)),SQ(blockRadius+half*half),local,&used);
    if(v.lo>tol||v.hi< -tol)return 0;
    if(level<16 && half>max(1.5f,10*step)){
        if(cast(local,v.e,center,near,mid,level+1))return 1;
        return cast(local,v.e,center,mid,far,level+1);
    }
    float stride=.94f/v.speed;
    int all=1;
    for(int j=top;j<bottom;j++){
        P row=add(origin,mul(dy,j));
        for(int i=left;i<right;i++){
            int k=(j-py0)*width+i;
            if(depths[k]>=near)continue;
            if(peeling && previous[k]<=far){if(previous[k]>-1e9f)all=0;continue;}
            P o=add(row,mul(dx,i));
            float stop=max(depths[k],far),z=near;
            if(peeling)z=min(z,previous[k]-max(.0005f,step*.22f));
            int hit=0;
            for(int iter=0;iter<112 && z>=stop;iter++){
                P q=add(o,mul(eye,z));
                float d=field(local,v.e,q);
                if(peeling)d=absf(d);
                if(d<=tol){
                    if(d< -tol){
                        // Recover the first crossing after an aggressive step.
                        float a=z,b=near;
                        for(int s=0;s<12;s++){
                            float m=(a+b)*.5f;
                            if(field(local,v.e,add(o,mul(eye,m)))<0)a=m;else b=m;
                        }
                        z=(a+b)*.5f;q=add(o,mul(eye,z));
                    }
                    pixels[k]=normal(local,v.e,q);
                    depths[k]=z;hit=1;break;
                }
                z-=d*stride;
            }
            if(!hit&&depths[k]<far)all=0;
        }
    }
    return all;
}
API int begin(int w,int h,int y0,int y1,float pixel){
    if(w<=0||h<=0||w>8192||h>8192||w*h>PIXELS||y0<0||y0>=y1||y1>h)return 0;
    peeling=0; width=w;height=h;py0=y0;py1=y1;step=pixel;
    tol=max(.000015f,min(.003f,step*.01f));
    for(int k=0;k<w*(y1-y0);k++){pixels[k]=0;depths[k]=-1e10f;}
    return 1;
}
API void peel(void){
    peeling=1;
    for(int k=0;k<width*(py1-py0);k++){
        previous[k]=depths[k];depths[k]=-1e10f;pixels[k]=0;
    }
}
API void draw(int which,int x0,int y0,int x1,int y1,float near,float far){
    part=which;
    dx=mul((P){buf[0],buf[1],buf[2]},step);
    dy=mul((P){buf[3],buf[4],buf[5]},-step);
    eye=(P){buf[6],buf[7],buf[8]};
    origin=add((P){buf[9],buf[10],buf[11]},add(mul(dx,.5f-width*.5f),mul(dy,.5f-height*.5f)));
    if(x0<0)x0=0;if(y0<py0)y0=py0;if(x1>width)x1=width;if(y1>py1)y1=py1;
    for(top=y0;top<y1;top+=TILE)for(left=x0;left<x1;left+=TILE){
        bottom=top+TILE<y1?top+TILE:y1;
        right=left+TILE<x1?left+TILE:x1;
        float u=(right-left-1)*.5f,v=(bottom-top-1)*.5f;
        blockRadius=(u*u+v*v)*step*step;
        P center=add(origin,add(mul(dx,left+u),mul(dy,top+v)));
        cast(nodes,root,center,near,far,0);
    }
}
#ifdef __wasm__
#include "live.h"
#endif
