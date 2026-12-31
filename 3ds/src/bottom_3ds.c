#include <3ds.h>
#include <citro3d.h>
#include <string.h>
#include <stdio.h>
#include "native_bottom.h"
#include "native_display.h"
#include "native_perf.h"
#include "native_controls.h"
#include "native_prompts.h"
#include "port_menu_bridge.h"
#include "native_data.h"
#include "native_spinner.h"
#include "native_old3ds.h"
extern void port_log(const char*,...);
extern volatile uint32_t ssb_frame_count;
uint16_t native_bottom_pixels[320*240] __attribute__((aligned(32)));
NativeBottomState native_bottom_observed;
uint32_t native_bottom_redraws,native_bottom_page;
float native_bottom_last_ms;
volatile uint32_t native_test_bottom_disabled;
static NativeBottomState previous;
static uint32_t lastFrame,lastVblank=~0u,lastFps=~0u,lastWide=~0u,lastReports,lastErrors,lastAudio;
static unsigned ready,dirty=1,settingError;
static unsigned vblank(void){
#ifdef SSB_GRAPHICS
    return C3D_FrameCounter(1);
#else
    return ssb_frame_count;
#endif
}
static void present(void){
    void* fb=gfxGetFramebuffer(GFX_BOTTOM,GFX_LEFT,NULL,NULL);
    memcpy(fb,native_bottom_pixels,sizeof(native_bottom_pixels));GSPGPU_FlushDataCache(fb,sizeof(native_bottom_pixels));
    gfxScreenSwapBuffers(GFX_BOTTOM,false);lastVblank=vblank();
}
void nativeBottomInit(void){
    /* gfxInitDefault leaves both LCDs in BGR8. The bottom UI memcpy's RGB565
     * (320*240*2). consoleInit used to switch the format; without it the
     * title's pixels wrap on the 320-wide screen as a garbled twin. Keep the
     * console off so exit does not flush stdout into a dead framebuffer. */
    gfxSetScreenFormat(GFX_BOTTOM, GSP_RGB565_OES);
    gfxSetDoubleBuffering(GFX_BOTTOM, true);
    char artPath[256], promptPath[256];
    if(!nativeDataPath("bottom-ui.bin", artPath, sizeof artPath) || !nativeBottomArtInit(artPath)){port_log("Bottom screen art unavailable\n");return;}
    if(!nativeDataPath("new3ds-prompt.bin", promptPath, sizeof promptPath) || !nativePromptInit(promptPath))port_log("New 3DS prompt art unavailable\n");
    ready=1;
    NativeBottomState s={0};s.scene=1;s.status=~0u;
    nativeBottomDraw(native_bottom_pixels,&s,0,native_widescreen,0,0,0,1);present();
}
volatile uint32_t native_bottom_menu_open;
uint32_t native_bottom_menu_page,native_bottom_menu_scroll,native_bottom_menu_cursor;
static unsigned menuHeld,menuRepeat,dragActive,dragMoved,dragBar,dragStartX,dragStartY,dragStartScroll;
static int menuRows(void){return portMenuRowCount(native_bottom_menu_page);}
static int menuKind(int row){PortMenuRowInfo info;return portMenuRowInfo(native_bottom_menu_page,row,&info)?info.kind:PORT_MENU_ROW_TEXT;}
static int selectable(int row){int k=menuKind(row);return k!=PORT_MENU_ROW_TEXT&&k!=PORT_MENU_ROW_HEADER;}
static void menuScrollTo(int v){
    int max=menuRows()-BOTTOM_MENU_VISIBLE;if(max<0)max=0;
    native_bottom_menu_scroll=v<0?0:v>max?max:v;dirty=1;
}
static void menuFollow(void){
    int c=native_bottom_menu_cursor,top=native_bottom_menu_scroll;
    if(c<=top){int t=c;while(t>0&&!selectable(t-1))t--;menuScrollTo(c-t<BOTTOM_MENU_VISIBLE?t:c);}
    else if(c>=top+BOTTOM_MENU_VISIBLE)menuScrollTo(c-BOTTOM_MENU_VISIBLE+1);
    dirty=1;
}
static void menuPage(int page){
    int n=portMenuPageCount();native_bottom_menu_page=(page%n+n)%n;
    native_bottom_menu_cursor=0;
    for(int r=0;r<menuRows();r++)if(selectable(r)){native_bottom_menu_cursor=r;break;}
    menuScrollTo(0);menuFollow();
}
static void menuMove(int delta){
    int n=menuRows(),r=native_bottom_menu_cursor;
    /* A page of text, such as the credits, or with one row to choose, such as About: move the text. */
    int any=0;for(int i=0;i<n;i++)any+=selectable(i);
    if(any<2){menuScrollTo((int)native_bottom_menu_scroll+delta);dirty=1;return;}
    for(int i=0;i<n;i++){r=(r+delta+n)%n;if(selectable(r)){native_bottom_menu_cursor=r;break;}}
    menuFollow();
}
void nativeBottomMenuToggle(void){
    if(!ready)return;
    if(native_bottom_menu_open){
        native_bottom_menu_open=0;portMenuClose();port_log("OPTIONS closed\n");
    }else{
        if(!portMenuPageCount())return;
        native_bottom_menu_open=1;menuHeld=~0u;menuRepeat=0;
        if(!native_bottom_menu_page&&!native_bottom_menu_cursor)menuPage(0);
        port_log("OPTIONS opened pages=%d\n",portMenuPageCount());
    }
    dragActive=0;dirty=1;
}
void nativeBottomMenuOpenTraining(void){
    if(!ready||native_bottom_menu_open)return;
    nativeBottomMenuToggle();
    int page=portMenuTrainingPage();if(native_bottom_menu_open&&page>=0)menuPage(page);
}
static void menuActivate(int row){
    if(portMenuRowActivate(native_bottom_menu_page,row))nativeBottomMenuToggle();
    dragActive=0;dirty=1;
}
static void menuAdjust(int row,int delta){portMenuRowAdjust(native_bottom_menu_page,row,delta);menuFollow();}
void nativeBottomMenuInput(unsigned held){
    if(!native_bottom_menu_open)return;
    unsigned dirs=held&(BOTTOM_MENU_UP|BOTTOM_MENU_DOWN|BOTTOM_MENU_LEFT|BOTTOM_MENU_RIGHT);
    unsigned down=held&~menuHeld;
    if(menuHeld==~0u)down=0;
    if(down&dirs)menuRepeat=20;
    else if(dirs&&menuHeld!=~0u&&(held&dirs)==(menuHeld&dirs)){if(menuRepeat&&!--menuRepeat){down|=dirs;menuRepeat=4;}}
    menuHeld=held;
    if(down&BOTTOM_MENU_BACK){nativeBottomMenuToggle();return;}
    if(down&BOTTOM_MENU_PREV){menuPage((int)native_bottom_menu_page-1);return;}
    if(down&BOTTOM_MENU_NEXT){menuPage((int)native_bottom_menu_page+1);return;}
    if(down&BOTTOM_MENU_UP){menuMove(-1);return;}
    if(down&BOTTOM_MENU_DOWN){menuMove(1);return;}
    int row=native_bottom_menu_cursor,kind=menuKind(row);
    if(kind==PORT_MENU_ROW_BOOL||kind==PORT_MENU_ROW_COMBO||kind==PORT_MENU_ROW_SLIDER){
        int step=(held&BOTTOM_MENU_FINE)?2:1;
        if(down&BOTTOM_MENU_LEFT)menuAdjust(row,-step);
        else if(down&(BOTTOM_MENU_RIGHT|BOTTOM_MENU_ACTIVATE))menuAdjust(row,step);
    }else if(down&BOTTOM_MENU_ACTIVATE&&(kind==PORT_MENU_ROW_BUTTON||kind==PORT_MENU_ROW_INPUT)){
        menuActivate(row);menuHeld=~0u;
    }
}
static uint64_t spinnerTick;static unsigned spinnerMoves,spinnerNumbers;
void nativeBottomSpinnerOpen(void){if(ready){native_bottom_page=BOTTOM_SPINNER;spinnerTick=0;dirty=1;}}
/* It keeps turning behind the menu; nonzero when its page has something new to show. */
static int spinnerFrame(void){
    if(native_bottom_page!=BOTTOM_SPINNER)return 0;
    uint64_t now=svcGetSystemTick();
    float ticks=spinnerTick?(now-spinnerTick)*(60.0f/SYSCLOCK_ARM11):0;spinnerTick=now;
    int moved=native_spinner.speed!=0;
    return nativeSpinnerStep(ticks)||moved;
}
void nativeBottomTouchMove(unsigned x,unsigned y){
    if(!native_bottom_menu_open){nativeSpinnerTouchMove(x,y);return;}
    if(!dragActive)return;
    (void)x;
    if(dragBar){menuScrollTo(nativeBottomMenuScrollFromBar(y));return;}
    int dy=(int)y-(int)dragStartY;
    if(dy>6||dy<-6)dragMoved=1;
    if(dragMoved)menuScrollTo((int)dragStartScroll-dy/BOTTOM_MENU_ROW_H);
}
void nativeBottomTouchRelease(unsigned x,unsigned y){
    (void)x;(void)y;
    nativeSpinnerTouchRelease();
    if(!native_bottom_menu_open||!dragActive)return;
    dragActive=0;
    if(dragMoved||dragBar)return;
    NativeBottomMenuHit hit;nativeBottomMenuHitTest(dragStartX,dragStartY,&hit);
    if(hit.row>=0&&selectable(hit.row)){native_bottom_menu_cursor=hit.row;dirty=1;}
    switch(hit.zone){
    case BOTTOM_MENU_ZONE_CLOSE:nativeBottomMenuToggle();break;
    case BOTTOM_MENU_ZONE_PREV_PAGE:menuPage((int)native_bottom_menu_page-1);break;
    case BOTTOM_MENU_ZONE_NEXT_PAGE:menuPage((int)native_bottom_menu_page+1);break;
    case BOTTOM_MENU_ZONE_ROW_LEFT:menuAdjust(hit.row,-1);break;
    case BOTTOM_MENU_ZONE_ROW_RIGHT:menuAdjust(hit.row,1);break;
    case BOTTOM_MENU_ZONE_ROW_ACTIVATE:
        if(selectable(hit.row))menuActivate(hit.row);break;
    }
}
void nativeBottomTouch(unsigned x,unsigned y){
    if(!ready)return;
    if(native_bottom_menu_open){
        dragActive=1;dragMoved=0;dragStartX=x;dragStartY=y;dragStartScroll=native_bottom_menu_scroll;
        dragBar=x>=306&&y>=BOTTOM_MENU_VIEW_Y&&y<BOTTOM_MENU_VIEW_Y+BOTTOM_MENU_VIEW_H;
        if(dragBar)menuScrollTo(nativeBottomMenuScrollFromBar(y));
        return;
    }
    if(native_bottom_page==BOTTOM_CONTROLS){
        unsigned option=nativeBottomControlsHit(x,y);
        if(option==BOTTOM_TAP_JUMP||option==BOTTOM_CSTICK){settingError=nativeControlsToggle(option==BOTTOM_CSTICK)!=0;dirty=1;return;}
        if(option==BOTTOM_GUIDE){native_bottom_page=BOTTOM_GUIDE;dirty=1;return;}
    }
    unsigned hit=nativeBottomHit(x,y);
    if(native_bottom_page==BOTTOM_SPINNER){
        if(nativeSpinnerTouch(x,y))return;
        if(hit&&hit!=BOTTOM_DISPLAY)nativeSpinnerSave();
        if(hit==BOTTOM_CONTROLS){native_bottom_page=BOTTOM_NONE;dirty=1;return;}
    }
    if(hit==BOTTOM_DISPLAY){settingError=nativeDisplayToggle()!=0;dirty=1;}
    else if(hit){native_bottom_page=native_bottom_page==BOTTOM_GUIDE&&hit==BOTTOM_CONTROLS?BOTTOM_CONTROLS:native_bottom_page==hit?BOTTOM_NONE:hit;dirty=1;}
}
void nativeBottomFrame(unsigned fps,unsigned audio){
    native_perf_render.bottom_ms=0;
    if(!ready||native_test_bottom_disabled)return;
    NativeBottomState state;nativeBottomSnapshot(&state);native_bottom_observed=state;
    unsigned reports=__atomic_load_n(&native_perf_saved,__ATOMIC_RELAXED);
    unsigned errors=__atomic_load_n(&native_perf_error,__ATOMIC_RELAXED)+settingError;
    if(state.scene!=previous.scene){
        /* The spinner stays, whatever comes next, until it is put away. */
        if(native_bottom_page!=BOTTOM_SPINNER)native_bottom_page=0;
        if(state.page==BOTTOM_BATTLE)nativeSpinnerNewMatch();
        nativeSpinnerSave();dirty=1;
    }
    spinnerMoves|=spinnerFrame();
    if(!native_bottom_page){unsigned ov=nativeBottomDefaultOverlay();if(ov){native_bottom_page=ov;dirty=1;}}
    if(fps!=lastFps||native_widescreen!=lastWide||reports!=lastReports||
       errors!=lastErrors||audio!=lastAudio||
       (!native_bottom_page&&memcmp(&state,&previous,sizeof(state))))dirty=1;
    if(native_bottom_page==BOTTOM_PERFORMANCE&&ssb_frame_count-lastFrame>=30)dirty=1;
    /* Cap the secondary LCD to 30 updates/s, and never wait for it. Both LCD
     * buffers are separate from the top-screen PICA targets. Static pages
     * redraw only on changes (including the half-second FPS sample). */
    int spin=spinnerMoves&&!native_bottom_menu_open;
    if(!dirty&&!spin||ssb_frame_count-lastFrame<(spin&&native_low_memory?4:2)||lastVblank==vblank())return;
    uint64_t start=svcGetSystemTick();
    spinnerMoves=0;
    if(!dirty){
        nativeBottomDrawSpinner(native_bottom_pixels,!(++spinnerNumbers&3)||native_spinner.speed==0);present();
        native_perf_render.bottom_ms=(svcGetSystemTick()-start)*(1000.0f/SYSCLOCK_ARM11);
        native_bottom_last_ms=native_perf_render.bottom_ms;native_bottom_redraws++;lastFrame=ssb_frame_count;previous=state;return;
    }
    nativeBottomDraw(native_bottom_pixels,&state,fps,native_widescreen,native_bottom_menu_open?BOTTOM_PORT_MENU:native_bottom_page,
        reports,errors,audio);present();
    native_perf_render.bottom_ms=(svcGetSystemTick()-start)*(1000.0f/SYSCLOCK_ARM11);
    native_bottom_last_ms=native_perf_render.bottom_ms;
    native_bottom_redraws++;lastFrame=ssb_frame_count;previous=state;
    lastFps=fps;lastWide=native_widescreen;lastReports=reports;lastErrors=errors;lastAudio=audio;dirty=0;
}
void nativeBottomExit(void){
    if(native_bottom_menu_open){native_bottom_menu_open=0;}
    nativePromptExit();nativeBottomArtExit();ready=0;}
