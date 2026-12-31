/* Sound clips of the fighters added after the Remix sound table was built. Their data asks
 * for FGM ids past the end of that table, so the clips are mixed straight into the output.
 *
 * Bank file (little endian): u32 count, count * { u32 first, u32 samples }, then 16 kHz mono
 * s16 samples. The game mixes at 32 kHz, so each sample spans two frames. */
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include "native_data.h"

extern void port_log(const char*, ...);
extern float port_get_voice_volume(void);
extern float port_get_music_volume(void);
/* n_env.c: the clip in this slot played to its end. */
extern void portExtraFgmEnded(int slot);

#define EXTRA_FGM_CHANNELS 6
/* What the sound engine gives a centered FGM_TYPE_VOICE clip, measured from its output. */
#define EXTRA_FGM_GAIN 0.65f

typedef struct
{
    unsigned first_fgm, count;
    const char *path;
    uint32_t *data;
    uint32_t bytes;
    int tried;
    int is_music;           /* follows the music volume instead of the voices' */
} ExtraFgmBank;

typedef struct { const int16_t *pcm; volatile unsigned frames, pos; int is_music; } ExtraFgmChannel;

static ExtraFgmBank banks[] =
{
    { 0x609, 15, "audio/pichu_voice.bin" },
    { 0x63A, 28, "audio/cloud_sounds.bin" },
    { 0x76A, 26, "audio/yzelda_sounds.bin" },
    { 0x790, 1, "audio/microsoft_star_ko.bin" }, /* robert_costumes.py */
    { 0x791, 1, "audio/robert_select.bin" },
    { 0x7A0, 20, "audio/tifa_english.bin" },     /* install_tifa.py */
    { 0x7C0, 20, "audio/tifa_japanese.bin" },
    { 0x7E0, 32, "audio/gex_voices.bin" },       /* gex_voices.py */
    { 0x800, 2, "audio/brian_sounds.bin" },      /* install_brian.py */
    { 0x802, 19, "audio/shantae_voices.bin" },   /* install_shantae.py */
    { 0x815, 1, "audio/gex_theme.bin", 0, 0, 0, 1 }, /* install_gex.py: his victory music */
    { 0x816, 1, "audio/shantae_fireball.bin" },  /* install_shantae.py */
};
static ExtraFgmChannel channels[EXTRA_FGM_CHANNELS];

static void extraFgmLoad(ExtraFgmBank *bank)
{
    size_t size;

    if (bank->tried) return;
    bank->tried = 1;
    bank->data = (uint32_t*)nativeLoadData(bank->path, &size);
    if (bank->data != NULL && (size <= 4 + bank->count * 8 || bank->data[0] != bank->count))
    {
        free(bank->data);
        bank->data = NULL;
    }
    bank->bytes = (uint32_t)size;
    if (bank->data == NULL) port_log("Extra sound bank %s did not load\n", bank->path);
}

/* Gex has more than one line for these: the first and the number of them, in the order of gex_voices.py. */
static const struct { unsigned first, count; } takes[] = { { 0x7E0, 3 }, { 0x7E6, 2 }, { 0x7F1, 4 }, { 0x7F5, 7 } };

/* Returns the slot that plays the clip, -1 when the id belongs here but nothing plays,
 * or -2 when the id is not one of these. */
int extraFgmPlay(unsigned fgm)
{
    ExtraFgmBank *bank = NULL;
    static unsigned turn;
    unsigned index, header, room, first, count, i, slot = 0, most = 0;

    if (fgm == 0x618) fgm = 0x771; /* Young Zelda's announcer call, as the port's tables name it */
    for (i = 0; i < sizeof(takes) / sizeof(takes[0]); i++)
        if (fgm == takes[i].first)
        {
            turn = turn * 1103515245u + 12345u + (unsigned)clock();
            fgm += (turn >> 16) % takes[i].count;
            break;
        }
    for (i = 0; i < sizeof(banks) / sizeof(banks[0]); i++)
        if (fgm - banks[i].first_fgm < banks[i].count) bank = &banks[i];
    if (bank == NULL) return -2;
    extraFgmLoad(bank);
    if (bank->data == NULL) return -1;
    index = fgm - bank->first_fgm;
    header = 4 + bank->count * 8;
    room = (bank->bytes - header) / 2;
    first = bank->data[1 + index * 2];
    count = bank->data[2 + index * 2];
    if (first > room || count > room - first) return -1;
    for (i = 0; i < EXTRA_FGM_CHANNELS; i++)
    {
        if (channels[i].pos >= channels[i].frames) { slot = i; break; }
        if (channels[i].pos >= most) { most = channels[i].pos; slot = i; }
    }
    channels[slot].frames = 0;
    channels[slot].pcm = (const int16_t*)((const uint8_t*)bank->data + header) + first;
    channels[slot].pos = 0;
    channels[slot].is_music = bank->is_music;
    channels[slot].frames = count * 2;
    port_log("Extra sound 0x%x\n", fgm);
    return (int)slot;
}

void extraFgmStop(int slot)
{
    channels[slot].frames = 0;
}

static int16_t clamp16(int v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : (int16_t)v; }

void extraFgmMix(int16_t *stereo, int count)
{
    int voice_gain = (int)(256.0f * EXTRA_FGM_GAIN * port_get_voice_volume());
    int music_gain = (int)(256.0f * EXTRA_FGM_GAIN * port_get_music_volume());
    int c, i;

    for (c = 0; c < EXTRA_FGM_CHANNELS; c++)
    {
        ExtraFgmChannel *ch = &channels[c];
        unsigned frames = ch->frames, pos = ch->pos;
        int gain = ch->is_music ? music_gain : voice_gain;
        if (pos >= frames) continue;
        for (i = 0; i < count && pos < frames; i++, pos++)
        {
            int sample = ch->pcm[pos >> 1];
            if ((pos & 1) && pos + 1 < frames) sample = (sample + ch->pcm[(pos >> 1) + 1]) / 2;
            sample = sample * gain / 256;
            stereo[i * 2] = clamp16(stereo[i * 2] + sample);
            stereo[i * 2 + 1] = clamp16(stereo[i * 2 + 1] + sample);
        }
        ch->pos = pos;
        if (pos >= frames) portExtraFgmEnded(c);
    }
}
