#include <3ds.h>
#include "native_profile.h"
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <stdint.h>
#include <errno.h>
#include <malloc.h>
#include "native_perf.h"
#include "native_display.h"
#include "native_spinner.h"
#include "native_bottom.h"
#include "port_menu_bridge.h"
#include "native_io.h"
#include "native_controls.h"
#include "native_audio.h"
#include "native_render_thread.h"
#include "native_data.h"
#include "rom_patch.h"
#include "update_3ds.h"
#include "native_old3ds.h"

extern void ssb_game_init(void),ssb_game_tick(void);
extern void nativeAssetsShutdown(void);
extern volatile uint32_t ssb_frame_count,ssb_display_lists;
uint32_t __stacksize__=512*1024;
#ifdef SSB_PROFILE_UNLOCKED
int native_profile_unlocked=1;
#else
int native_profile_unlocked;
#endif
volatile uint32_t ssb_test_buttons;
volatile int32_t ssb_test_stick_x,ssb_test_stick_y;
volatile uint32_t ssb_test_active;
/* Diagnostic taps enter the same hit test and save path as real HID input. */
volatile uint32_t native_test_touch;
volatile uint32_t native_test_cstick_active;
volatile int32_t native_test_cstick_x,native_test_cstick_y;
#if defined(SSB_BENCH)
/* Release code with logging, metrics and scripted input, configured from
 * sdmc:/3ds/smashremix/bench.txt instead of a debugger. Never shipped. */
volatile uint32_t ssb_test_frame_limit;
volatile uint32_t ssb_test_inputs=1;
volatile uint32_t ssb_test_logging=1;
volatile uint32_t ssb_test_metrics=1;
volatile uint32_t ssb_test_boot_gate=1;
#elif defined(SSB_RELEASE)
volatile uint32_t ssb_test_frame_limit;
volatile uint32_t ssb_test_inputs;
volatile uint32_t ssb_test_logging;
volatile uint32_t ssb_test_metrics;
volatile uint32_t ssb_test_boot_gate=1;
#else
volatile uint32_t ssb_test_frame_limit=600;
volatile uint32_t ssb_test_inputs=1;
volatile uint32_t ssb_test_logging=1;
volatile uint32_t ssb_test_metrics=1;
volatile uint32_t ssb_test_boot_gate;
#endif
volatile uint32_t ssb_test_capture_audio;
volatile int32_t ssb_test_single_stage=-1;
volatile int32_t ssb_test_start_scene=-1;
static FILE* audioCapture;
static uint32_t audioCaptureBytes;
static ndspWaveBuf dspCapture;
static volatile bool dspCaptureProgress,dspCaptureDone;
static FILE* logFile;
static uint16_t buttons;
static int8_t stickX,stickY;
static bool audioReady;
#define AUDIO_BUFFER_SAMPLES (AUDIO_CHUNK_SAMPLES*AUDIO_MAX_CHUNKS)
static ndspWaveBuf wave[6];
static int16_t* pcm;
static unsigned waveNext;
static uint32_t audioDrops,audioUnderruns;
static bool audioStarted;
static uint64_t audioStart;
void nativeAudioBegin(void){audioStart=svcGetSystemTick();}
void nativeAudioEnd(void){native_perf_render.audio_ms+=(svcGetSystemTick()-audioStart)*(1000.0f/SYSCLOCK_ARM11);}
volatile uint32_t native_fps_tenths,native_fps_updates;
static uint64_t fpsWindow;
static uint32_t fpsDisplayLists;
static aptHookCookie performanceAptHook;
static volatile int sAppClosing;
static void markAppClosing(void) {sAppClosing=1;native_app_closing=1;}
static void performanceAptEvent(APT_HookType hook,void* unused) {
    /* HOME suspend still has FS, so persist options there. aptMainLoop only
     * returns after a close request; libctru then runs APTHOOK_ONEXIT from
     * aptExit, after fsExit(), and sdmc/romfs fopen crashes on hardware. */
    if(hook==APTHOOK_ONSUSPEND){
        portMenuSaveOptions();nativePerfFinish("home");nativeIoDrain();nativePerfResetClock();
    }
    if(hook==APTHOOK_ONEXIT)markAppClosing();
    if(hook==APTHOOK_ONRESTORE)nativePerfResetClock();
}
static unsigned oldSkippedTotal;
static void updateFps(uint64_t now) {
    uint64_t elapsed=now-fpsWindow;
    if(elapsed<SYSCLOCK_ARM11/2)return;
    /* Count presented game frames, not eyes or simulation ticks. Update only
     * twice per second and flush only the CPU-owned bottom framebuffer. */
    unsigned drawn=ssb_display_lists-oldSkippedTotal; /* old 3DS: frames really drawn */
    native_fps_tenths=((uint64_t)(drawn-fpsDisplayLists)*10*SYSCLOCK_ARM11+elapsed/2)/elapsed;
    native_fps_updates++;
    fpsDisplayLists=drawn;fpsWindow=now;

}
static void captureDspCallback(void* unused) {
    if(dspCapture.offset)dspCaptureProgress=true;
    else if(dspCaptureProgress){ndspSetCapture(NULL);dspCaptureDone=true;}
}
void port_log(const char*,...);
static struct TestInput {unsigned begin,end,buttons;int x,y;} testInput[128];
static unsigned testInputCount;
static bool testInputsLoaded;
static void loadTestInputs(void) {
    if(!ssb_test_inputs||testInputsLoaded)return;
    testInputsLoaded=true;
    FILE* f=fopen(SSB_DATA_DIR "/test-input.txt","r");if(!f)return;
    while(testInputCount<128) {
        struct TestInput* p=&testInput[testInputCount];
        if(fscanf(f,"%u %u %x %d %d",&p->begin,&p->end,&p->buttons,&p->x,&p->y)!=5)break;
        testInputCount++;
    }
    fclose(f);port_log("Loaded %u scripted input intervals\n",testInputCount);
}

void port_log(const char* fmt,...) {
    if(!logFile||!ssb_test_logging)return;
    va_list va;va_start(va,fmt);vfprintf(logFile,fmt,va);va_end(va);
    if(strstr(fmt,"FAIL")||strstr(fmt,"assert")||strstr(fmt,"Assert")||strstr(fmt,"ABORT")||strstr(fmt,"Unexpected"))fflush(logFile);
}
void port_stats(const char* fmt,...) {
    if(!logFile||!ssb_test_metrics)return;
    va_list va;va_start(va,fmt);vfprintf(logFile,fmt,va);va_end(va);
}
extern void __real_abort(void) __attribute__((noreturn));
void __wrap_abort(void) __attribute__((noreturn));
void __wrap_abort(void) {
    if(logFile){
        fprintf(logFile,"ABORT frame=%lu caller=%p\n",(unsigned long)ssb_frame_count,__builtin_return_address(0));
        fflush(logFile);
    }
    __real_abort();
}
uint64_t native_time_ticks(void) {
    uint64_t t=svcGetSystemTick();
    return (t/SYSCLOCK_ARM11)*46875000ull+(t%SYSCLOCK_ARM11)*46875000ull/SYSCLOCK_ARM11;
}
void native_read_pad(uint16_t* b,int8_t* x,int8_t* y) {
    loadTestInputs();
    *b=buttons;*x=stickX;*y=stickY;
    if(testInputCount){
        *b=0;*x=0;*y=0;
        for(unsigned i=0;i<testInputCount;i++){
            struct TestInput* p=&testInput[i];
            if(!(p->buttons&0x100000)&&ssb_frame_count>=p->begin&&ssb_frame_count<p->end){*b=p->buttons;*x=p->x;*y=p->y;}
        }
    }
    if(ssb_test_active){*b=ssb_test_buttons;*x=ssb_test_stick_x;*y=ssb_test_stick_y;}
    if(native_bottom_menu_open){*b=0;*x=0;*y=0;}
}
#ifdef SSB_BENCH
/* Lines with 0x100000 are the second player's. */
bool native_test_second_pad(uint16_t* b,int8_t* x,int8_t* y) {
    bool any=false;
    for(unsigned i=0;i<testInputCount;i++){
        struct TestInput* p=&testInput[i];
        if(!(p->buttons&0x100000))continue;
        any=true;
        if(ssb_frame_count>=p->begin&&ssb_frame_count<p->end){*b=p->buttons;*x=p->x;*y=p->y;}
    }
    return any;
}
/* test-input bits above the N64 pad drive the options menu in bench runs:
 * 0x10000 SELECT, 0x20000 previous page, 0x40000 next page.
 * 0x200000 touches the bottom screen at 160+x, 120+y. */
static void testMenuInput(void){
    static bool select,touch;static int tx,ty;unsigned bits=0,keys=0;
    for(unsigned i=0;i<testInputCount;i++){
        struct TestInput* p=&testInput[i];
        if(ssb_frame_count>=p->begin&&ssb_frame_count<p->end){
            bits=p->buttons;if(bits&0x200000){tx=160+p->x;ty=120+p->y;}
        }
    }
    if(bits&0x200000){if(touch)nativeBottomTouchMove(tx,ty);else nativeBottomTouch(tx,ty);touch=true;}
    else if(touch){touch=false;nativeBottomTouchRelease(tx,ty);}
    bool now=(bits&0x10000)!=0;
    if(now&&!select)nativeBottomMenuToggle();
    select=now;
    static const unsigned from[]={0x0800,0x0400,0x0200,0x0100,0x8000,0x4000,0x20000,0x40000,0x0008};
    for(unsigned i=0;i<9;i++)if(bits&from[i])keys|=1u<<i;
    nativeBottomMenuInput(keys);
}
#endif
static u32 swallowKeys;
static void scanInput(void) {
    static bool touching;static touchPosition lastTouch;
    hidScanInput();uint32_t held=hidKeysHeld();circlePosition pos;hidCircleRead(&pos);
    circlePosition cstick={0};hidCstickRead(&cstick);
    if(native_test_cstick_active){
        /* Hysteresis arms at center. Hold 0 through READY/GO, then apply the
         * env C-stick so a constant SSB64_CSTICK can still fire a smash. */
        if(ssb_frame_count<560){cstick.dx=0;cstick.dy=0;}
        else {cstick.dx=native_test_cstick_x;cstick.dy=native_test_cstick_y;}
    }
#ifdef SSB_BENCH
    if(testInputCount){testMenuInput();buttons=0;stickX=stickY=0;nativeControlsScan(cstick.dx,cstick.dy);return;}
#endif
    if(hidKeysDown()&KEY_SELECT)nativeBottomMenuToggle();
    if(native_test_touch){
        touchPosition t={native_test_touch&65535,native_test_touch>>16};native_test_touch=0;
        nativeBottomTouch(t.px,t.py);nativeBottomTouchRelease(t.px,t.py);
    }else if(hidKeysDown()&KEY_TOUCH){
        hidTouchRead(&lastTouch);touching=true;nativeBottomTouch(lastTouch.px,lastTouch.py);
    }else if(touching&&(held&KEY_TOUCH)){
        hidTouchRead(&lastTouch);nativeBottomTouchMove(lastTouch.px,lastTouch.py);
    }else if(touching){touching=false;nativeBottomTouchRelease(lastTouch.px,lastTouch.py);}
    if(native_bottom_menu_open){
        unsigned k=0;
        if((held&KEY_DUP)||pos.dy>60)k|=BOTTOM_MENU_UP;
        if((held&KEY_DDOWN)||pos.dy<-60)k|=BOTTOM_MENU_DOWN;
        if((held&KEY_DLEFT)||pos.dx<-60)k|=BOTTOM_MENU_LEFT;
        if((held&KEY_DRIGHT)||pos.dx>60)k|=BOTTOM_MENU_RIGHT;
        if(held&KEY_A)k|=BOTTOM_MENU_ACTIVATE;
        if(held&KEY_B)k|=BOTTOM_MENU_BACK;
        if(held&KEY_L)k|=BOTTOM_MENU_PREV;
        if(held&KEY_R)k|=BOTTOM_MENU_NEXT;
        if(held&KEY_X)k|=BOTTOM_MENU_FINE;
        nativeBottomMenuInput(k);
        swallowKeys=held&~KEY_TOUCH;buttons=0;stickX=stickY=0;nativeControlsScan(0,0);return;
    }
    /* The button that closed the options menu must not also reach the game. */
    if(swallowKeys){swallowKeys&=held;if(swallowKeys){held=0;pos.dx=pos.dy=0;cstick.dx=cstick.dy=0;}}
    nativeControlsScan(cstick.dx,cstick.dy);
    buttons=0;
    if(held&KEY_A)buttons|=0x8000;
    if(held&KEY_B)buttons|=0x4000;
    if(held&(KEY_ZL|KEY_ZR))buttons|=0x0010;
    if(held&KEY_START)buttons|=0x1000;
    if(held&KEY_DUP)buttons|=0x0820;
    if(held&KEY_DDOWN)buttons|=0x0400;
    if(held&KEY_DLEFT)buttons|=0x0200;
    if(held&KEY_DRIGHT)buttons|=0x0100;
    if(held&(KEY_L|KEY_R))buttons|=0x2000;
    if((held&(KEY_X|KEY_Y))||native_cstick_jump)buttons|=0x0008;
    nativeStickFromCirclePad(pos.dx,pos.dy,&stickX,&stickY);
}
/* Samples handed to the DSP that it has not played yet. */
static uint32_t audioQueued(void) {
    uint32_t queued=0;
    for(unsigned i=0;i<6;i++){
        if(wave[i].status==NDSP_WBUF_QUEUED)queued+=wave[i].nsamples;
        else if(wave[i].status==NDSP_WBUF_PLAYING){
            uint32_t played=ndspChnGetSamplePos(0);
            if(played<wave[i].nsamples)queued+=wave[i].nsamples-played;
        }
    }
    return queued;
}
volatile uint32_t native_test_fixed_audio_pace;
int32_t portAudioPaceSamples(int32_t high,int32_t low,int32_t rate) {
    static NativeAudioPace pace;
    if(!audioReady||rate<=0||native_test_fixed_audio_pace)return 0;
    return nativeAudioPace(&pace,audioQueued(),rate);
}
void portAudioSubmitFrame(const void* samples,int count) {
    if(count<=0 || count>AUDIO_BUFFER_SAMPLES)abort();
    {
        extern void robertTauntMix(int16_t*, int);
        extern void extraFgmMix(int16_t*, int);
        robertTauntMix((int16_t*)samples, count);
        extraFgmMix((int16_t*)samples, count);
    }
    if(ssb_test_capture_audio && audioCaptureBytes<32000*4*75) {
        if(!audioCapture){
            audioCapture=fopen(SSB_DATA_DIR "/audio-test.wav","wb+");
            if(audioCapture){setvbuf(audioCapture,NULL,_IOFBF,65536);uint8_t header[44]={0};fwrite(header,1,44,audioCapture);}
        }
        if(audioCapture)audioCaptureBytes+=fwrite(samples,1,count*4,audioCapture);
    }
    if(!audioReady)return;
    if(ssb_test_capture_audio&&ssb_frame_count>=900&&!dspCapture.data_vaddr){
        dspCapture.nsamples=160*4096;
        dspCapture.data_vaddr=linearAlloc(dspCapture.nsamples*4);
        if(dspCapture.data_vaddr){
            memset((void*)dspCapture.data_vaddr,0,dspCapture.nsamples*4);
            ndspSetCapture(&dspCapture);ndspSetCallback(captureDspCallback,NULL);
        }
    }
    ndspWaveBuf* w=&wave[waveNext];
    if(w->status!=NDSP_WBUF_DONE && w->status!=NDSP_WBUF_FREE){audioDrops++;return;}
    if(audioStarted&&!audioQueued())audioUnderruns++;
    audioStarted=true;
    memcpy((void*)w->data_vaddr,samples,count*4);
    DSP_FlushDataCache(w->data_vaddr,count*4);
    w->nsamples=count;ndspChnWaveBufAdd(0,w);
    waveNext=(waveNext+1)%6;
}
static Thread ndspOwner;
Thread __real_threadCreate(ThreadFunc entrypoint,void* arg,size_t stack_size,int prio,int core_id,bool detached);
Thread __wrap_threadCreate(ThreadFunc entrypoint,void* arg,size_t stack_size,int prio,int core_id,bool detached) {
    Thread thread=__real_threadCreate(entrypoint,arg,stack_size,prio,core_id,detached);
    /* libctru starts the NDSP thread with a 4 KiB stack at priority 0x18. */
    if(thread&&stack_size==4096&&prio==0x18)ndspOwner=thread;
    return thread;
}
static int ndspStarted;
static double oldSoundMs,oldTickMs;
/* One line per ten seconds for whoever tests on a real old 3DS. */
static void reportOld3DS(void) {
    extern uint64_t native_draw_ticks;extern unsigned native_second_core_time;
    static uint64_t drawn;
    static uint64_t since;static uint32_t frames,lists;static unsigned skipped;
    uint64_t now=svcGetSystemTick();
    if(!since){since=now;frames=ssb_frame_count;lists=ssb_display_lists;skipped=oldSkippedTotal;drawn=native_draw_ticks;oldSoundMs=oldTickMs=0;return;}
    double seconds=(double)(now-since)/SYSCLOCK_ARM11;
    if(seconds<10)return;
    static bool begun;
    FILE* f=fopen(SSB_DATA_DIR "/old3ds-speed.txt",begun?"a":"w");
    if(f){
        struct mallinfo m=mallinfo();
        extern u32 __ctru_heap_size;
        if(!begun)fprintf(f,"build 2, memory %u KB heap, drawing on second core: %s (it takes %u%% of the main one's time)\n",(unsigned)(__ctru_heap_size/1024),native_render_async?"yes":"no",native_second_core_time);
        fprintf(f,"scene %u stage %u: game %.1f fps, drawn %.1f fps, heap used %u KB, graphics free %u KB, sound gaps %lu, ms per picture %.1f, per game frame %.1f of which sound %.1f\n",
            native_perf_game.scene,native_perf_game.stage,(ssb_frame_count-frames)/seconds,
            ((ssb_display_lists-lists)-(oldSkippedTotal-skipped))/seconds,(unsigned)(m.uordblks/1024),(unsigned)(linearSpaceFree()/1024),(unsigned long)audioUnderruns,
            (native_draw_ticks-drawn)*1000.0/SYSCLOCK_ARM11/(((ssb_display_lists-lists)-(oldSkippedTotal-skipped))?((ssb_display_lists-lists)-(oldSkippedTotal-skipped)):1),
            oldTickMs/((ssb_frame_count-frames)?(ssb_frame_count-frames):1),oldSoundMs/((ssb_frame_count-frames)?(ssb_frame_count-frames):1));
        fclose(f);begun=true;
    }
    since=svcGetSystemTick();frames=ssb_frame_count;lists=ssb_display_lists;skipped=oldSkippedTotal;drawn=native_draw_ticks;oldSoundMs=oldTickMs=0;
}
/* Old 3DS: when a match falls behind the clock, run up to three game frames
 * without drawing them, so it loses smoothness before it loses speed. */
int native_skip_draw;
extern int native_loop_paced;
static int oldLate;
static unsigned oldSkipped;
static void paceOld3DS(void) {
    static uint64_t due;static unsigned run;
    native_skip_draw=oldLate=0;
    if(!native_low_memory)return;
    const uint64_t period=(uint64_t)(SYSCLOCK_ARM11/59.83);
    uint64_t now=svcGetSystemTick();
    due+=period;
    /* Menus skip less: their cursors need more pictures than their clock needs help. */
    const unsigned most=native_perf_game.in_match?3:2;
    if(now>due+30*period||due>now+4*period){due=now;run=0;return;}
    if(now<=due+period/2){run=0;return;}
    oldLate=1;
    if(run<most){run++;oldSkipped++;oldSkippedTotal++;native_skip_draw=1;}
    else {run=0;if(now>due+4*period)due=now-4*period;}
}
static void stopAudio(void) {
    if(!ndspStarted)return;
    ndspSetCapture(NULL);ndspSetCallback(NULL,NULL);
    ndspChnWaveBufClear(0);
    /* Joining the NDSP thread from itself would hang. */
    if(!(ndspOwner&&threadGetCurrent()==ndspOwner))ndspExit();
    ndspStarted=0;audioReady=0;
}
static void initAudio(void) {
    Result rc=ndspInit();
    port_log("ndspInit=%08lx\n",(unsigned long)rc);
    if(R_FAILED(rc))return;
    ndspStarted=1;
    pcm=linearAlloc(6*AUDIO_BUFFER_SAMPLES*4);
    if(!pcm){stopAudio();return;}
    ndspSetOutputMode(NDSP_OUTPUT_STEREO);
    ndspChnSetInterp(0,NDSP_INTERP_POLYPHASE);
    ndspChnSetRate(0,32000);
    ndspChnSetFormat(0,NDSP_FORMAT_STEREO_PCM16);
    float mix[12]={1,1};ndspChnSetMix(0,mix);
    for(unsigned i=0;i<6;i++)wave[i].data_vaddr=pcm+i*AUDIO_BUFFER_SAMPLES*2;
    audioReady=true;
}
/* abort() and exit() reach __libctru_exit without the main-loop shutdown.
 * libctru then unmaps the heap while the NDSP, render and save threads are
 * still running on stacks allocated from that heap. The next stack push
 * faults, which is the classic-mode dump: NDSP thread, unreadable stack. */
void __libctru_exit(int rc) {
    u32 addr=0;
    int live=0;
    extern u32 __ctru_heap,__ctru_linear_heap,__ctru_heap_size,__ctru_linear_heap_size;
    extern void (*__system_retAddr)(void);
    extern void __sync_fini(void);
    extern void envDestroyHandles(void);
    (void)rc;
#ifdef SSB_GRAPHICS
    if(nativeRenderIsCurrent())live=1;
    else nativeRenderStop();
#endif
    if(nativeIoExit()!=0)live=1;
    if(ndspStarted){
        int ndspSelf=ndspOwner&&threadGetCurrent()==ndspOwner;
        stopAudio();
        if(ndspSelf)live=1;
    }
    if(!live){
        if(__ctru_linear_heap_size)svcControlMemory(&addr,__ctru_linear_heap,0,__ctru_linear_heap_size,MEMOP_FREE,0);
        if(__ctru_heap_size)svcControlMemory(&addr,__ctru_heap,0,__ctru_heap_size,MEMOP_FREE,0);
    }
    envDestroyHandles();
    __sync_fini();
    if(__system_retAddr)__system_retAddr();
    svcExitProcess();
}
#define SAVE_BUFFER_BYTES 262144
static uint8_t saveBytes[SAVE_BUFFER_BYTES];
static bool saveLoaded;
static void loadSave(void) {
    if(saveLoaded)return;
    const char* paths[]={SSB_DATA_DIR "/save.bin",SSB_DATA_DIR "/save.bak",SSB_DATA_DIR "/initial-save.bin","romfs:/initial-save.bin",SSB_DATA_DIR "/data/initial-save.bin"};
    bool loaded=false;
    for(unsigned i=0;i<sizeof(paths)/sizeof(*paths)&&!loaded;i++){
        FILE* f=fopen(paths[i],"rb");if(!f)continue;
        loaded=fread(saveBytes,1,sizeof(saveBytes),f)==sizeof(saveBytes)&&fgetc(f)==EOF;
        fclose(f);
        if(loaded)port_log("SAVE loaded %s\n",paths[i]);
    }
    if(!loaded)memset(saveBytes,0,sizeof(saveBytes));
    saveLoaded=true;
}
int port_save_read(uintptr_t offset,void* dst,size_t size) {
    loadSave();if(offset>sizeof(saveBytes)||size>sizeof(saveBytes)-offset)return -1;
    memcpy(dst,saveBytes+offset,size);return 0;
}
static void writeSave(const void* data){
    FILE* f=fopen(SSB_DATA_DIR "/save.tmp","wb");if(!f)goto failed;
    bool ok=fwrite(data,1,sizeof(saveBytes),f)==sizeof(saveBytes);
    if(fflush(f))ok=false;if(fclose(f))ok=false;
    if(!ok)goto failed;
    /* FAT rename does not necessarily replace an existing destination.
     * Keep a recoverable previous copy across interruption or a failed rename.
     * Decide from the files themselves: the FS error codes behind errno differ
     * between consoles and emulators (a missing file is not always ENOENT). */
    const char* current=SSB_DATA_DIR "/save.bin";
    const char* backup=SSB_DATA_DIR "/save.bak";
    struct stat st;
    if(stat(backup,&st)==0&&remove(backup)!=0)goto failed;
    bool hadPrevious=stat(current,&st)==0;
    if(hadPrevious&&rename(current,backup)!=0)goto failed;
    if(rename(SSB_DATA_DIR "/save.tmp",current)!=0){
        if(hadPrevious)rename(backup,current);
        goto failed;
    }
    port_log("SAVE written\n");
    return;
failed: port_log("SAVE write failed errno=%d\n",errno);__atomic_fetch_add(&native_perf_error,1,__ATOMIC_RELAXED);
}
int port_save_write(uintptr_t offset,const void* src,size_t size){
    loadSave();if(offset>sizeof(saveBytes)||size>sizeof(saveBytes)-offset)return -1;
    if(!memcmp(saveBytes+offset,src,size))return 0;
    memcpy(saveBytes+offset,src,size);
    return nativeIoSubmit(writeSave,saveBytes,sizeof(saveBytes),2);
}
int main(void) {
    /* Diagnostic binaries wait for the harness to finish setting startup
     * options. The installable build starts immediately without a debugger. */
    while(!ssb_test_boot_gate)svcSleepThread(1000000);
    gfxInitDefault();
    Result rc=romfsInit();
    mkdir("sdmc:/3ds",0777);mkdir(SSB_DATA_DIR,0777);
    osSetSpeedupEnable(true);
    if(updateRun()){gfxExit();return 0;}         /* its new version starts instead */
    if(romSetupRun(SSB_DATA_DIR "/data")){romfsExit();gfxExit();return 0;}
    nativeDisplayLoad();
    nativeControlsLoad();
    nativeSpinnerLoad();
    if(nativeIoInit())native_perf_error++;
    logFile=fopen(SSB_DATA_DIR "/game.log","w");
#ifdef SSB_BENCH
    if(logFile)setvbuf(logFile,NULL,_IONBF,0); /* Keep the log complete if a test run hangs. */
#else
    if(logFile)setvbuf(logFile,NULL,_IOFBF,65536);
#endif
    nativeBottomInit();
    port_log("Native ARM11 startup, romfs=%08lx\n",(unsigned long)rc);
    extern u32 __ctru_heap_size,__ctru_linear_heap_size;
    port_log("MEMORY heap=%u linear=%u linear_free=%u\n",__ctru_heap_size,__ctru_linear_heap_size,linearSpaceFree());
    if(R_FAILED(rc)&&!nativeDataAvailable())return 2;
    osSetSpeedupEnable(true);initAudio();loadTestInputs();
#ifdef SSB_BENCH
    {
        /* scene stage fkind frames slider: -1 keeps a default. */
        long scene=-1,stage=-1,fkind=-1,frames=0,fixedAudio=0,syncRender=0,capture=0;float slider=-1;
        FILE* f=fopen(SSB_DATA_DIR "/bench.txt","r");
        if(f){fscanf(f,"%ld %ld %ld %ld %f %ld %ld %ld",&scene,&stage,&fkind,&frames,&slider,&fixedAudio,&syncRender,&capture);fclose(f);}
        /* bench-env.txt: NAME=VALUE lines forwarded to the port's SSB64_* debug switches. */
        FILE* e=fopen(SSB_DATA_DIR "/bench-env.txt","r");
        if(e){
            char line[256];
            while(fgets(line,sizeof(line),e)){
                line[strcspn(line,"\r\n")]=0;
                char* eq=strchr(line,'=');
                if(!eq)continue;
                *eq=0;setenv(line,eq+1,1);
                port_log("BENCH env %s=%s\n",line,eq+1);
                if(!strcmp(line,"SSB64_CAPTURE_AUDIO"))ssb_test_capture_audio=1;
            }
            fclose(e);
        }
        {
            const char *cs = getenv("SSB64_CSTICK");
            if (cs && *cs) {
                int x = 0, y = 0;
                sscanf(cs, "%d,%d", &x, &y);
                native_test_cstick_active = 1;
                native_test_cstick_x = x;
                native_test_cstick_y = y;
                if(getenv("SSB64_CSTICK_MODE"))native_cstick_mode=(unsigned)atoi(getenv("SSB64_CSTICK_MODE"))%CSTICK_MODE_COUNT;
            }
        }
        native_test_fixed_audio_pace=fixedAudio;
        extern volatile uint32_t native_test_sync_render;native_test_sync_render=syncRender;
        extern volatile uint32_t native_test_no_capture;native_test_no_capture=!capture;
        if(scene>=0)ssb_test_start_scene=scene;
        if(stage>=0)ssb_test_single_stage=stage;
        if(fkind>=0){char v[12];snprintf(v,sizeof(v),"%ld",fkind);setenv("SSB64_SPGAME_FKIND",v,1);}
        if(frames>0)ssb_test_frame_limit=frames;
        extern volatile float native_test_slider;
        if(slider>=0)native_test_slider=slider;
        port_log("BENCH scene=%ld stage=%ld fkind=%ld frames=%ld slider=%.2f\n",scene,stage,fkind,frames,slider);
    }
#endif
#ifdef SSB_RELEASE
    /* A persistent bottom-screen warning appears if DSP initialization failed. */
#endif
    if(ssb_test_single_stage>=0&&ssb_test_single_stage<18){
        char stage[12];snprintf(stage,sizeof(stage),"%ld",(long)ssb_test_single_stage);
        int envResult=setenv("SSB64_SPGAME_STAGE",stage,1);
        port_log("TEST_STAGE requested=%ld setenv=%d\n",(long)ssb_test_single_stage,envResult);
    }
    if(ssb_test_start_scene>=0&&ssb_test_start_scene<=61){
        char scene[12];snprintf(scene,sizeof(scene),"%ld",(long)ssb_test_start_scene);
        setenv("SSB64_START_SCENE",scene,1);
    }
    portMenuLoadOptions(SSB_DATA_DIR);
    {
        extern void port_classic_coop_latch(void);
        port_classic_coop_latch();
    }
    nativePerfInit();aptHook(&performanceAptHook,performanceAptEvent,NULL);
    ssb_game_init();
    uint64_t frameWindow=svcGetSystemTick(),frameWork=0;
    fpsWindow=frameWindow;fpsDisplayLists=ssb_display_lists;
    while(aptMainLoop()) {
        paceOld3DS();
        scanInput();
        unsigned previousLists=ssb_display_lists;
        native_perf_render.audio_ms=0;
        native_perf_render.render_total_ms=0;
        native_asset_reads=native_asset_hits=native_asset_bytes=0;
        uint64_t startTick=svcGetSystemTick();native_render_tick_start=startTick;ssb_game_tick();
        uint64_t endTick=svcGetSystemTick();
        updateFps(endTick);
        if(native_low_memory){oldSoundMs+=native_perf_render.audio_ms;oldTickMs+=(endTick-startTick)*1000.0/SYSCLOCK_ARM11;reportOld3DS();}
        nativeBottomFrame(native_fps_tenths,audioReady);
        endTick=svcGetSystemTick();frameWork+=endTick-startTick;
        nativePerfTick(endTick,endTick-startTick,ssb_display_lists,audioDrops);
        if(ssb_frame_count%60==0){

            port_stats("TICK frame=%lu dl=%lu audio_drops=%lu audio_underruns=%lu audio_queued=%lu\n",ssb_frame_count,ssb_display_lists,
                audioDrops,audioUnderruns,(unsigned long)(audioReady?audioQueued():0));
            uint64_t now=svcGetSystemTick();
            port_stats("PACE frame=%u fps=%.2f tick_ms=%.3f\n",ssb_frame_count,
                60.0*SYSCLOCK_ARM11/(now-frameWindow),1000.0*frameWork/(60.0*SYSCLOCK_ARM11));
            port_stats("THREAD frame=%u submit_ms=%.3f render_ms=%.3f main_wait_ms=%.3f\n",ssb_frame_count,
                native_render_submit_ticks*1000.0/SYSCLOCK_ARM11/60,native_render_work_ticks*1000.0/SYSCLOCK_ARM11/60,native_render_block_ticks*1000.0/SYSCLOCK_ARM11/60);
            native_render_submit_ticks=native_render_work_ticks=native_render_block_ticks=0;
#ifdef SSB_BENCH
            {extern uint64_t native_evict_ticks[3];double e=1000.0/SYSCLOCK_ARM11/60;
             port_stats("EVICTS frame=%u cache=%.3f tracker=%.3f textures=%.3f\n",ssb_frame_count,native_evict_ticks[0]*e,native_evict_ticks[1]*e,native_evict_ticks[2]*e);
             memset(native_evict_ticks,0,sizeof(native_evict_ticks));}
            {extern uint64_t native_load_ticks[4];double e=1000.0/SYSCLOCK_ARM11/60;
             port_stats("LOADS frame=%u force_load=%.3f byteswap=%.3f halfswap_register=%.3f\n",ssb_frame_count,native_load_ticks[0]*e,native_load_ticks[1]*e,native_load_ticks[2]*e);
             memset(native_load_ticks,0,sizeof(native_load_ticks));}
            {extern uint64_t native_anim_ticks[2];double e=1000.0/SYSCLOCK_ARM11/60;
             port_stats("ANIMFIX frame=%u stream_unhalfswap=%.3f interp_visit=%.3f\n",ssb_frame_count,native_anim_ticks[0]*e,native_anim_ticks[1]*e);
             memset(native_anim_ticks,0,sizeof(native_anim_ticks));}
#endif
            if(native_low_memory)port_stats("OLD3DS frame=%u skipped=%u sample_reads=%u sample_hits=%u sample_ms=%.3f\n",ssb_frame_count,
                oldSkipped,native_sample_reads,native_sample_hits,native_sample_ticks*1000.0/SYSCLOCK_ARM11/60);
            oldSkipped=native_sample_reads=native_sample_hits=0;native_sample_ticks=0;
            {extern uint64_t native_thread_ticks[10];double t=1000.0/46875000.0/60;
             port_stats("THREADS frame=%u game=%.3f scheduler=%.3f audio=%.3f controller=%.3f debug=%.3f\n",ssb_frame_count,
                native_thread_ticks[5]*t,native_thread_ticks[3]*t,native_thread_ticks[4]*t,native_thread_ticks[6]*t,native_thread_ticks[8]*t);
             memset(native_thread_ticks,0,sizeof(native_thread_ticks));}
            {extern uint64_t native_prof_ticks[8];double k=1000.0/SYSCLOCK_ARM11/60;
             port_stats("STAGES frame=%u vertex=%.3f flush=%.3f texture=%.3f end=%.3f matrix=%.3f\n",ssb_frame_count,
                native_prof_ticks[0]*k,native_prof_ticks[2]*k,native_prof_ticks[3]*k,native_prof_ticks[5]*k,native_prof_ticks[4]*k);
             memset(native_prof_ticks,0,sizeof(native_prof_ticks));}
            {extern unsigned native_fix_calls,native_fix_hits,native_fix_outside,native_fix_invalidations;
             port_stats("FIX frame=%u calls=%u hits=%u outside=%u invalidations=%u\n",ssb_frame_count,native_fix_calls,native_fix_hits,native_fix_outside,native_fix_invalidations);
             native_fix_calls=native_fix_hits=native_fix_outside=native_fix_invalidations=0;}
            port_stats("DETAIL frame=%u scene=%u wait_ms=%.3f replay_ms=%.3f render_ms=%.3f audio_ms=%.3f draws=%u binds=%u fog=%u cmd=%u\n",
                ssb_frame_count,native_perf_game.scene,native_perf_render.wait_ms,native_perf_render.replay_ms,
                native_perf_render.render_total_ms,native_perf_render.audio_ms,native_perf_render.draw_calls,
                native_perf_render.texture_binds,native_perf_render.fog_uploads,native_perf_render.command_bytes);
            frameWindow=now;frameWork=0;
            if(ssb_test_metrics&&ssb_frame_count%600==0){
                struct mallinfo memory=mallinfo();
                port_stats("MEMORY frame=%u allocated=%u free_blocks=%u arena=%u linear_free=%u\n",
                    ssb_frame_count,memory.uordblks,memory.fordblks,memory.arena,linearSpaceFree());
            }
            if(logFile)fflush(logFile);
        }
        if(ssb_test_frame_limit && ssb_frame_count>=ssb_test_frame_limit)break;
#ifdef SSB_GRAPHICS
        /* With the render thread, one tick per vblank: wait unless a vblank
         * already passed during this tick, so a late tick costs that tick's
         * overrun rather than a whole extra frame. Otherwise frame submission
         * itself waited for vblank (C3D_FRAME_SYNCDRAW). */
        if(oldLate){}
        else if(native_loop_paced)gspWaitForEvent(GSPGPU_EVENT_VBlank0,false);
        else if(ssb_display_lists==previousLists)gspWaitForVBlank();
#else
        gspWaitForVBlank();
#endif
    }
    if(aptShouldClose())markAppClosing();
    if(native_bottom_menu_open){
        native_bottom_menu_open=0;
        if(!sAppClosing)portMenuClose();
    }
    if(!sAppClosing){
        portMenuSaveOptions();
        nativeSpinnerSave();
        nativePerfFinish("app_exit");
    }
    nativeIoExit();aptUnhook(&performanceAptHook);nativeBottomExit();
    if(audioCapture && !sAppClosing){
        uint32_t header[]={0x46464952,audioCaptureBytes+36,0x45564157,0x20746d66,16,
            0x00020001,32000,128000,0x00100004,0x61746164,audioCaptureBytes};
        fseek(audioCapture,0,SEEK_SET);fwrite(header,1,sizeof(header),audioCapture);fclose(audioCapture);
    }
    if(ndspStarted){
        if(!sAppClosing)
            port_stats("DSP frames=%u dropped_frames=%u captured_samples=%u\n",ndspGetFrameCount(),ndspGetDroppedFrames(),dspCaptureDone?dspCapture.nsamples:dspCapture.offset);
        stopAudio();linearFree(pcm);
    }
    if(dspCapture.data_vaddr){
        if(!sAppClosing){
            uint32_t bytes=(dspCaptureDone?dspCapture.nsamples:dspCapture.offset)*4;
            uint32_t rate=(uint32_t)NDSP_SAMPLE_RATE;
            uint32_t header[]={0x46464952,bytes+36,0x45564157,0x20746d66,16,0x00020001,rate,rate*4,0x00100004,0x61746164,bytes};
            FILE* f=fopen(SSB_DATA_DIR "/audio-dsp-test.wav","wb");
            if(f){fwrite(header,1,sizeof(header),f);fwrite(dspCapture.data_vaddr,1,bytes,f);fclose(f);}
        }
        linearFree((void*)dspCapture.data_vaddr);
    }
    #ifdef SSB_GRAPHICS
    extern void nativeRenderShutdown(void);
    nativeRenderStop();
    nativeRenderShutdown();
    #endif
    /* Pack reads are finished; shutdown only frees CPU memory when the
     * resident copy is in use. Skip the romfs fclose path on HOME close. */
    if(!sAppClosing)nativeAssetsShutdown();
    if(!sAppClosing)port_stats("EXIT frames=%lu dl=%lu\n",ssb_frame_count,ssb_display_lists);
    if(logFile){
        if(!sAppClosing)fclose(logFile);
        logFile=NULL;
    }
    if(!sAppClosing)romfsExit();
    gfxExit();
    return 0;
}

/* Saves the first bad fighter of a session next to the save data: fighter-report.txt and the raw structure. */
void port_fighter_report(const char* text,const void* data,unsigned size) {
    static int done;
    if(done) return;
    done=1;
    FILE* file=fopen(SSB_DATA_DIR "/fighter-report.txt","w");
    if(file) {fputs(text,file);fclose(file);}
    file=fopen(SSB_DATA_DIR "/fighter-report.bin","wb");
    if(file) {fwrite(data,1,size,file);fclose(file);}
}
