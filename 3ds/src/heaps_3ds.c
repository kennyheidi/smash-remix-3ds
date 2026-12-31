#include <3ds.h>
#include <stdint.h>
#include <stddef.h>

extern u32 __ctru_heap;
extern u32 __ctru_linear_heap;
u32 __ctru_heap_size;
u32 __ctru_linear_heap_size;
extern char* fake_heap_start;
extern char* fake_heap_end;

#define MIB (1024u*1024u)
/* Display lists name segment 0xE as 0x0Exxxxxx, so the ordinary heap, which
 * starts at 0x08000000, must end before that address. */
#define HEAP_LIMIT (0x0E000000u-OS_HEAP_AREA_BEGIN)
#define LINEAR_TARGET (32u*MIB)
/* An old 3DS (or a build packaged for one) has 64 to 96 MB for everything. */
#define LOW_MEMORY (100u*MIB)
#define LOW_LINEAR (18u*MIB)
int native_low_memory;

/* Memory beyond what the ordinary heap can hold goes to the linear heap. */
void __system_allocateHeaps(void) {
    Handle limit=0;
    if(R_FAILED(svcGetResourceLimit(&limit,CUR_PROCESS_HANDLE)))svcBreak(USERBREAK_PANIC);
    ResourceLimitType type=RESLIMIT_COMMIT;s64 max=0,used=0;
    svcGetResourceLimitLimitValues(&max,limit,&type,1);
    svcGetResourceLimitCurrentValues(&used,limit,&type,1);
    svcCloseHandle(limit);
    u32 remaining=(u32)(max-used)&~0xFFFu;
    u32 linear=remaining/2<LINEAR_TARGET?(remaining/2)&~0xFFFu:LINEAR_TARGET;
    if(max<LOW_MEMORY){native_low_memory=1;if(linear>LOW_LINEAR)linear=LOW_LINEAR;}
    u32 heap=remaining-linear;
    if(heap>HEAP_LIMIT){heap=HEAP_LIMIT;linear=remaining-heap;}
    __ctru_heap_size=heap;__ctru_linear_heap_size=linear;
    if(R_FAILED(svcControlMemory(&__ctru_heap,OS_HEAP_AREA_BEGIN,0,heap,MEMOP_ALLOC,MEMPERM_READ|MEMPERM_WRITE)))svcBreak(USERBREAK_PANIC);
    if(R_FAILED(svcControlMemory(&__ctru_linear_heap,0,0,linear,MEMOP_ALLOC_LINEAR,MEMPERM_READ|MEMPERM_WRITE)))svcBreak(USERBREAK_PANIC);
    mappableInit(OS_MAP_AREA_BEGIN,OS_MAP_AREA_END);
    fake_heap_start=(char*)__ctru_heap;
    fake_heap_end=fake_heap_start+heap;
}

/* Long-lived data may use linear memory left over from extended memory mode,
 * leaving the usual graphics budget free. */
void* nativeAllocStorage(size_t size) {
    size_t spare=__ctru_linear_heap_size>LINEAR_TARGET?__ctru_linear_heap_size-LINEAR_TARGET:0;
    if(!spare||size>spare||linearSpaceFree()<size+LINEAR_TARGET-2*MIB)return NULL;
    return linearAlloc(size);
}
void nativeFreeStorage(void* p) {linearFree(p);}
