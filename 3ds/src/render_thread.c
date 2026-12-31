#include <3ds.h>
#include <stdint.h>
#include <stdlib.h>
#include "native_render_thread.h"
#include "native_old3ds.h"
extern void nativeRenderDisplayList(void*);
extern void port_log(const char*,...);
/* On the New 3DS the display list is translated on the third CPU core, as
 * the N64's RCP drew while its CPU went on. The main thread keeps the
 * original order of events: the scheduler's "task done" still arrives on
 * the next simulated vblank, and nothing but the scheduler, audio and
 * controller threads runs until the frame is translated (game_host.c), so
 * the game never changes memory the renderer is reading. Every renderer
 * entry point the game uses waits for the translation first.
 *
 * A frame has two stages. Translation reads game memory (display list,
 * vertices, textures, asset fixups). After it, the renderer replays its own
 * queued draws for each eye and submits them to the GPU; the game may run
 * during that stage. All citro3d calls happen on the render thread while it
 * exists, so the next frame, photo capture and HOME suspend wait for both. */
static Thread renderThread;
static LightEvent renderGo,renderDone;
static void* volatile renderPending;
static volatile int renderBusy,renderTranslating,renderStop;
static uint64_t submittedTick;
int native_render_async;
uint64_t native_draw_ticks;     /* total time spent drawing, for the tester's log */
#ifdef SSB_BENCH
volatile uint32_t native_test_sync_render;
#endif
uint64_t native_render_block_ticks,native_render_tick_start,native_render_submit_ticks,native_render_work_ticks;
static void renderMain(void* unused) {
    for(;;){
        LightEvent_Wait(&renderGo);
        if(renderStop)return;
        uint64_t start=svcGetSystemTick();
        nativeRenderDisplayList(renderPending);
        start=svcGetSystemTick()-start;
        native_render_work_ticks+=start;native_draw_ticks+=start;
        __atomic_store_n(&renderTranslating,0,__ATOMIC_RELEASE);
        __atomic_store_n(&renderBusy,0,__ATOMIC_RELEASE);
        LightEvent_Signal(&renderDone);
    }
}
/* Called by the renderer once the frame no longer reads game memory. */
void nativeRenderTranslated(void) {
    if(!renderThread||threadGetCurrent()!=renderThread)return;
    __atomic_store_n(&renderTranslating,0,__ATOMIC_RELEASE);
    LightEvent_Signal(&renderDone);
}
static void waitFor(volatile int* flag) {
    if(!renderThread||threadGetCurrent()==renderThread)return;
    if(!__atomic_load_n(flag,__ATOMIC_ACQUIRE))return;
    uint64_t start=svcGetSystemTick();
    while(__atomic_load_n(flag,__ATOMIC_ACQUIRE))LightEvent_Wait(&renderDone);
    native_render_block_ticks+=svcGetSystemTick()-start;
}
void nativeRenderWait(void) {waitFor(&renderTranslating);}
void nativeRenderIdle(void) {waitFor(&renderBusy);}
/* How much slower the second core runs our code than the main one, in percent
 * (100 = as fast). The system keeps a share of it, and how much depends on
 * the console, so measure: arithmetic and reads, long enough to meet the
 * scheduler's time slices. */
unsigned native_second_core_time;
int native_loop_paced;          /* main loop paces frames by itself, C3D_FrameBegin does not wait */
static uint32_t probeData[4096];
static uint64_t probeTime;
static volatile uint32_t probeSink;
static void probe(void* unused) {
    uint64_t start=svcGetSystemTick();uint32_t sum=1;
    for(unsigned round=0;round<1000;round++)
        for(unsigned i=0;i<4096;i+=2)sum=sum*33+probeData[(i*5)&4095]+(sum>>7);
    probeSink=sum;probeTime=svcGetSystemTick()-start;
}
static int secondCoreHelps(int core,s32 priority) {
    probe(NULL);
    uint64_t here=probeTime;
    Thread t=threadCreate(probe,NULL,4096,priority,core,false);
    if(!t)return 0;
    threadJoin(t,U64_MAX);threadFree(t);
    native_second_core_time=(unsigned)(probeTime*100/(here?here:1));
    port_log("CORES main %u us, second %u us\n",(unsigned)(here*1000000/SYSCLOCK_ARM11),(unsigned)(probeTime*1000000/SYSCLOCK_ARM11));
    /* Drawing there lets sound and submission overlap it, which is worth about a third. */
    return native_second_core_time<140;
}
static void renderStart(void) {
    static int tried;
    if(tried)return;
    tried=1;
    native_loop_paced=native_low_memory;
    bool isNew=false;APT_CheckNew3DS(&isNew);
#ifdef SSB_BENCH
    if(native_test_sync_render)return;
#endif
    /* An old 3DS lends games part of the system's core; without it everything
     * runs on the main one. */
    int core=2;
    if(!isNew||native_low_memory){
        core=1;
        if(R_FAILED(APT_SetAppCpuTimeLimit(80))&&R_FAILED(APT_SetAppCpuTimeLimit(30)))return;
    }
    if(core==1){
        s32 mine=0x30;svcGetThreadPriority(&mine,CUR_THREAD_HANDLE);
#ifdef SSB_BENCH
        const char* force=getenv("SSB64_DRAW_CORE");
        if(force?atoi(force)==0:!secondCoreHelps(core,mine))
#else
        if(!secondCoreHelps(core,mine))
#endif
        {port_log("RENDER on the main core: the second one takes %u%% of its time\n",native_second_core_time);return;}
    }
    LightEvent_Init(&renderGo,RESET_ONESHOT);LightEvent_Init(&renderDone,RESET_ONESHOT);
    s32 priority=0x30;svcGetThreadPriority(&priority,CUR_THREAD_HANDLE);
    renderThread=threadCreate(renderMain,NULL,256*1024,priority,core,false);
    native_render_async=renderThread!=NULL;
    native_loop_paced|=native_render_async;
    port_log("RENDER thread on core %d: %s\n",core,renderThread?"yes":"unavailable, rendering on the main thread");
}
/* HOME Menu, POWER menu and sleep: citro3d's own APT hook drains and clears
 * the GPU queue on suspend, which must not happen while this thread is still
 * submitting a frame (melee-3ds issue #5). Hooks run newest first, so this
 * one is registered after the first frame, once C3D_Init has added its own. */
static aptHookCookie renderAptHook;
static int renderHooked;
static void renderAptEvent(APT_HookType hook,void* unused) {
    if(hook==APTHOOK_ONSUSPEND||hook==APTHOOK_ONSLEEP||hook==APTHOOK_ONEXIT)nativeRenderIdle();
}
void native_submit_display_list(void* dl) {
    static int frames;
    extern int native_skip_draw;
    if(native_skip_draw){submittedTick=native_render_tick_start;return;}
    renderStart();
    if(!renderThread){
        uint64_t start=svcGetSystemTick();
        nativeRenderDisplayList(dl);
        start=svcGetSystemTick()-start;
        native_render_work_ticks+=start;native_draw_ticks+=start;
        submittedTick=native_render_tick_start;
        return;
    }
    nativeRenderIdle();
    if(frames++==1){aptHook(&renderAptHook,renderAptEvent,NULL);renderHooked=1;}
    native_render_submit_ticks+=svcGetSystemTick()-native_render_tick_start;
    submittedTick=native_render_tick_start;
    renderPending=dl;
    __atomic_store_n(&renderTranslating,1,__ATOMIC_RELEASE);
    __atomic_store_n(&renderBusy,1,__ATOMIC_RELEASE);
    LightEvent_Signal(&renderGo);
}
int nativeRenderIsCurrent(void) {return renderThread&&threadGetCurrent()==renderThread;}
void nativeRenderStop(void) {
    if(!renderThread)return;
    /* The render thread can abort. Joining itself would hang before process exit. */
    if(threadGetCurrent()==renderThread)return;
    nativeRenderIdle();
    if(renderHooked){aptUnhook(&renderAptHook);renderHooked=0;}
    renderStop=1;LightEvent_Signal(&renderGo);
    threadJoin(renderThread,U64_MAX);threadFree(renderThread);renderThread=NULL;
}
/* Renderer stage timing for bench builds (tools/prepare_render.py profile). */
uint64_t native_prof_ticks[8];
unsigned long long nativeProfTick(void) {return svcGetSystemTick();}
void nativeProfAdd(unsigned id,unsigned long long ticks) {if(id<8)native_prof_ticks[id]+=ticks;}
/* Time from one display list command to the next, charged to the first. */
void nativeProfOpcode(unsigned opcode) {
    static uint64_t since,spent[257];static uint32_t count[257],frames;static unsigned last=256;
    uint64_t now=svcGetSystemTick();
    if(last<256){spent[last]+=now-since;count[last]++;}
    last=opcode;
    if(opcode==256&&++frames%120==0){
        for(unsigned i=0;i<256;i++)if(count[i])port_log("OPCODE frames=%u op=%02x n=%u us=%u each=%u ticks\n",frames,i,count[i]/120,(unsigned)(spent[i]/268/120),(unsigned)(spent[i]/count[i]));
        for(unsigned i=0;i<256;i++)spent[i]=0,count[i]=0;
    }
    since=svcGetSystemTick();
}
/* The audio thread synthesizes once per tic. With a render thread, let it
 * wait (yield) until this tic's frame has been handed over, so synthesis
 * runs while that frame is drawn. The service loop resumes every thread
 * several rounds per tic and the frame is usually ready in the second; after
 * three rounds without one (loading, lag) synthesis runs anyway. */
extern void port_coroutine_yield(void);
void portAudioBeforeSynthesis(void) {
    if(!renderThread)return;
    for(unsigned round=0;round<3&&submittedTick!=native_render_tick_start;round++)port_coroutine_yield();
}
