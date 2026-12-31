#include "native_controls.h"
#include "native_profile.h"
#include "native_io.h"
#include "native_perf.h"
#include <stdio.h>
#include <string.h>
#include <errno.h>
#ifndef CONTROLS_PATH
#define CONTROLS_PATH SSB_DATA_DIR "/controls.cfg"
#endif
uint32_t native_tap_jump_disabled,native_cstick_mode;
static const char* const modeNames[CSTICK_MODE_COUNT]={"smash","tilt","jump"};
const char* nativeCstickModeName(void){
    static const char* const shown[CSTICK_MODE_COUNT]={"SMASH","TILT","JUMP"};
    return shown[native_cstick_mode];
}
void nativeControlsLoad(void){
    native_tap_jump_disabled=0;native_cstick_mode=CSTICK_MODE_SMASH;
    FILE* f=fopen(CONTROLS_PATH,"rb");if(!f)return;
    char data[64]={0},mode[8]={0};size_t n=fread(data,1,sizeof(data)-1,f);fclose(f);
    unsigned tap;int end=0;
    if(sscanf(data,"tap_jump=%u\nc_stick=%7s\n%n",&tap,mode,&end)!=2||end!=(int)n||tap>1)return;
    /* Older files hold 0 or 1 (off or on): those keep tap jump and start on SMASH. */
    unsigned m=CSTICK_MODE_SMASH;
    if(strcmp(mode,"0")&&strcmp(mode,"1")){for(m=0;m<CSTICK_MODE_COUNT&&strcmp(mode,modeNames[m]);m++){}if(m==CSTICK_MODE_COUNT)return;}
    native_tap_jump_disabled=!tap;native_cstick_mode=m;
}
static void writeControls(const void* data){
    const uint32_t* values=data;
    FILE* f=fopen(CONTROLS_PATH ".tmp","wb");if(!f)goto failed;
    int ok=fprintf(f,"tap_jump=%u\nc_stick=%s\n",!values[0],modeNames[values[1]])>0;
    if(fflush(f))ok=0;if(fclose(f))ok=0;if(!ok)goto failed;
    if(remove(CONTROLS_PATH)&&errno!=ENOENT)goto failed;
    if(rename(CONTROLS_PATH ".tmp",CONTROLS_PATH))goto failed;
    return;
failed:__atomic_fetch_add(&native_perf_error,1,__ATOMIC_RELAXED);
}
int nativeControlsToggle(unsigned option){
    if(option==CONTROLS_TAP_JUMP)native_tap_jump_disabled=!native_tap_jump_disabled;
    else if(option==CONTROLS_CSTICK_NEXT)native_cstick_mode=(native_cstick_mode+1)%CSTICK_MODE_COUNT;
    else if(option==CONTROLS_CSTICK_PREV)native_cstick_mode=(native_cstick_mode+CSTICK_MODE_COUNT-1)%CSTICK_MODE_COUNT;
    else return -1;
    uint32_t values[]={native_tap_jump_disabled,native_cstick_mode};
    return nativeIoSubmit(writeControls,values,sizeof(values),4);
}
