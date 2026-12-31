#pragma once
#include <stdint.h>
/* The fidget spinner of the touch screen: it turns while the buttons keep playing the match. */
#define SPINNER_X 104
#define SPINNER_Y 121
#define SPINNER_R 76
#ifdef __cplusplus
extern "C" {
#endif
typedef struct NativeSpinner {
    float angle,speed;              /* radians, radians per 1/60 s */
    double turned;                  /* radians left over from the last whole turn */
    uint32_t match,total,best;      /* whole turns in this match and in all, highest turns per minute */
} NativeSpinner;
extern NativeSpinner native_spinner;
void nativeSpinnerLoad(void);
void nativeSpinnerSave(void);
void nativeSpinnerReset(void);
void nativeSpinnerNewMatch(void);
/* Moves it on by `ticks` 1/60 s. Nonzero while it turns. */
int nativeSpinnerStep(float ticks);
int nativeSpinnerTouch(unsigned x,unsigned y);
void nativeSpinnerTouchMove(unsigned x,unsigned y);
void nativeSpinnerTouchRelease(void);
unsigned nativeSpinnerRpm(void);
#ifdef __cplusplus
}
#endif
