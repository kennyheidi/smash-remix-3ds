#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int nativePromptInit(const char *path);
void nativePromptExit(void);
/* which: 0=A, 1=B, 2=ZL. Fills the 24x39 CI8 tile (944 bytes) and 16-color RGBA5551 palette. */
void nativePromptFillButton(int which, uint8_t *ci8, uint16_t *pal);
void nativePromptFillConsole(int pose, uint8_t *ci8, uint16_t *pal, int *w, int *h);
void nativePromptGuideSize(int *w, int *h);
void nativePromptGuideTexel(int x, int y, uint16_t *color, unsigned *alpha);
#ifdef __cplusplus
}
#endif
