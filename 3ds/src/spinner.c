/* Fidget spinner: how it turns, and the count of its turns on the SD card. bottom_draw.c draws it. */
#include "native_spinner.h"
#include "native_profile.h"
#include "native_io.h"
#include "native_perf.h"
#include <errno.h>
#include <math.h>
#include <stdio.h>
#define PATH SSB_DATA_DIR "/spinner.cfg"
#define TURN 6.2831853f
#define SPEED_MAX 1.4f      /* about 800 turns per minute */
NativeSpinner native_spinner;
static int held,changed;
static float finger,push,still;
typedef struct {uint32_t total,best;} Saved;
void nativeSpinnerLoad(void){
    unsigned total,best;
    FILE* f=fopen(PATH,"rb");if(!f)return;
    if(fscanf(f,"spins=%u\nbest=%u",&total,&best)==2){native_spinner.total=total;native_spinner.best=best;}
    fclose(f);
}
static void writeSpinner(const void* data){
    const Saved* s=data;
    FILE* f=fopen(PATH ".tmp","wb");if(!f)goto failed;
    int ok=fprintf(f,"spins=%u\nbest=%u\n",(unsigned)s->total,(unsigned)s->best)>0;
    if(fclose(f))ok=0;
    if(!ok||(remove(PATH)&&errno!=ENOENT)||rename(PATH ".tmp",PATH))goto failed;
    return;
failed: __atomic_fetch_add(&native_perf_error,1,__ATOMIC_RELAXED);
}
void nativeSpinnerSave(void){
    if(!changed)return;
    Saved s={native_spinner.total,native_spinner.best};
    if(!nativeIoSubmit(writeSpinner,&s,sizeof s,7))changed=0;
}
void nativeSpinnerReset(void){native_spinner.match=native_spinner.total=native_spinner.best=0;native_spinner.turned=0;changed=1;nativeSpinnerSave();}
void nativeSpinnerNewMatch(void){native_spinner.match=0;}
unsigned nativeSpinnerRpm(void){return (unsigned)(fabsf(native_spinner.speed)*(3600.0f/TURN)+0.5f);}
static float wrap(float a){while(a>TURN/2)a-=TURN;while(a<-TURN/2)a+=TURN;return a;}
static float fingerAngle(unsigned x,unsigned y){return atan2f((float)y-SPINNER_Y,(float)x-SPINNER_X);}
int nativeSpinnerTouch(unsigned x,unsigned y){
    int dx=(int)x-SPINNER_X,dy=(int)y-SPINNER_Y;
    if(dx*dx+dy*dy>(SPINNER_R+8)*(SPINNER_R+8))return 0;
    held=1;push=still=0;finger=fingerAngle(x,y);return 1;
}
void nativeSpinnerTouchMove(unsigned x,unsigned y){
    if(!held)return;
    int dx=(int)x-SPINNER_X,dy=(int)y-SPINNER_Y;
    float a=fingerAngle(x,y);
    /* Right on the middle the angle means nothing. */
    if(dx*dx+dy*dy>=14*14)push+=wrap(a-finger);
    finger=a;
}
void nativeSpinnerTouchRelease(void){held=0;}
int nativeSpinnerStep(float ticks){
    NativeSpinner* s=&native_spinner;
    if(ticks>6)ticks=6;
    if(ticks<=0)return s->speed!=0;
    if(push!=0){
        /* The finger takes it along; a flick the way it already turns makes it faster still. */
        float p=push/ticks;
        if(p*s->speed<0)s->speed+=p;
        else if(fabsf(p)>fabsf(s->speed))s->speed=p;
        else s->speed+=p*0.3f;
        push=0;still=0;
    }else if(held){
        /* A finger resting on it brakes. */
        still+=ticks;if(still>5)s->speed*=powf(0.86f,ticks);
    }
    if(s->speed>SPEED_MAX)s->speed=SPEED_MAX;
    if(s->speed<-SPEED_MAX)s->speed=-SPEED_MAX;
    s->speed*=1.0f-0.0025f*ticks;
    if(fabsf(s->speed)<0.004f)s->speed=0;
    float step=s->speed*ticks;
    s->angle=wrap(s->angle+step);
    /* Turning back and forth on the spot is no spin: the way back takes the angle off again. */
    s->turned+=step;
    if(s->turned>=TURN||s->turned<=-TURN){
        s->turned+=s->turned>0?-TURN:TURN;s->match++;s->total++;changed=1;
    }
    unsigned rpm=nativeSpinnerRpm();
    if(!held&&rpm>s->best){s->best=rpm;changed=1;}
    return s->speed!=0;
}
