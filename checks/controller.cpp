#include <initializer_list>
#include <cassert>
#include <cstdio>
#include <limits>
#include "drive_core.h"

int main() {
    using namespace ark;
    Input input;
    Command go{1,0,0};
    assert(!input.accept({NAN,0,0},100));
    assert(!input.accept({0,2,0},100));
    assert(input.accept(go,0xfffffff0u));
    assert(!input.read(283).zero());
    assert(input.read(284).zero() && input.expired);
    assert(!input.accept(go,285));
    assert(input.accept({},286) && input.accept(go,287));
    assert(!input.expired);
    Switches switches;
    for(int mask:{15,0,15,15})switches.sample(mask);
    assert(switches.closed==0);
    switches.sample(15);
    assert(switches.closed==15);
    for(int i=0;i<3;++i)switches.sample(7);
    assert(switches.closed==7);
    Drive noSupport;
    assert(!noSupport.step(go,true,13));
    assert(!noSupport.step(go,true,15));
    Drive stuck;
    for(int i=0;i<12;++i)assert(stuck.step(go,true,15));
    assert(!stuck.step(go,true,15));
    Drive missing;
    assert(missing.step(go,true,15));
    assert(missing.active==3);
    for(int i=0;i<33;++i)assert(missing.step(go,true,7));
    auto x=missing.body.xy.x;
    for(int i=0;i<14;++i)assert(missing.step(go,true,7));
    assert(missing.body.xy.x==x && !missing.step(go,true,7));
    Drive early;
    assert(early.step(go,true,15));
    assert(early.step(go,true,7));
    assert(!early.step(go,true,15));
    Drive normal;
    for(int i=0;i<136;++i){
        auto mask=i%34==0?15:15^(1<<liftOrder[i/34]);
        assert(normal.step(go,true,mask));
        assert(normal.active==liftOrder[i/34]);
    }
    assert(normal.step({},true,15) && normal.active<0);
    int count;
    assert(toCount(90,0,count) && count==307);
    assert(!toCount(180,1,count) && !toCount(0,-1,count));
    Joints wrong;
    assert(!inverse(0,{900,900},0,wrong));
    for(int i=0;i<4;i++){
        float a[3]; jointToServo(i,{33,33,122},a);
        if(i==0||i==3)assert(a[0]==57 && a[1]==123 && a[2]==122);
        else assert(a[0]==123 && a[1]==57 && a[2]==58);
    }
    // Read the same joystick stream as the Python model.
    Drive drive;
    Command c;
    while(scanf("%f%f%f",&c.x,&c.y,&c.w)==3){
        assert(drive.step(c,false,0));
        printf("%.6f %.6f %.6f",drive.body.xy.x,drive.body.xy.y,drive.body.heading);
        for(auto j:drive.joints)printf(" %.6f %.6f %.6f",j.yaw,j.pitch,j.knee);
        printf("\n");
    }
}
