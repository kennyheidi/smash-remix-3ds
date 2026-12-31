#pragma once
#include <stddef.h>
typedef void (*NativeIoWrite)(const void*);
int nativeIoInit(void);
/* Copies immutable bytes. A nonzero key replaces an older pending job of
 * that kind; a running write always owns its private snapshot. */
int nativeIoSubmit(NativeIoWrite,const void*,size_t,unsigned key);
void nativeIoDrain(void);
/* 0 when the worker has stopped. -1 if it is still running. */
int nativeIoExit(void);
int nativeIoIsCurrent(void);
/* Set when HOME closes the title. libctru runs APTHOOK_ONEXIT from aptExit,
 * after fsExit(), so later SD/romfs opens crash on hardware. */
extern volatile int native_app_closing;
