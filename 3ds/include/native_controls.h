#pragma once
#include <stdint.h>
enum {CSTICK_NONE,CSTICK_RIGHT,CSTICK_LEFT,CSTICK_UP,CSTICK_DOWN};
extern uint32_t native_tap_jump_disabled,native_cstick_mode;
/* What a C-stick flick does. */
enum {CSTICK_MODE_SMASH,CSTICK_MODE_TILT,CSTICK_MODE_JUMP,CSTICK_MODE_COUNT};
extern unsigned native_cstick_direction,native_cstick_jump,native_cstick_jump_guard;
/* Scans left in which the C-stick may jump; a fighter under control renews it, so menus never see it. */
extern unsigned native_cstick_jump_ready;
/* Raw C-stick units. */
#define CSTICK_FIRE_MIN 40
void nativeControlsLoad(void);
enum {CONTROLS_TAP_JUMP,CONTROLS_CSTICK_NEXT,CONTROLS_CSTICK_PREV};
int nativeControlsToggle(unsigned option);
const char* nativeCstickModeName(void);
void nativeControlsScan(int x,int y);
/* Raw circle pad units: about 156 at full tilt, a few at rest. */
#define CIRCLE_PAD_DEADZONE 14.0f
#define CIRCLE_PAD_FULL 156.0f
void nativeStickFromCirclePad(int dx,int dy,int8_t* x,int8_t* y);
void nativeControlsApplyFighter(void* fighter);
