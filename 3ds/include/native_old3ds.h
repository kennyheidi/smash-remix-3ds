#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Nonzero when the title was given less memory than the New 3DS mode offers
 * (heaps_3ds.c). Sound samples then stream from the card, and matches drop
 * drawn frames rather than game speed. Zero in the normal New 3DS build. */
extern int native_low_memory;
/* Sample banks in low-memory mode (sample_stream.c): the "address" returned is
 * only a handle that nativeSampleFetch turns into bytes. */
uint8_t* nativeSampleOpen(const char* path,size_t size);
uintptr_t nativeSampleFetch(uintptr_t address,int bytes);
extern unsigned native_sample_reads,native_sample_hits;
extern uint64_t native_sample_ticks;
#ifdef __cplusplus
}
#endif
