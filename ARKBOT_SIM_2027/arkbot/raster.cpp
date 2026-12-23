// Small CPU z-buffer for CAD triangles. All geometry and interaction live in Python.
#include <cmath>
#include <algorithm>
#include <cstdint>
using namespace std;
struct V {float x,y,z;};
static inline V sub(V a,V b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
static inline V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
static inline float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static inline V project(const float* m,V a){
    return {m[0]*a.x+m[1]*a.y+m[2]*a.z+m[3],
            m[4]*a.x+m[5]*a.y+m[6]*a.z+m[7],
            m[8]*a.x+m[9]*a.y+m[10]*a.z+m[11]};
}
extern "C" void triangles(int w,int h,uint32_t* pix,float* depth,
 const V* data,int n,const float* m,int rgb){
    for(int i=0;i<n;i++,data+=3){
        V a=project(m,data[0]),b=project(m,data[1]),c=project(m,data[2]);
        int x0=max(0,(int)ceilf(min({a.x,b.x,c.x}))), x1=min(w-1,(int)floorf(max({a.x,b.x,c.x})));
        int y0=max(0,(int)ceilf(min({a.y,b.y,c.y}))), y1=min(h-1,(int)floorf(max({a.y,b.y,c.y})));
        if(x0>x1||y0>y1) continue;
        V e=sub(b,a),f=sub(c,a),normal=cross(e,f);
        if(fabsf(normal.z)<1e-6f) continue;
        float inv=1.f/normal.z;
        float scale=copysignf(1.f/sqrtf(dot(normal,normal)),normal.z);
        V N={normal.x*scale,normal.y*scale,normal.z*scale};
        float light=.51f+.53f*max(0.f,dot(N,{-.45f,-.75f,.48f}))+.20f*max(0.f,dot(N,{.9f,-.3f,.25f}));
        float spec=42*powf(max(0.f,dot(N,{-.26f,-.44f,.857f})),26.f)+19*powf(1-N.z,3.f);
        auto channel=[&](int k){return min(255u,(unsigned)(((rgb>>k)&255)*light+spec))<<k;};
        uint32_t color=0xff000000|channel(16)|channel(8)|channel(0);
        for(int y=y0;y<=y1;y++){
            float dy=y-a.y,dx=x0-a.x;
            float u=(dx*f.y-dy*f.x)*inv,v=(dy*e.x-dx*e.y)*inv;
            for(int x=x0;x<=x1;x++,u+=f.y*inv,v-=e.y*inv){
                if(u<-.00002f||v<-.00002f||u+v>1.00002f) continue;
                int j=y*w+x;
                float z=a.z+u*e.z+v*f.z;
                if(z>depth[j]){depth[j]=z;pix[j]=color;}
            }
        }
    }
}
extern "C" void edges(int w,int h,uint32_t* p,const float* z,float unit){
    for(int i=w+1;i<w*(h-1)-1;i++){
        if(!p[i])continue;
        float dz=max({z[i-1],z[i+1],z[i-w],z[i+w]})-z[i];
        if(dz>2.2f*unit) p[i]=0xff000000|((p[i]>>1)&0x7f7f7f);
    }
}
