#pragma once
// Portable 2027 controller. Matches ARKBOT_SIM_2027/arkbot/steering.py.
// Dimensions in mm. Body axes +X forward, +Y left, +yaw CCW.
#include <cmath>
#include "toe_profile.h"
#include <stdint.h>

namespace ark {
constexpr float dt=.020f, piRad=3.14159265358979323846f;
constexpr int legToBoard[4]={2,0,3,1}; // FL, FR, RL, RR -> FR, RR, FL, RL
constexpr int liftOrder[4]={3,0,2,1}; // RR, FL, RL, FR
constexpr float chassisZ=67.70972f;
struct Point {
    float x=0, y=0;
    Point operator+(Point b) const { return {x+b.x,y+b.y}; }
    Point operator-(Point b) const { return {x-b.x,y-b.y}; }
    Point operator*(float f) const { return {x*f,y*f}; }
    Point turn(float a) const {
        float c=cosf(a),s=sinf(a);
        return {x*c-y*s,x*s+y*c};
    }
};
struct Command {
    float x=0,y=0,w=0;
    bool valid() const {
        return fabsf(x)<=1 && fabsf(y)<=1 && fabsf(w)<=1;
    }
    bool zero() const { return x==0 && y==0 && w==0; }
};
struct Velocity {
    Point v;
    float w=0;
    static Velocity from(Command c) {
        float norm=fmaxf(1.f,hypotf(c.x,c.y)+fabsf(c.w));
        return {{21*c.x/norm,21*c.y/norm},c.w*(4.8f*piRad/180)/norm};
    }
    void smooth(Velocity goal) {
        v=v+(goal.v-v)*.24f;
        w+=(goal.w-w)*.24f;
    }
};
struct Pose {
    Point xy;
    float heading=0;
    Pose advance(Velocity v,float seconds) const {
        float a=v.w*seconds*.5f;
        float scale=fabsf(a)<1.e-5f?1.f:sinf(a)/a;
        return {xy+v.v.turn(heading+a)*(seconds*scale),heading+2*a};
    }
};
struct Joints {float yaw=0,pitch=0,knee=0;};

inline bool inverse(int i,Point xy,float z,Joints& out) {
    const float x=(i<2?xy.x:-xy.x)-72.5f;
    const float y=(i%2?-xy.y:xy.y)-70;
    float r2=x*x+y*y-16;
    if(!(r2>=0))return false;
    float r=sqrtf(r2),u=r-72.5f,v=z-35.5f;
    float ck=(u*u+v*v-84*84-144.5f*144.5f)/(2*84*144.5f);
    if(!(fabsf(ck)<=1))return false;
    float k=acosf(ck);
    float p=atan2f(v,u)+atan2f(144.5f*sinf(k),84+144.5f*ck);
    float q=atan2f(x,y)-atan2f(4,r);
    out={q*180/piRad,p*180/piRad,k*180/piRad};
    return out.yaw>=-10 && out.yaw<=80 && out.pitch>=-65 && out.pitch<=70 &&
           out.knee>=0 && out.knee<=150;
}

// Project the lower CAD profile with the same 0.50 mm preload as the simulator.
inline bool solve(int i,Point xy,float lift,Joints& output) {
    float z=5.f-chassisZ-.50f;
    for(int n=0;n<4;++n) {
        if(!inverse(i,xy,z,output))return false;
        float shin=(output.pitch+90-output.knee)*piRad/180;
        float axis=cosf(shin),side=sinf(shin);
        if(axis<.3f)return false;
        float low=0;
        for(const auto &pt:toe)low=fminf(low,axis*pt[1]-side*pt[0]);
        z=-low-chassisZ-.50f*axis;
    }
    for(int n=0;n<24;++n) {
        if(inverse(i,xy,z+lift,output))return true;
        lift*=.9f;
    }
    return false;
}

inline void jointToServo(int i,Joints a,float (&out)[3]){
    bool mirrored=i==0 || i==3;
    out[0]=90+(mirrored?-a.yaw:a.yaw);
    out[1]=90+(mirrored?a.pitch:-a.pitch);
    out[2]=mirrored?a.knee:180-a.knee;
}
inline bool toCount(float degrees,float trim,int& count){
    float target=degrees+trim;
    if(!(target>=0 && target<=180))return false;
    count=lroundf(102.f+410.f*target/180.f);
    return true;
}

// Bit positions use FL, FR, RL, RR. Three equal samples change each output.
struct Switches {
    uint8_t raw=0,closed=0,history[4]={};
    void sample(uint8_t bits){
        raw=bits;
        for(int i=0;i<4;i++){
            history[i]=((history[i]<<1)|((bits>>i)&1))&7;
            if(history[i]==7)closed|=1<<i;
            if(history[i]==0)closed&=~(1<<i);
        }
    }
};

struct Input {
    Command cmd;
    uint32_t last=0;
    bool expired=false;
    bool accept(Command c,uint32_t now){
        if(!c.valid() || (expired && !c.zero()))return false;
        cmd=c; last=now; expired=false;
        return true;
    }
    Command read(uint32_t now){
        if(!cmd.zero() && uint32_t(now-last)>=300){cmd={};expired=true;}
        return cmd;
    }
};

struct Drive {
    Pose body;
    Velocity velocity;
    Point feet[4],start,goal;
    Joints joints[4];
    int tick=0,active=-1,age=0,wait=0;
    bool released=false;
    const char* fault=nullptr;
    static Point nominal(int i){
        return {i<2?155.08343f:-155.08343f, i%2?-189.82302f:189.82302f};
    }
    Drive(){
        for(int i=0;i<4;i++){
            feet[i]=nominal(i);
            if(!solve(i,feet[i],0,joints[i]))fault="invalid stance";
        }
    }
    bool moving()const {return active>=0 || velocity.v.x || velocity.v.y || velocity.w;}
    bool fail(const char* reason){fault=reason;return false;}

    // In preview only, feedback=false permits explicitly open-loop operation.
    // A fault freezes the last accepted pose until an explicit session exit.
    bool step(Command request,bool feedback,uint8_t closed) {
        if(fault)return false;
        if(!request.valid())return fail("invalid command");
        if(feedback){
            uint8_t required=active<0?15:15^(1<<active);
            if((closed&required)!=required)return fail("support lost");
            if(active>=0){
                bool pressed=closed&(1<<active);
                if(!pressed)released=true;
                if(age>=12 && !released)return fail("switch stuck closed");
                if(released && pressed && age<30)return fail("early contact");
                if(age>=34){
                    if(!pressed){
                        if(++wait>=15)return fail("landing timeout");
                        return true;
                    }
                    active=-1;
                }
            }
        }
        auto target=Velocity::from(request);
        velocity.smooth(target);
        if(request.zero() && hypotf(hypotf(velocity.v.x,velocity.v.y),240*velocity.w)<.18f)
            velocity={};
        if(!moving() && request.zero())return true;
        if(tick%34==0 && active<0 && !request.zero()){
            active=liftOrder[tick/34];
            age=wait=0; released=false;
            start=feet[active];
            auto prediction=body.advance(target,1.70f);
            goal=prediction.xy+nominal(active).turn(prediction.heading);
        }
        Pose next=body.advance(velocity,dt);
        float lift=0;
        Point swing;
        if(active>=0){
            float t=(++age)/34.f;
            float s=t*t*t*(10+t*(-15+6*t));
            swing=start+(goal-start)*s;
            float a=sinf(piRad*t);
            lift=23*a*a;
        }
        Joints candidate[4];
        for(int i=0;i<4;i++){
            Point local=((active==i?swing:feet[i])-next.xy).turn(-next.heading);
            if(!solve(i,local,active==i?lift:0,candidate[i]))return fail("reach limit");
        }
        body=next;
        for(int i=0;i<4;i++)joints[i]=candidate[i];
        if(active>=0){
            feet[active]=swing;
            if(age==34 && !feedback)active=-1;
        }
        if(active<0 && tick%34==0 && request.zero())return true;
        tick=(tick+1)%136;
        if(active<0 && request.zero())tick=((tick+33)/34*34)%136;
        return true;
    }
};
} // namespace ark
