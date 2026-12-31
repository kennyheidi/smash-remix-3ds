#include "native_prompts.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static uint8_t *blob;
static int console_w, console_h, btn_w, btn_h;
static const uint8_t *pose_ci8[3];
static const uint16_t *pose_pal[3];
static const uint8_t *btn_ci8[3];
static const uint16_t *btn_pal[3];
static const uint8_t *guide;
static int guide_w, guide_h; /* from the file; 0 when it has no usable guide */

int nativePromptInit(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f)
        return 0;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    rewind(f);
    if (n < 16 || n > 256 * 1024) {
        fclose(f);
        return 0;
    }
    blob = malloc((size_t)n);
    if (!blob) {
        fclose(f);
        return 0;
    }
    if (fread(blob, 1, (size_t)n, f) != (size_t)n) {
        fclose(f);
        free(blob);
        blob = NULL;
        return 0;
    }
    fclose(f);
    if (memcmp(blob, "N3DS", 4) != 0) {
        free(blob);
        blob = NULL;
        return 0;
    }
    {
        uint16_t cw, ch, bw, bh;
        memcpy(&cw, blob + 4, 2);
        memcpy(&ch, blob + 6, 2);
        memcpy(&bw, blob + 8, 2);
        memcpy(&bh, blob + 10, 2);
        console_w = cw;
        console_h = ch;
        btn_w = bw;
        btn_h = bh;
    }
    const uint8_t *p = blob + 12;
    unsigned pose_bytes = (unsigned)console_w * (unsigned)console_h;
    for (int i = 0; i < 3; i++) {
        pose_ci8[i] = p;
        p += pose_bytes;
        pose_pal[i] = (const uint16_t *)p;
        p += 32;
    }
    unsigned btn_bytes = 944;
    for (int i = 0; i < 3; i++) {
        btn_ci8[i] = p;
        p += btn_bytes;
        btn_pal[i] = (const uint16_t *)p;
        p += 32;
    }
    guide = NULL;
    guide_w = guide_h = 0;
    if (p + 4 <= blob + n) {
        uint16_t size[2];
        memcpy(size, p, 4);
        /* An older file on the SD card has no size here and fails this check. */
        if (p + 4 + (size_t)size[0] * size[1] * 3 == blob + n) {
            guide_w = size[0];
            guide_h = size[1];
            guide = p + 4;
        }
    }
    return 1;
}

void nativePromptExit(void)
{
    free(blob);
    blob = NULL;
}

void nativePromptFillButton(int which, uint8_t *ci8, uint16_t *pal)
{
    if (!blob || which < 0 || which > 2 || !ci8 || !pal)
        return;
    memcpy(ci8, btn_ci8[which], 944);
    memcpy(pal, btn_pal[which], 32);
}

void nativePromptFillConsole(int pose, uint8_t *ci8, uint16_t *pal, int *w, int *h)
{
    if (w)
        *w = console_w;
    if (h)
        *h = console_h;
    if (!blob || !ci8 || !pal)
        return;
    if (pose < 0)
        pose = 0;
    if (pose > 2)
        pose = 2;
    memcpy(ci8, pose_ci8[pose], (size_t)console_w * (size_t)console_h);
    memcpy(pal, pose_pal[pose], 32);
}

void nativePromptGuideSize(int *w, int *h)
{
    if (w)
        *w = guide_w;
    if (h)
        *h = guide_h;
}

void nativePromptGuideTexel(int x, int y, uint16_t *color, unsigned *alpha)
{
    if (!guide || (unsigned)x >= (unsigned)guide_w || (unsigned)y >= (unsigned)guide_h) {
        if (color)
            *color = 0;
        if (alpha)
            *alpha = 0;
        return;
    }
    const uint8_t *p = guide + ((y * guide_w + x) * 3);
    if (color)
        memcpy(color, p, 2);
    if (alpha)
        *alpha = p[2];
}
