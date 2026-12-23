#pragma once
// Included once by main.cpp after the hardware declarations.
#include "drive_core.h"
#include "drive_page.h"

namespace joystick {
constexpr int pins[]={ARKBOT_FOOT_PINS}; // FL, FR, RL, RR
static_assert(sizeof(pins)/sizeof(*pins)==4,"Set four foot GPIO numbers");
constexpr bool wired=pins[0]>=0 && pins[1]>=0 && pins[2]>=0 && pins[3]>=0;
static_assert(!ARKBOT_LIVE_DRIVE || wired,"Live drive requires all four switch GPIOs");
#if ARKBOT_LIVE_DRIVE
constexpr float trims[][3]=ARKBOT_SERVO_TRIMS;
static_assert(sizeof(trims)/sizeof(*trims)==4,"Supply four rows of servo trims");
#else
constexpr float trims[4][3]={};
#endif
enum Mode { Off, Preview, Live };
Mode mode=Off;
SemaphoreHandle_t mutex=nullptr;
ark::Switches sensors;
ark::Drive drive;
ark::Input input;
bool pinsOK=false;
struct Lock {
    Lock(){xSemaphoreTake(mutex,portMAX_DELAY);}
    ~Lock(){xSemaphoreGive(mutex);}
};

void init(){
    mutex=xSemaphoreCreateMutex();
    if(!mutex || !wired)return;
    for(int i=0;i<4;i++){
        int pin=pins[i];
        if(!digitalPinIsValid(pin) || pin==SDA || pin==SCL || pin==BUZZER_PIN ||
            pin==BATTERY_ADC_PIN || pin==ANT_PWR_PIN || pin==ANT_SEL_PIN)return;
        for(int j=0;j<i;++j)if(pins[j]==pin)return;
    }
    for(int pin:pins)pinMode(pin,ARKBOT_SWITCH_ACTIVE_LOW?INPUT_PULLUP:INPUT_PULLDOWN);
    pinsOK=true;
}
bool busy(){
    if(!mutex)return false;
    Lock l;
    return mode!=Off;
}

bool writeFrame(bool disable){
    if(!pcaReady)return false;
    int pulses[4][3]={};
    if(!disable){
        for(int i=0;i<4;i++){
            float angles[3];
            ark::jointToServo(i,drive.joints[i],angles);
            for(int j=0;j<3;j++){
                if(!ark::toCount(angles[j],trims[i][j],pulses[i][j]))return false;
            }
        }
    }
    if(!i2cMutex || xSemaphoreTake(i2cMutex,pdMS_TO_TICKS(12))!=pdTRUE)return false;
    bool ok=true;
    for(int i=0;i<4;i++){
        int leg=ark::legToBoard[i];
        for(int j=0;j<3;j++){
            int channel=SERVO_CHANNELS[leg][j];
            if(pwm.setPWM(channel,0,disable?4096:pulses[i][j])!=0)ok=false;
            if(!disable)currentAngles[leg][j]=lroundf((pulses[i][j]-102)*180.f/410);
            servoEnabled[leg][j]=!disable;
        }
    }
    xSemaphoreGive(i2cMutex);
    return ok;
}

// Called by the dedicated 50 Hz task. Return true while the new planner owns motion.
bool update(){
    if(!mutex)return false;
    Lock l;
    if(pinsOK){
        uint8_t bits=0;
        for(int i=0;i<4;i++)
            if(digitalRead(pins[i])==(ARKBOT_SWITCH_ACTIVE_LOW?LOW:HIGH))bits|=1<<i;
        sensors.sample(bits);
    }
    if(mode==Off)return false;
    if(drive.fault)return true;
    if(drive.step(input.read(millis()),mode==Live,sensors.closed) && mode==Live){
        if(!writeFrame(false))drive.fail("PWM write failed");
    }
    return true;
}

// Commands and ownership changes are serialized with the motion task.
// Preview never calls writeFrame. Live sessions can only be armed over USB.
bool command(const String& op,ark::Command c={},bool usb=false){
    if(!mutex)return false;
    Lock l;
    if(op=="exit"){
        if(mode==Live && !writeFrame(true)){
            drive.fail("release failed");
            return false;
        }
        mode=Off;
        input={};
        drive=ark::Drive();
        return true;
    }
    if(op=="preview" || op=="arm"){
        if(mode!=Off || kinematicsActive || isActionRunning ||
           (actionQueue && uxQueueMessagesWaiting(actionQueue)))return false;
        for(auto &leg:servoEnabled)for(bool enabled:leg)if(enabled)return false;
        if(op=="arm" && (!usb || !ARKBOT_LIVE_DRIVE || !pcaReady ||
                         !pinsOK || sensors.closed!=15))return false;
        drive=ark::Drive();
        input={};
        mode=op=="arm"?Live:Preview;
        return true;
    }
    if(mode==Off)return false;
    if(op=="stop"){input.cmd={};input.expired=true;return true;}
    if(op!="stick" || drive.fault || !c.valid())return false;
    uint32_t now=millis();
    input.read(now);
    return input.accept(c,now);
}

String status(){
    if(!mutex)return "{\"mode\":\"unavailable\"}";
    Lock l;
    String s;
    s.reserve(530);
    s="{\"mode\":\"";
    s+=(mode==Off?"off":mode==Live?"live":"preview");
    s+="\",\"order\":[\"FL\",\"FR\",\"RL\",\"RR\"],\"wired\":";
    s+=pinsOK?"true":"false";
    s+=",\"raw\":";s+=pinsOK?String(sensors.raw):String("null");
    s+=",\"closed\":";s+=pinsOK?String(sensors.closed):String("null");
    s+=",\"expired\":";s+=input.expired?"true":"false";
    s+=",\"fault\":\"";s+=drive.fault?drive.fault:"";
    s+="\",\"swing\":"+String(drive.active)+",\"tick\":"+String(drive.tick);
    s+=",\"x_mm\":"+String(drive.body.xy.x,2)+",\"y_mm\":"+String(drive.body.xy.y,2);
    s+=",\"heading_deg\":"+String(drive.body.heading*180/ark::piRad,2);
    s+=",\"joints\":[";
    for(int i=0;i<4;i++){
        if(i)s+=",";
        const auto &j=drive.joints[i];
        s+="["+String(j.yaw,2)+","+String(j.pitch,2)+","+String(j.knee,2)+"]";
    }
    return s+"]}";
}

bool number(const String& v,float& result){
    char* end=nullptr;
    result=strtof(v.c_str(),&end);
    return end!=v.c_str() && *end=='\0' && fabsf(result)<=1;
}

void http(){
    String op=server.arg("mode");
    ark::Command c;
    if(op=="stick" && !(number(server.arg("forward"),c.x) &&
                        number(server.arg("left"),c.y) && number(server.arg("turn"),c.w))){
        server.send(400,"application/json","{\"error\":\"expected three axes in [-1,1]\"}");
        return;
    }
    bool ok=command(op,c);
    server.send(ok?200:409,"application/json",status());
}

void serial(const String& args){
    ark::Command c;
    char extra;
    bool ok=false;
    if(args.startsWith("stick ")){
        if(sscanf(args.c_str(),"stick %f %f %f %c",&c.x,&c.y,&c.w,&extra)==3)
            ok=command("stick",c,true);
    } else if(args=="status")ok=true;
    else if(args!="stick")ok=command(args,{},true);
    Serial.println(String("{\"ok\":")+(ok?"true":"false")+",\"drive\":"+status()+"}");
}

bool rejectLegacy(){
    if(!busy())return false;
    server.send(409,"application/json","{\"error\":\"exit joystick drive first\"}");
    return true;
}
} // namespace joystick
