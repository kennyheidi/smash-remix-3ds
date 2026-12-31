/* The updater. Before the game starts it asks this project's page whether there is a newer version, at most once a day, and only
 * when Wi-Fi is on. Nothing is sent but the request, and nothing is installed without A being pressed.
 *
 * The page (docs/UPDATES.md) is a small text file: which version is out, what is new, and for every download its size, SHA-256
 * and address. Both come over checked HTTPS; a download whose sum differs is thrown away. */
#include "native_profile.h"
#include "update_3ds.h"
#include "update_roots.h"
#include "remix/remix_port_version.h"
#include <3ds.h>
#include <curl/curl.h>
#include <malloc.h>
#include <mbedtls/sha256.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef UPDATE_PAGE
#define UPDATE_PAGE "https://kennyheidi.github.io/smash-remix-3ds/update.txt"
#endif
#ifndef UPDATE_PROTOCOLS
#define UPDATE_PROTOCOLS "https"
#endif
#ifndef SSB_UPDATE_NAME
#define SSB_UPDATE_NAME "full"          /* package.py's kinds: "empty" builds are the ones that can be downloaded */
#endif
#define SETTINGS SSB_DATA_DIR "/update.cfg"
#define PATCH "sdmc:/3ds/remix/rom.patch"
#define CIA "sdmc:/3ds/remix/smashremix-update.cia"
#define KIND_FILE "romfs:/update.kind"
#define SOC_BYTES 0x100000
#define CHECK_MS 9000                    /* asked for; by itself it waits only half as long */

static struct { int automatic, now; long day; char skip[24]; } cfg = { 1, 0, 0, "" };
static int cfgLoaded;
static PrintConsole top, bottom;
static int consoles;

/* ---- settings ---- */

static void load(void)
{
    if (cfgLoaded) return;
    cfgLoaded = 1;
    FILE *f = fopen(SETTINGS, "r");
    if (!f) return;
    char line[64];
    while (fgets(line, sizeof(line), f))
    {
        sscanf(line, "auto=%d", &cfg.automatic);
        sscanf(line, "now=%d", &cfg.now);
        sscanf(line, "day=%ld", &cfg.day);
        sscanf(line, "skip=%23s", cfg.skip);
    }
    fclose(f);
}
static void save(void)
{
    FILE *f = fopen(SETTINGS, "w");
    if (!f) return;
    fprintf(f, "auto=%d\nnow=%d\nday=%ld\nskip=%s\n", cfg.automatic, cfg.now, cfg.day, cfg.skip);
    fclose(f);
}
int updateIsAutomatic(void) { load(); return cfg.automatic; }
void updateSetAutomatic(int on) { load(); cfg.automatic = on != 0; save(); }
int updateIsAsked(void) { load(); return cfg.now; }
void updateAsk(int on) { load(); cfg.now = on != 0; save(); }

/* ---- screens ---- */

static void show(void) { gfxFlushBuffers(); gfxSwapBuffers(); gspWaitForVBlank(); }
static void screens(void)
{
    if (!consoles)
    {
        consoleInit(GFX_TOP, &top);
        consoleInit(GFX_BOTTOM, &bottom);
        consoles = 1;
    }
    consoleSelect(&bottom); consoleClear();
    consoleSelect(&top); consoleClear();
    printf("\n   \x1b[33;1mSMASH REMIX 3DS\x1b[0m\n   Update\n\n");
}
static void goBack(void)
{
    if (!consoles) return;
    consoleSelect(&top); consoleClear(); consoleSelect(&bottom); consoleClear(); show();
    gfxSetScreenFormat(GFX_TOP, GSP_BGR8_OES); gfxSetScreenFormat(GFX_BOTTOM, GSP_BGR8_OES);
    gfxSetDoubleBuffering(GFX_TOP, true); gfxSetDoubleBuffering(GFX_BOTTOM, true);
}
static u32 key(u32 keys)
{
    show();
    while (aptMainLoop())
    {
        hidScanInput();
        u32 k = hidKeysDown() & keys;
        if (k) return k;
        gspWaitForVBlank();
    }
    return 0;
}
static void tell(const char *what)
{
    screens();
    printf("   %s\n\n   \x1b[32;1mA\x1b[0m  start the game\n", what);
    key(KEY_A | KEY_START | KEY_B);
}

/* ---- downloads ---- */

typedef struct
{
    const char *url;
    char *text;                 /* into memory, or */
    size_t room, got;
    FILE *file;                 /* onto the SD card */
    size_t size;                /* what it has to be; 0 when unknown */
    mbedtls_sha256_context sum;
    char error[CURL_ERROR_SIZE];
    volatile int stop, done, result;
} Download;

static size_t take(void *data, size_t one, size_t n, void *user)
{
    Download *d = user;
    size_t bytes = one * n;

    if (d->stop || (d->size && d->got + bytes > d->size)) return 0;
    if (d->text)
    {
        if (d->got + bytes >= d->room) return 0;
        memcpy(d->text + d->got, data, bytes);
        d->text[d->got + bytes] = 0;
    }
    else if (fwrite(data, 1, bytes, d->file) != bytes) return 0;
    mbedtls_sha256_update_ret(&d->sum, data, bytes);
    d->got += bytes;
    return bytes;
}
static int watch(void *user, curl_off_t a, curl_off_t b, curl_off_t c, curl_off_t e)
{
    (void)a; (void)b; (void)c; (void)e;
    return ((Download*)user)->stop;
}
static void fetch(void *user)
{
    Download *d = user;
    CURL *c = curl_easy_init();
    long code = 0;

    d->result = 1;
    if (c)
    {
        struct curl_blob roots = { (void*)kUpdateRoots, sizeof(kUpdateRoots), CURL_BLOB_NOCOPY };
        curl_easy_setopt(c, CURLOPT_URL, d->url);
        curl_easy_setopt(c, CURLOPT_CAINFO_BLOB, &roots);
        curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, UPDATE_PROTOCOLS);
        curl_easy_setopt(c, CURLOPT_REDIR_PROTOCOLS_STR, UPDATE_PROTOCOLS);
        curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 1L);
        curl_easy_setopt(c, CURLOPT_MAXREDIRS, 5L);
        curl_easy_setopt(c, CURLOPT_FAILONERROR, 1L);
        curl_easy_setopt(c, CURLOPT_USERAGENT, "smash-remix-3ds-updater");
        curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 8L);
        curl_easy_setopt(c, CURLOPT_LOW_SPEED_LIMIT, 100L);
        curl_easy_setopt(c, CURLOPT_LOW_SPEED_TIME, 20L);
        curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
        curl_easy_setopt(c, CURLOPT_BUFFERSIZE, 65536L);
        curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, take);
        curl_easy_setopt(c, CURLOPT_WRITEDATA, d);
        curl_easy_setopt(c, CURLOPT_XFERINFOFUNCTION, watch);
        curl_easy_setopt(c, CURLOPT_XFERINFODATA, d);
        curl_easy_setopt(c, CURLOPT_NOPROGRESS, 0L);
        curl_easy_setopt(c, CURLOPT_ERRORBUFFER, d->error);
        d->result = curl_easy_perform(c);
        curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
        curl_easy_cleanup(c);
    }
    d->done = 1;
}
/* Runs a download beside the screen, so that B always works. TRUE when all of it came. limit: give up after so many ms. */
static int run(Download *d, const char *what, u64 limit)
{
    u64 begin = osGetTime();
    int shown = -1;

    mbedtls_sha256_init(&d->sum);
    mbedtls_sha256_starts_ret(&d->sum, 0);
    Thread t = threadCreate(fetch, d, 0x10000, 0x30, -2, false);
    if (!t) return 0;
    while (!d->done)
    {
        int percent = d->size ? (int)((u64)d->got * 100 / d->size) : 0;
        if (what && percent != shown)
        {
            shown = percent;
            consoleSelect(&top);
            printf("\x1b[12;4H\x1b[37;1m%-40.40s\x1b[14;4H\x1b[33;1m[", what);
            for (int i = 0; i < 34; i++) putchar(i < percent * 34 / 100 ? '#' : ' ');
            printf("] %3d%%\x1b[0m", percent);
        }
        if (what) show(); else gspWaitForVBlank();
        hidScanInput();
        if ((hidKeysDown() & KEY_B) || !aptMainLoop() || (limit && osGetTime() - begin > limit)) d->stop = 1;
    }
    threadJoin(t, U64_MAX);
    threadFree(t);
    return d->result == 0 && !d->stop && (!d->size || d->got == d->size);
}
static int sumIs(Download *d, const char *want)
{
    unsigned char sum[32];
    char text[65];

    mbedtls_sha256_finish_ret(&d->sum, sum);
    mbedtls_sha256_free(&d->sum);
    for (int i = 0; i < 32; i++) sprintf(text + i * 2, "%02x", sum[i]);
    return strcmp(text, want) == 0;
}

/* ---- the page ---- */

typedef struct { char sum[65], url[256]; unsigned size; } Item;

static int isNewer(const char *there, const char *here)
{
    int a[3] = { 0 }, b[3] = { 0 };

    sscanf(there, "%d.%d.%d", &a[0], &a[1], &a[2]);
    sscanf(here, "%d.%d.%d", &b[0], &b[1], &b[2]);
    for (int i = 0; i < 3; i++) if (a[i] != b[i]) return a[i] > b[i];
    return 0;
}
/* A line "file NAME SIZE SHA256 URL". */
static int item(const char *page, const char *name, Item *out)
{
    char have[32];

    for (const char *p = page; p; p = strchr(p, '\n') ? strchr(p, '\n') + 1 : NULL)
        if (sscanf(p, "file %31s %u %64s %255s", have, &out->size, out->sum, out->url) == 4 && !strcmp(have, name) && strlen(out->sum) == 64)
            return 1;
    return 0;
}
static int value(const char *page, const char *name, char *out, size_t room)
{
    size_t n = strlen(name);

    for (const char *p = page; p; p = strchr(p, '\n') ? strchr(p, '\n') + 1 : NULL)
        if (!strncmp(p, name, n) && p[n] == ' ')
        {
            size_t k = strcspn(p + n + 1, "\r\n");
            snprintf(out, room, "%.*s", (int)k, p + n + 1);
            return 1;
        }
    return 0;
}

/* ---- installing ---- */

static int patchIs(const Item *want)
{
    FILE *f = fopen(PATCH, "rb");
    unsigned char *b;
    size_t n;
    Download d = { 0 };

    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    if ((unsigned)ftell(f) != want->size) { fclose(f); return 0; }
    rewind(f);
    mbedtls_sha256_init(&d.sum);
    mbedtls_sha256_starts_ret(&d.sum, 0);
    b = malloc(65536);
    while (b && (n = fread(b, 1, 65536, f)) > 0) mbedtls_sha256_update_ret(&d.sum, b, n);
    free(b);
    fclose(f);
    return sumIs(&d, want->sum);
}
/* Fetches one file next to where it belongs. NULL when it is there and right, else what went wrong. */
static const char *get(const Item *what, const char *path, const char *say)
{
    Download d = { .url = what->url, .size = what->size };
    int ok;

    mkdir("sdmc:/3ds/remix", 0777);
    d.file = fopen(path, "wb");
    if (!d.file) return "The SD card cannot be written.";
    ok = run(&d, say, 0);
    ok = (fclose(d.file) == 0) && ok;
    ok = sumIs(&d, what->sum) && ok;
    if (ok) return NULL;
    remove(path);
    return d.stop ? "Stopped. Nothing was changed." : "The download did not arrive whole.\n   Nothing was changed.";
}
/* Hands the checked file to the console's installer. */
static int installFile(const char *path)
{
    static u8 block[0x10000];
    FILE *f = fopen(path, "rb");
    Handle cia;
    u32 at = 0, wrote;
    size_t n;
    int ok;

    if (!f) return 0;
    if (R_FAILED(AM_StartCiaInstall(MEDIATYPE_SD, &cia))) { fclose(f); return 0; }
    for (ok = 1; ok && (n = fread(block, 1, sizeof(block), f)) > 0; at += n)
        ok = R_SUCCEEDED(FSFILE_Write(cia, &wrote, at, block, n, 0)) && wrote == n;
    ok = ok && !ferror(f);
    fclose(f);
    if (!ok) { AM_CancelCIAInstall(cia); return 0; }
    romfsExit();
    if (R_SUCCEEDED(AM_FinishCiaInstall(cia))) return 1;
    romfsInit();
    return 0;
}
/* NULL, or what went wrong. Both files are fetched and checked before anything is replaced: opening the installer can already
 * take the installed copy away. */
static const char *install(const Item *cia, const Item *patch)
{
    const char *problem;
    int ok;

    if (patch && patchIs(patch)) patch = NULL;
    if (patch && (problem = get(patch, PATCH ".new", "Getting the game data..."))) return problem;
    if ((problem = get(cia, CIA, "Getting the new version..."))) { remove(PATCH ".new"); return problem; }
    if (R_FAILED(amInit())) ok = 0;
    else
    {
        consoleSelect(&top);
        printf("\x1b[16;4H\x1b[0mInstalling. Do not switch the console off.");
        show();
        ok = installFile(CIA);
        amExit();
    }
    if (!ok)
    {
        remove(PATCH ".new");
        return "The new version could not be installed.\n   It is on the SD card, for FBI:\n   3ds/remix/smashremix-update.cia";
    }
    remove(CIA);
    if (patch) { remove(PATCH); rename(PATCH ".new", PATCH); }
    return NULL;
}

/* TRUE when the game has to close, because its new version is starting. */
static int offer(const char *page, int asked)
{
    char version[24] = "", line[96], kind[24] = SSB_UPDATE_NAME, name[40];
    Item cia, patch;
    int hasCia, hasPatch;
    const char *problem;
    FILE *f;

    if (strncmp(page, "smash-remix-update 1", 20) || !value(page, "version", version, sizeof(version)))
    {
        if (asked) tell("The update page could not be read.");
        return 0;
    }
    if (!isNewer(version, REMIX_PORT_VERSION))
    {
        if (asked) tell("This is the newest version: " REMIX_PORT_VERSION);
        return 0;
    }
    if (!asked && !strcmp(cfg.skip, version)) return 0;

    if ((f = fopen(KIND_FILE, "r"))) { if (fscanf(f, "%23s", kind) != 1) strcpy(kind, SSB_UPDATE_NAME); fclose(f); }
    snprintf(name, sizeof(name), "cia-%s", kind);
    hasCia = !envIsHomebrew() && item(page, name, &cia);
    hasPatch = item(page, "rom.patch", &patch);
    screens();
    printf("   Version \x1b[36;1m%s\x1b[0m is out. This is %s.\n\n", version, REMIX_PORT_VERSION);
    for (const char *p = page; p; p = strchr(p, '\n') ? strchr(p, '\n') + 1 : NULL)
        if (!strncmp(p, "news ", 5) && value(p, "news", line, sizeof(line))) printf("   - %.44s\n", line);
    if (hasCia)
        printf("\n   \x1b[32;1mA\x1b[0m  update now (%u MB)\n   \x1b[32;1mB\x1b[0m  not now\n   \x1b[32;1mX\x1b[0m  leave this version out\n",
               (unsigned)((cia.size + (hasPatch && !patchIs(&patch) ? patch.size : 0)) >> 20) + 1);
    else
        printf("\n   This copy holds its game data itself, so the\n   new version has to be built and installed the\n   same way as this one was.\n\n"
               "   \x1b[32;1mB\x1b[0m  start the game\n   \x1b[32;1mX\x1b[0m  leave this version out\n");
    u32 k = key((hasCia ? KEY_A : 0) | KEY_B | KEY_X);
    if (k & KEY_X) { snprintf(cfg.skip, sizeof(cfg.skip), "%s", version); save(); }
    if (!(k & KEY_A)) return 0;

    screens();
    printf("   Please leave the console on.\n   Hold B to stop.\n");
    aptSetSleepAllowed(false);
    problem = install(&cia, hasPatch && !strcmp(kind, "empty") ? &patch : NULL);
    aptSetSleepAllowed(true);
    if (problem) { tell(problem); return 0; }
    screens();
    printf("   Version %s is installed.\n\n   \x1b[32;1mA\x1b[0m  start it\n\n   If it does not come back by itself, start it\n   from the HOME Menu.\n", version);
    key(KEY_A | KEY_START);
    {
        u64 id = 0;
        APT_GetProgramID(&id);
        aptSetChainloader(id, MEDIATYPE_SD);
    }
    return 1;
}

int updateRun(void)
{
    static char page[8192];
    long today = (long)(osGetTime() / 86400000ULL);
    int asked, leave = 0;
    u32 wifi = 0;
    void *room;

    load();
    asked = cfg.now;
    if (!asked && (!cfg.automatic || cfg.day == today)) return 0;
    if (R_SUCCEEDED(acInit())) { if (R_FAILED(ACU_GetWifiStatus(&wifi))) wifi = 0; acExit(); }
    if (cfg.now) { cfg.now = 0; save(); }
    if (!wifi)
    {
        if (asked) { tell("Wi-Fi is off or not connected."); goBack(); }
        return 0;
    }
    room = memalign(0x1000, SOC_BYTES);
    if (room && R_SUCCEEDED(socInit(room, SOC_BYTES)))
    {
        Download d = { .url = UPDATE_PAGE, .text = page, .room = sizeof(page) };

        cfg.day = today;
        save();
        curl_global_init(CURL_GLOBAL_ALL);
        if (asked) { screens(); printf("   Looking for a new version...\n\n   \x1b[32;1mB\x1b[0m  stop\n"); show(); }
        if (run(&d, NULL, asked ? CHECK_MS : CHECK_MS / 2))
        {
            leave = offer(page, asked);
        }
        else if (asked)
        {
            char text[160];
            snprintf(text, sizeof(text), "The update page did not answer.\n   %.90s", d.stop ? "" : d.error);
            tell(text);
        }
        mbedtls_sha256_free(&d.sum);
        curl_global_cleanup();
        socExit();
    }
    else if (asked) tell("The network could not be started.");
    free(room);
    goBack();
    return leave;
}
