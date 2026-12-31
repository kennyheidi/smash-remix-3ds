#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "native_data.h"

extern void port_log(const char*, ...);

static int16_t *taunt;
static unsigned taunt_count;
static unsigned taunt_pos;
static int taunt_playing;
static int taunt_tried;

static void robertTauntLoad(void)
{
    size_t size;

    if (taunt_tried)
    {
        return;
    }
    taunt_tried = 1;
    taunt = (int16_t*)nativeLoadData("audio/robert_taunt.bin", &size);
    if (taunt == NULL)
    {
        port_log("Robert taunt sample missing\n");
        return;
    }
    taunt_count = (unsigned)size / 2;
}

int robertTauntPlay(void)
{
    robertTauntLoad();
    if (taunt == NULL || taunt_count == 0)
    {
        return 0;
    }
    taunt_pos = 0;
    taunt_playing = 1;
    port_log("Robert taunt\n");
    return 1;
}

void robertTauntStop(void)
{
    taunt_playing = 0;
    taunt_pos = 0;
}

void robertTauntMix(int16_t *stereo, int count)
{
    int i;

    if (!taunt_playing || taunt == NULL || stereo == NULL || count <= 0)
    {
        return;
    }
    for (i = 0; i < count; i++)
    {
        int mixed_l;
        int mixed_r;
        int sample;

        if (taunt_pos >= taunt_count)
        {
            taunt_playing = 0;
            break;
        }
        sample = taunt[taunt_pos++] * 108 / 100;
        mixed_l = stereo[i * 2] + sample;
        mixed_r = stereo[i * 2 + 1] + sample;
        if (mixed_l > 32767) mixed_l = 32767;
        if (mixed_l < -32768) mixed_l = -32768;
        if (mixed_r > 32767) mixed_r = 32767;
        if (mixed_r < -32768) mixed_r = -32768;
        stereo[i * 2] = (int16_t)mixed_l;
        stereo[i * 2 + 1] = (int16_t)mixed_r;
    }
}
