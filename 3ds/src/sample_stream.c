/* The two sample banks take 42 MB, about half of what an old 3DS gives a
 * game. There they stay on the card, and the synthesizer's fetches (the N64
 * version read the cartridge at the same point) go through a cache of pages. */
#include <3ds.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "native_old3ds.h"
#include "native_data.h"
extern void port_log(const char*,...);
#define PAGE 8192u
#define PAGES 512u           /* 4 MB */
#define BANKS 2u
#define BASE 0x40000000u     /* never mapped for an application */
#define STRIDE 0x04000000u
#define NONE 0xFFFFu
static struct {FILE* file;size_t size;} banks[BANKS];
static unsigned bankCount;
static uint8_t* pool;
static uint32_t owner[PAGES],used[PAGES];   /* bank and page number + 1 */
static uint16_t where[BANKS][STRIDE/PAGE];
static uint32_t clock_;
static unsigned hand;
unsigned native_sample_reads,native_sample_hits;
uint64_t native_sample_ticks;
uint8_t* nativeSampleOpen(const char* path,size_t size) {
    if(!pool){
        pool=malloc(PAGE*PAGES);
        if(!pool){port_log("SAMPLES no memory for the cache\n");abort();}
        memset(where,0xFF,sizeof where);
    }
    if(bankCount==BANKS||size>STRIDE)abort();
    FILE* f=nativeOpenData(path);
    if(!f){port_log("SAMPLES cannot open %s\n",path);abort();}
    setvbuf(f,NULL,_IONBF,0);
    banks[bankCount].file=f;banks[bankCount].size=size;
    port_log("SAMPLES streaming %s (%u bytes)\n",path,(unsigned)size);
    return (uint8_t*)(uintptr_t)(BASE+STRIDE*bankCount++);
}
static const uint8_t* page(unsigned bank,unsigned number) {
    unsigned slot=where[bank][number];
    if(slot!=NONE){used[slot]=++clock_;native_sample_hits++;return pool+slot*PAGE;}
    /* Oldest of a few dozen neighbours: close to least recently used. */
    slot=hand;
    for(unsigned i=0;i<48;i++){unsigned s=(hand+i)%PAGES;if(used[s]<used[slot])slot=s;}
    hand=(hand+48)%PAGES;
    if(owner[slot]){unsigned o=owner[slot]-1;where[o/(STRIDE/PAGE)][o%(STRIDE/PAGE)]=NONE;owner[slot]=0;}
    uint64_t start=svcGetSystemTick();
    size_t at=(size_t)number*PAGE,want=banks[bank].size-at<PAGE?banks[bank].size-at:PAGE,got=0;
    uint8_t* out=pool+slot*PAGE;
    if(!fseek(banks[bank].file,(long)at,SEEK_SET))got=fread(out,1,want,banks[bank].file);
    if(got<PAGE)memset(out+got,0,PAGE-got);
    native_sample_reads++;native_sample_ticks+=svcGetSystemTick()-start;
    used[slot]=++clock_;
    if(got==want){owner[slot]=bank*(STRIDE/PAGE)+number+1;where[bank][number]=(uint16_t)slot;}
    return out;
}
/* The caller copies at once, and may start up to 7 bytes before the address
 * and read up to 15 past the end to keep 8-byte alignment. */
uintptr_t nativeSampleFetch(uintptr_t address,int bytes) {
    static uint8_t window[4096+64] __attribute__((aligned(16)));
    if(!bankCount||address<BASE||address>=BASE+STRIDE*bankCount)return address;
    unsigned bank=(address-BASE)/STRIDE;
    size_t at=(address-BASE)%STRIDE,skip=at&7,from=at-skip,need=(size_t)(bytes>0?bytes:0)+skip+16;
    if(need>sizeof window)need=sizeof window;
    for(size_t done=0;done<need;){
        size_t in=(from+done)%PAGE,n=PAGE-in<need-done?PAGE-in:need-done;
        if(from+done>=banks[bank].size){memset(window+done,0,need-done);break;}
        memcpy(window+done,page(bank,(from+done)/PAGE)+in,n);done+=n;
    }
    return (uintptr_t)window+skip;
}
