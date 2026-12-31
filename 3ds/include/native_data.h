#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Open a cooked runtime file from the SD data folder, then from RomFS.
 * The public release has only rom.patch there; its files are built on the SD card (rom_setup.c). */
FILE* nativeOpenData(const char* relative);
/* The whole file in memory the caller frees, or NULL. The PC version has its own (port/extras/extras_data.cpp). */
uint8_t* nativeLoadData(const char* relative, size_t* size);
int nativeDataPath(const char* relative, char* out, unsigned outSize);
int nativeDataAvailable(void);
#ifdef __cplusplus
}
#endif
