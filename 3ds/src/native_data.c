#include "native_data.h"
#include "native_profile.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
/* Where src/rom_setup.c builds the files of a release that asks for the ROM. */
#define BUILT_DATA_DIR SSB_DATA_DIR "/data"

static int joinPath(char* out, unsigned outSize, const char* root, const char* relative) {
    if (!relative || !relative[0] || strstr(relative, "..")) return 0;
    int n = snprintf(out, outSize, "%s/%s", root, relative);
    return n > 0 && (unsigned)n < outSize;
}

FILE* nativeOpenData(const char* relative) {
    char path[256];
    if (joinPath(path, sizeof path, SSB_DATA_DIR, relative)) {
        FILE* file = fopen(path, "rb");
        if (file) return file;
    }
    if (joinPath(path, sizeof path, "romfs:", relative)) {
        FILE* file = fopen(path, "rb");
        if (file) return file;
    }
    if (joinPath(path, sizeof path, BUILT_DATA_DIR, relative)) return fopen(path, "rb");
    return NULL;
}

uint8_t* nativeLoadData(const char* relative, size_t* size) {
    FILE* file = nativeOpenData(relative);
    uint8_t* data = NULL;
    long bytes;

    *size = 0;
    if (!file) return NULL;
    if (fseek(file, 0, SEEK_END) == 0 && (bytes = ftell(file)) > 0 && fseek(file, 0, SEEK_SET) == 0) {
        data = malloc((size_t)bytes);
        if (data && fread(data, 1, (size_t)bytes, file) != (size_t)bytes) {
            free(data);
            data = NULL;
        }
        if (data) *size = (size_t)bytes;
    }
    fclose(file);
    return data;
}

int nativeDataPath(const char* relative, char* out, unsigned outSize) {
    char path[256];
    if (joinPath(path, sizeof path, SSB_DATA_DIR, relative)) {
        FILE* file = fopen(path, "rb");
        if (file) {
            fclose(file);
            if (strlen(path) + 1 > outSize) return 0;
            memcpy(out, path, strlen(path) + 1);
            return 1;
        }
    }
    if (joinPath(path, sizeof path, "romfs:", relative)) {
        FILE* file = fopen(path, "rb");
        if (file) {
            fclose(file);
            return joinPath(out, outSize, "romfs:", relative);
        }
    }
    return joinPath(out, outSize, BUILT_DATA_DIR, relative);
}

int nativeDataAvailable(void) {
    FILE* file = nativeOpenData("reloc.pak");
    if (!file) return 0;
    fclose(file);
    return 1;
}
