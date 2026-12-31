#include <ssb_types.h>
#include "native_profile.h"
#include <PR/gbi.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "gfx_pc.h"
#include "rsp_platform.h"
extern void* portRelocTryResolvePointer(uint32_t);
extern void* portRelocResolveFallbackAddress(uint32_t);
extern bool portRelocFindContainingFile(const void*,uintptr_t*,size_t*);
static struct {uintptr_t base,end;} trusted[32];
static unsigned trustedCount;
void gfxRegisterTrustedLowVARange(const void *base, size_t size) {
    uintptr_t b=(uintptr_t)base,e;
    if(!base||!size)return;
    e=b+size;
    for(unsigned i=0;i<trustedCount;i++)if(trusted[i].base==b&&trusted[i].end>=e)return;
    if(trustedCount==32)return;
    trusted[trustedCount].base=b;
    trusted[trustedCount].end=e;
    trustedCount++;
}
static int trustedContains(uintptr_t p) {
    for(unsigned i=0;i<trustedCount;i++)if(p>=trusted[i].base&&p<trusted[i].end)return 1;
    return 0;
}
extern void port_log(const char*,...);
extern int remix_ram_image_contains(const void *p);
extern void nativeRenderInit(void);
extern void nativeRenderBegin(void);
extern void nativeRenderCapture(void);
extern char __text_start,__end__;
extern void nativeRenderWait(void),nativeRenderIdle(void);
void* native_current_dl;
unsigned native_stereo_backdrop,native_stereo_hud;
static uintptr_t segments[16];
static unsigned dlDepth,dlCommands;
static struct Range {uintptr_t begin,end;} ranges[4096];
static unsigned rangeCount;
static struct Range cached;
/* Runtime endian conversion is idempotent per asset allocation. Keep exact
 * requests cached. A full reset invalidates everything; the frequent ranged
 * evictions (effects and objects freed mid-match) only drop entries that
 * overlap the evicted memory, so static stage and fighter assets stay cached. */
static struct Fixup {const void* address;unsigned count,epoch;unsigned short listed;} fixed[2][4096];
static unsigned fixupEpoch=1;
/* Slots that hold an entry of the current epoch, so a ranged eviction
 * visits only those instead of all 8192. */
static unsigned short liveSlots[2*4096];
static unsigned liveCount;
unsigned native_fix_calls,native_fix_hits,native_fix_outside,native_fix_invalidations;
volatile uint32_t native_test_dump_textures;
void nativeDumpTexture(const uint8_t* pixels,unsigned w,unsigned h,const void* address,unsigned fmt,unsigned siz,unsigned line,unsigned masks,unsigned shifts){
    extern volatile uint32_t ssb_frame_count;
    static unsigned count;
    if(!native_test_dump_textures||ssb_frame_count!=850||count>=256)return;
    char path[128];snprintf(path,sizeof(path),SSB_DATA_DIR "/texture-%03u.ppm",count);
    FILE* f=fopen(path,"wb");if(!f)return;
    fprintf(f,"P6\n%u %u\n255\n",w,h);
    for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++)fwrite(pixels+(y*w+x)*4,1,3,f);
    fclose(f);
    snprintf(path,sizeof(path),SSB_DATA_DIR "/texture-%03u.rgba",count);
    f=fopen(path,"wb");if(f){fwrite(pixels,4,w*h,f);fclose(f);}
    port_log("TEXTURE id=%u addr=%p size=%ux%u fmt=%u siz=%u line=%u masks=%04x shifts=%04x\n",count++,address,w,h,fmt,siz,line,masks,shifts);
}
static void invalidateFixups(void){
    native_fix_invalidations++;
    for(unsigned i=0;i<liveCount;i++)fixed[liveSlots[i]>>12][liveSlots[i]&4095].listed=0;
    liveCount=0;
    if(++fixupEpoch==0){memset(fixed,0,sizeof(fixed));fixupEpoch=1;}
}
static void invalidateFixupRange(const void* p,size_t n){
    uintptr_t lo=(uintptr_t)p,hi=lo+n;
    native_fix_invalidations++;
    for(unsigned i=0;i<liveCount;){
        unsigned kind=liveSlots[i]>>12;
        struct Fixup* f=&fixed[kind][liveSlots[i]&4095];
        uintptr_t a=(uintptr_t)f->address,end=a+(kind?f->count*16u:f->count);
        if(f->epoch==fixupEpoch&&a<hi&&end>lo)f->epoch=0;
        if(f->epoch!=fixupEpoch){f->listed=0;liveSlots[i]=liveSlots[--liveCount];}
        else i++;
    }
}
extern void __real_portResetStructFixups(void);
extern void __real_portEvictStructFixupsInRange(const void*,size_t);
void __wrap_portResetStructFixups(void){nativeRenderWait();invalidateFixups();__real_portResetStructFixups();}
#ifdef SSB_BENCH
uint64_t native_evict_ticks[3];
extern unsigned long long nativeProfTick(void);
#define EVICT_TIMED(slot,call) do{unsigned long long t0_=nativeProfTick();call;native_evict_ticks[slot]+=nativeProfTick()-t0_;}while(0)
#else
#define EVICT_TIMED(slot,call) call
#endif
void __wrap_portEvictStructFixupsInRange(const void* p,size_t n){
    nativeRenderWait();
    EVICT_TIMED(0,invalidateFixupRange(p,n));
    EVICT_TIMED(1,__real_portEvictStructFixupsInRange(p,n));
}
static void fixAsset(const void* p,unsigned count,unsigned kind){
    unsigned hash=(((uintptr_t)p>>4)^(count*2654435761u))&4095;
    struct Fixup* f=&fixed[kind][hash];
    native_fix_calls++;
    if(f->epoch==fixupEpoch&&f->address==p&&f->count==count){native_fix_hits++;return;}
    if(kind)portRelocFixupVertexAtRuntime(p,count);else portRelocFixupTextureAtRuntime(p,count);
    uintptr_t base;size_t size;
    if(portRelocFindContainingFile(p,&base,&size)){
        unsigned listed=f->listed;
        *f=(struct Fixup){p,count,fixupEpoch,1};
        if(!listed)liveSlots[liveCount++]=(unsigned short)(kind<<12|hash);
    }
    else native_fix_outside++;
}
void nativeFixVertices(const void* p,unsigned n){fixAsset(p,n,1);}
void nativeFixTexture(const void* p,unsigned n){fixAsset(p,n,0);}
static uint16_t tlutColor(const uint8_t *q,unsigned i,int le)
{
    const uint8_t *p=q+i*2;
    return le?(uint16_t)(p[0]|(p[1]<<8)):(uint16_t)((p[0]<<8)|p[1]);
}
/* mode 0: bytes as N64 BE 5551. 1: each u16 swapped. 2: each u32 BSWAP32, then BE. */
static uint16_t tlutColorMode(const uint8_t *q,unsigned i,int mode)
{
    unsigned w;
    if(mode==1)return tlutColor(q,i,1);
    if(mode!=2)return tlutColor(q,i,0);
    w=(i*2)&~3u;
    if((i*2)&2)return (uint16_t)((q[w+1]<<8)|q[w]);
    return (uint16_t)((q[w+3]<<8)|q[w+2]);
}
static int tlutOpaqueCount(const uint8_t *q,int le)
{
    uint16_t c0=tlutColor(q,0,le);
    unsigned alpha1=0,i;
    if(!c0||(c0&1))return -1;
    for(i=1;i<16;i++)if(tlutColor(q,i,le)&1)alpha1++;
    return (int)alpha1;
}
/* Color 0 may legally be 0000. A usable LUT still has several opaque,
 * distinct 5551 entries; CI padding and all-zero gaps do not. */
static int tlutLooksLikePalette(const uint8_t *q, unsigned bytes)
{
    unsigned i,n,opaque_be=0,opaque_le=0,distinct_be=0,distinct_le=0,nonzero=0;
    uint16_t seen_be[16],seen_le[16];
    if(!q||bytes<32)return 0;
    n=bytes/2;if(n>16)n=16;
    for(i=0;i<32&&i<bytes;i++)if(q[i])nonzero=1;
    if(!nonzero)return 0;
    for(i=0;i<n;i++){
        uint16_t be=tlutColor(q,i,0),le=tlutColor(q,i,1);
        unsigned j;
        if(be&1)opaque_be++;
        if(le&1)opaque_le++;
        for(j=0;j<distinct_be;j++)if(seen_be[j]==be)break;
        if(j==distinct_be)seen_be[distinct_be++]=be;
        for(j=0;j<distinct_le;j++)if(seen_le[j]==le)break;
        if(j==distinct_le)seen_le[distinct_le++]=le;
    }
    return (opaque_be>=8&&distinct_be>=4)||(opaque_le>=8&&distinct_le>=4);
}
static int tlutScoreMode(const uint8_t *q,unsigned n,int mode)
{
    unsigned i,opaque=0,peach=0,cyan=0;
    /* Remix fighter palettes often use color 0 as skin, not a transparent
     * key. Count every 5551 LSB; peach 0xFEA5 vs cyan 0xA5FE is the
     * intern u16-swap fingerprint (Dr. Mario, Ebisumaru, Mad Piano). */
    for(i=0;i<n;i++){
        uint16_t c=tlutColorMode(q,i,mode);
        if(c&1)opaque++;
        if(c==0xFEA5||c==0xF5A5||c==0xFCC5||c==0xFE65)peach++;
        if(c==0xA5FE||c==0xA5F5||c==0xC5FC||c==0x65FE)cyan++;
    }
    return (int)opaque+(int)peach*3-(int)cyan*3;
}
const void *nativeFixTlutAddress(const void *addr, unsigned bytes)
{
    uintptr_t base=0;size_t size=0;
    const uint8_t *p;
    uintptr_t off;
    uint16_t c0be,c0le;
    if(!addr||bytes<32||!portRelocFindContainingFile(addr,&base,&size))return addr;
    p=addr;
    off=(uintptr_t)addr-base;
    c0be=(uint16_t)((p[0]<<8)|p[1]);
    c0le=(uint16_t)(p[0]|(p[1]<<8));
    /* Remix fighter palettes such as Dr. Mario's face LUT start with 0000.
     * Walking backward from those hits CI index data and paints the face blue. */
    if(tlutLooksLikePalette(p,bytes))return addr;
    if(c0be!=0&&c0le!=0)return addr;
    for(uintptr_t back=16;back<=0x400&&back<=off;back+=16){
        const uint8_t *q=(const uint8_t*)(base+(off-back));
        if(tlutOpaqueCount(q,1)>=12||tlutOpaqueCount(q,0)>=12)return q;
    }
    return addr;
}
/* Fast3D reads TLUTs as N64 BE 5551. Remix character files (Dr. Mario,
 * Ebisumaru, …) often intern palettes as LE u16s or as pass1 BSWAP32 words
 * and live outside reloc blobs, so nativeFixTexture never restores them.
 * Score the LOADTLUT copy as-is, after a u16 swap, and after BSWAP32; apply
 * a transform only when it beats the others by a clear opaque-LUT margin. */
void nativeFixTlutEndian(void *palette, unsigned bytes)
{
    uint8_t *p=palette;
    unsigned i,n;
    int score[3],best,mode,second;
    static unsigned logged;
    if(!p||bytes<4)return;
    n=bytes/2;
    if(n>64)n=64;
    score[0]=tlutScoreMode(p,n,0);
    score[1]=tlutScoreMode(p,n,1);
    score[2]=(bytes>=8)?tlutScoreMode(p,n,2):-1;
    best=score[0];mode=0;
    for(i=1;i<3;i++)if(score[i]>best){best=score[i];mode=(int)i;}
    second=-1;
    for(i=0;i<3;i++)if((int)i!=mode&&score[i]>second)second=score[i];
    if(logged<48){
        uint32_t sig=(uint32_t)tlutColorMode(p,0,0)<<16|tlutColorMode(p,1,0);
        static uint32_t seen[48];
        unsigned k;
        for(k=0;k<logged;k++)if(seen[k]==sig)break;
        if(k==logged){
            seen[logged]=sig;
            logged++;
            port_log("TLUT score be=%d u16=%d bswap32=%d best=%d mode=%d n=%u bytes=%u colors=%04x %04x %04x %04x %04x %04x %04x %04x\n",
                     score[0],score[1],score[2],best,mode,n,bytes,
                     tlutColorMode(p,0,0),tlutColorMode(p,1,0),tlutColorMode(p,2,0),tlutColorMode(p,3,0),
                     tlutColorMode(p,4,0),tlutColorMode(p,5,0),tlutColorMode(p,6,0),tlutColorMode(p,7,0));
        }
    }
    /* 16-colour skin LUTs often have fewer than 12 opaque entries. */
    if(mode==0||best<(int)(n/2)||best<second+2)return;
    if(mode==1){
        for(i=0;i+1<bytes;i+=2){
            uint8_t t=p[i];
            p[i]=p[i+1];
            p[i+1]=t;
        }
        return;
    }
    for(i=0;i+3<bytes;i+=4){
        uint8_t a=p[i],b=p[i+1];
        p[i]=p[i+3];p[i+1]=p[i+2];p[i+2]=b;p[i+3]=a;
    }
}
/* ram_image is stored as native u32s (pass1). Copy-restore N64 BE on dest only. */
void nativeFixRamImageCopy(void *dest, const void *src, unsigned bytes)
{
    uint8_t *p=dest;
    unsigned i;
    static unsigned logged;
    if(!dest||!src||bytes<4||!remix_ram_image_contains(src))return;
    for(i=0;i+3<bytes;i+=4){
        uint8_t a=p[i],b=p[i+1];
        p[i]=p[i+3];p[i+1]=p[i+2];p[i+2]=b;p[i+3]=a;
    }
    if(logged<16){
        logged++;
        port_log("TLUT ram_image copy bytes=%u first=%02x%02x%02x%02x\n",bytes,p[0],p[1],p[2],p[3]);
    }
}
void port_dl_range_register(const void*p,size_t n,const char*l) {
    nativeRenderWait();
    uintptr_t lo=(uintptr_t)p;
    if(!p||!n||lo+n<lo)return;
    cached.begin=cached.end=0;
    for(unsigned i=0;i<rangeCount;i++)if(ranges[i].begin==lo){ranges[i].end=lo+n;return;}
    if(rangeCount==4096)abort();
    ranges[rangeCount++]=(struct Range){lo,lo+n};
}
void port_dl_range_unregister(const void*p) {
    nativeRenderWait();
    cached.begin=cached.end=0;
    for(unsigned i=0;i<rangeCount;i++)if(ranges[i].begin==(uintptr_t)p){ranges[i]=ranges[--rangeCount];return;}
}
int port_dl_check_addr(uintptr_t p) {
    if(p>=cached.begin&&p+8<=cached.end)return 1;
    for(unsigned i=0;i<rangeCount;i++)if(p>=ranges[i].begin&&p+8<=ranges[i].end){cached=ranges[i];return 1;}
    return 0;
}
extern int portRelocFindFileIdAndBase(const void*,uintptr_t*);
static void describe(const char* tag,const void* p){
    uintptr_t base=(uintptr_t)p;int id=portRelocFindFileIdAndBase(p,&base);
    const uint32_t* w=p;
    if(port_dl_check_addr((uintptr_t)p))port_log("GFX %s at %p file=%d offset=0x%lx words=%08lx %08lx\n",tag,p,id,(unsigned long)((uintptr_t)p-base),(unsigned long)w[0],(unsigned long)w[1]);
}
static void fail(const char* why,uintptr_t value,const void* cmd) {
    if(cmd)describe("failure",cmd);
    port_log("GFX FAILURE %s value=%08lx command=%p depth=%u count=%u\n",why,(unsigned long)value,cmd,dlDepth,dlCommands);abort();
}
void* nativeResolveGfxAddress(uintptr_t word,const void* command,bool branch) {
    if(!word)return NULL;
    if(trustedContains(word))return (void*)word;
    void* ptr=portRelocTryResolvePointer(word);
    if(ptr)return ptr;
    /* Smash Remix display lists may name raw addresses in its RAM image. */
    if(word>=0x80000000u&&(ptr=portRelocResolveFallbackAddress(word)))return ptr;
    unsigned segment=word>>24;uintptr_t offset=word&0xffffff;
    if(segment==0x0e) {
        if(branch&&segments[segment])return (void*)(segments[segment]+offset);
        uintptr_t base=0;size_t size=0;
        if(portRelocFindContainingFile(command,&base,&size)&&offset<size)return (void*)(base+offset);
    }
    if(segment<16&&segments[segment]&&segment!=8)return (void*)(segments[segment]+offset);
    return (void*)word;
}
void nativeSetSegment(unsigned segment,uintptr_t base) {
    if(segment>=16)fail("segment",segment,native_current_dl);
    void* p=portRelocTryResolvePointer(base);
    segments[segment]=p?(uintptr_t)p:base;
}
void nativeDlFrameBegin(void) {
    dlDepth=dlCommands=0;native_stereo_backdrop=native_stereo_hud=0;
    extern volatile uint32_t ssb_frame_count;
    extern void portTextureCacheDeleteRange(const void*,size_t);
    if(native_test_dump_textures&&ssb_frame_count==850)portTextureCacheDeleteRange(NULL,0xffffffffu);
}
void native_dl_enter(void) {if(++dlDepth>64)fail("DL recursion",dlDepth,native_current_dl);}
void native_dl_leave(void) {dlDepth--;}
void native_dl_check(const void*p) {
    if(++dlCommands>500000 || !port_dl_check_addr((uintptr_t)p))fail("DL bounds",(uintptr_t)p,p);
}
int nativeTruncateDisplayList(unsigned opcode,const void* p) {
    uintptr_t base;size_t size;static unsigned logged;
    if(opcode<=0x0f||opcode>=0xd7||!portRelocFindContainingFile(p,&base,&size))return 0;
    if(logged<16){logged++;describe("truncated display list",p);}
    return 1;
}
void nativeUnknownOpcode(unsigned opcode,const void*p) {fail("unsupported opcode",opcode,p);}
void nativeRenderAssertion(const char* expression,int line,const void* p) {port_log("Renderer assertion line=%d expression=%s\n",line,expression);fail("assert",line,p);}
/* Runs for every triangle, so it has its own switch rather than following
 * general logging (which bench builds enable). */
volatile uint32_t native_test_combine_trace;
void nativeCombineTrace(uint32_t a,uint32_t b,uint32_t l,uint32_t h){
    if(!native_test_combine_trace)return;
    static uint32_t seen[256][4];static unsigned count;
    for(unsigned i=0;i<count;i++)if(seen[i][0]==a&&seen[i][1]==b&&seen[i][2]==l&&seen[i][3]==h)return;
    if(count==256)return;
    seen[count][0]=a;seen[count][1]=b;seen[count][2]=l;seen[count++][3]=h;
    port_log("COMBINE %08x %08x %08x %08x\n",a,b,l,h);
}
void nativeTextureLoadDiagnostic(unsigned tile,unsigned slot,unsigned bits,unsigned x,unsigned y,unsigned w,unsigned h,unsigned stride,unsigned bytes,unsigned pitch){port_log("TILE tile=%u slot=%u bits=%u origin=%u,%u size=%u,%u stride=%u bytes=%u pitch=%u\n",tile,slot,bits,x,y,w,h,stride,bytes,pitch);}
void nativeRenderDisplayList(void* dl) {
    static int initialized;
    if(!initialized){port_dl_range_register(&__text_start,(uintptr_t)&__end__-(uintptr_t)&__text_start,"native image");nativeRenderInit();initialized=1;}
    nativeRenderBegin();gfx_start_frame();gfx_run(dl);gfx_end_frame();nativeRenderCapture();
}
/* Scene arenas are recycled by the game thread; the renderer's texture cache
 * must not change under a frame that is still being translated. */
extern void __real_portTextureCacheDeleteRange(const void*,size_t);
void __wrap_portTextureCacheDeleteRange(const void* p,size_t n){nativeRenderWait();EVICT_TIMED(2,__real_portTextureCacheDeleteRange(p,n));}
void portResetPackedDisplayListCache(void) {} /* ARM32 Gfx and ROM commands both occupy eight bytes. */
void portPackedDisplayListCacheDeleteRange(const void*p,size_t n) {}
uint32_t native_game_width=320,native_game_height=240;
void GfxSetNativeDimensions(uint32_t w,uint32_t h) {
    nativeRenderWait();
    if(!((w==320&&h==240)||(w==640&&h==480)))fail("game dimensions",w,0);
    native_game_width=w;native_game_height=h;
}
void GfxSetTight4_3ScissorWindow(int enabled) {}
void GfxSetWidescreenFramebufferPersistence(int enabled) {}
int port_capture_register_fb_for_subrect(const void*p,unsigned n,float x,float y,float w,float h) {
    extern int nativeReadbackPhoto(void*,unsigned,float,float,float,float);
    extern void portTextureCacheDeleteRange(const void*,size_t);
    nativeRenderIdle(); /* reads back the last frame through citro3d */
    /* Mark any ROM texture words converted before replacing them with pixels. */
    nativeFixTexture(p,n);
    int result=nativeReadbackPhoto((void*)p,n,x,y,w,h);
    if(!result)portTextureCacheDeleteRange(p,n);
    return result;
}
void port_capture_release_all(void) {}
void portDiagArmImportCapture(int n) {}
