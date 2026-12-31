#pragma once
#include <stdint.h>
/* Rebuilds the cooked data files from the player's own Smash Remix 2.0.1 ROM and rom.patch (tools/make_rom_patch.py). */
enum {ROM_PATCH_OK,ROM_PATCH_STOPPED,ROM_PATCH_BAD_PATCH,ROM_PATCH_BAD_ROM,ROM_PATCH_WRITE,ROM_PATCH_MEMORY};
/* Returns nonzero to stop. */
typedef int (*RomPatchProgress)(uint64_t done,uint64_t total,const char* file);
int romPatchApply(const char* patch,const char* rom,const char* outDir,RomPatchProgress progress);
/* Identifies the patch: the data it makes is stamped with this. 0 if unreadable. */
uint32_t romPatchId(const char* patch,uint32_t* romSize,uint32_t* romCrc,uint64_t* outBytes);
uint32_t romPatchCrc(uint32_t crc,const void* data,unsigned n);
/* On the console: makes sure the data is there, asking for the ROM. 0 to go on, nonzero to leave the program. */
int romSetupRun(const char* dataDir);
