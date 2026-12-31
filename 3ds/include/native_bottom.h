#pragma once
#include <stdint.h>
/* Fixed-width snapshot shared across SDK/game translation units. No pointers
 * or engine objects survive a scene transition in the bottom-screen UI. */
typedef struct NativeBottomPlayer {
    uint32_t kind,character,costume,color,damage,stocks,level,ready,place,stock_limited;
    int32_t kos,falls,score;
    uint32_t combo_hits,combo_active;
} NativeBottomPlayer;
typedef struct NativeBottomState {
    uint32_t scene,page,stage,status,stock_mode,teams,seconds,timer,rule_stocks,rule_minutes,training,bonus,sudden_death;
    NativeBottomPlayer players[4];
} NativeBottomState;
enum {BOTTOM_MENU,BOTTOM_SELECT,BOTTOM_BATTLE,BOTTOM_RESULTS,BOTTOM_STAGE};
enum {BOTTOM_NONE,BOTTOM_PERFORMANCE,BOTTOM_DISPLAY,BOTTOM_CONTROLS,BOTTOM_GUIDE,BOTTOM_TAP_JUMP,BOTTOM_CSTICK,BOTTOM_PORT_MENU,BOTTOM_SPINNER};
enum {BOTTOM_MENU_ZONE_NONE,BOTTOM_MENU_ZONE_PREV_PAGE,BOTTOM_MENU_ZONE_NEXT_PAGE,BOTTOM_MENU_ZONE_CLOSE,
      BOTTOM_MENU_ZONE_ROW_LEFT,BOTTOM_MENU_ZONE_ROW_RIGHT,BOTTOM_MENU_ZONE_ROW_ACTIVATE};
typedef struct NativeBottomMenuHit {int zone,row;} NativeBottomMenuHit;
#define BOTTOM_MENU_VIEW_Y 48
#define BOTTOM_MENU_ROW_H 17
#define BOTTOM_MENU_VISIBLE 8
enum {BOTTOM_MENU_UP=1,BOTTOM_MENU_DOWN=2,BOTTOM_MENU_LEFT=4,BOTTOM_MENU_RIGHT=8,BOTTOM_MENU_ACTIVATE=16,
      BOTTOM_MENU_BACK=32,BOTTOM_MENU_PREV=64,BOTTOM_MENU_NEXT=128,BOTTOM_MENU_FINE=256};
#define BOTTOM_MENU_VIEW_H (BOTTOM_MENU_VISIBLE*BOTTOM_MENU_ROW_H)
#ifdef __cplusplus
extern "C" {
#endif
void nativeBottomSnapshot(NativeBottomState*);
unsigned nativeBottomDefaultOverlay(void);
int nativeBottomArtInit(const char*);
void nativeBottomArtExit(void);
void nativeBottomDraw(uint16_t*,const NativeBottomState*,unsigned fps,unsigned wide,unsigned page,unsigned reports,unsigned errors,unsigned audio);
/* Only what turns, over a page that nativeBottomDraw drew before. */
void nativeBottomDrawSpinner(uint16_t*,int numbers);
void nativeBottomSpinnerOpen(void);
unsigned nativeBottomHit(unsigned,unsigned);
unsigned nativeBottomControlsHit(unsigned,unsigned);
void nativeBottomInit(void);
void nativeBottomTouch(unsigned,unsigned);
void nativeBottomTouchMove(unsigned,unsigned);
void nativeBottomTouchRelease(unsigned,unsigned);
void nativeBottomMenuToggle(void);
void nativeBottomMenuOpenTraining(void);
void nativeBottomMenuInput(unsigned held);
void nativeBottomMenuHitTest(unsigned,unsigned,NativeBottomMenuHit*);
int nativeBottomMenuScrollFromBar(unsigned);
void nativeBottomFrame(unsigned,unsigned);
void nativeBottomExit(void);
extern uint16_t native_bottom_pixels[320*240];
extern NativeBottomState native_bottom_observed;
extern uint32_t native_bottom_redraws,native_bottom_page;
extern float native_bottom_last_ms;
extern volatile uint32_t native_test_bottom_disabled;
extern volatile uint32_t native_bottom_menu_open;
extern uint32_t native_bottom_menu_page,native_bottom_menu_scroll,native_bottom_menu_cursor;
#ifdef __cplusplus
}
#endif
