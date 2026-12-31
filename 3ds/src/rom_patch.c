/* rom.patch, all little endian:
 *   "SRXPATC2", id, ROM size, ROM CRC-32, files, packed files, bytes of: file table, copy commands, stored bytes, pictures
 *   packed files: ROM offset, size, unpacked size (VPK0). They follow the ROM in one address space; see also SWAPPED.
 *   file table: name length, name, size, CRC-32, bytes of its commands, bytes of its stored data
 *   copy commands: stored bytes to take, bytes to copy, signed distance from the end of the last copy (varints)
 *   pictures: bottom-ui.bin, decoded from sprites of the finished reloc.pak. See picture(). */
#include "rom_patch.h"
#include "vpk0.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#define WINDOWS 16
#define WINDOW 32768u
#define UNPACKED 6
#define OUTBUF 131072u
typedef struct {uint32_t magic[2],id,romSize,romCrc,files,packed,names,ops,lits,pictures;} Header;
typedef struct {uint32_t at,size,full;} Packed;
typedef struct {
    Header h;Packed* packed;uint32_t* base;uint8_t *names,*ops;
    FILE *patch,*rom,*out;
    uint8_t* window[WINDOWS];uint32_t windowAt[WINDOWS],windowUse[WINDOWS];
    uint8_t* unpacked[UNPACKED];uint32_t unpackedId[UNPACKED],unpackedUse[UNPACKED];
    uint32_t clock,crc,fill;uint8_t* buffer;uint8_t turned[1024];
    uint64_t done,total;const char* name;RomPatchProgress progress;
} Job;

uint32_t romPatchCrc(uint32_t crc,const void* data,unsigned n){
    static uint32_t table[256];
    if(!table[1])for(unsigned i=0;i<256;i++){uint32_t c=i;for(int k=0;k<8;k++)c=c>>1^(0xEDB88320u&-(c&1));table[i]=c;}
    const uint8_t* p=data;crc=~crc;while(n--)crc=table[(crc^*p++)&255]^crc>>8;return ~crc;
}
static int flush(Job* j){
    if(!j->fill)return 0;
    j->crc=romPatchCrc(j->crc,j->buffer,j->fill);
    if(fwrite(j->buffer,1,j->fill,j->out)!=j->fill)return ROM_PATCH_WRITE;
    j->done+=j->fill;j->fill=0;
    return j->progress&&j->progress(j->done,j->total,j->name)?ROM_PATCH_STOPPED:0;
}
static int put(Job* j,const uint8_t* p,uint32_t n){
    while(n){
        uint32_t k=OUTBUF-j->fill;if(k>n)k=n;
        memcpy(j->buffer+j->fill,p,k);j->fill+=k;p+=k;n-=k;
        if(j->fill==OUTBUF){int e=flush(j);if(e)return e;}
    }
    return 0;
}
static int stored(Job* j,uint32_t n){
    while(n){
        uint32_t k=OUTBUF-j->fill;if(k>n)k=n;
        if(fread(j->buffer+j->fill,1,k,j->patch)!=k)return ROM_PATCH_BAD_PATCH;
        j->fill+=k;n-=k;if(j->fill==OUTBUF){int e=flush(j);if(e)return e;}
    }
    return 0;
}
static int oldest(const uint32_t* use,int n){int b=0;for(int i=1;i<n;i++)if(use[i]<use[b])b=i;return b;}
/* Addresses from here on are the ROM with the bytes of each 32-bit word turned round. */
#define SWAPPED 0x40000000u
/* The bytes at an address, as many as lie together there. */
static const uint8_t* source(Job* j,uint32_t at,uint32_t* n,int* error){
    if(at>=SWAPPED){
        uint32_t skip=at&3,k=sizeof(j->turned);const uint8_t* s=source(j,(at-SWAPPED)&~3u,&k,error);
        if(!s||(at-SWAPPED)>=j->h.romSize){if(s)*error=ROM_PATCH_BAD_PATCH;return NULL;}
        for(uint32_t i=0;i<k;i++)j->turned[i^3]=s[i];
        if(*n>k-skip)*n=k-skip;
        return j->turned+skip;
    }
    if(at<j->h.romSize){
        uint32_t start=at/WINDOW*WINDOW;int w=-1;
        for(int i=0;i<WINDOWS;i++)if(j->windowUse[i]&&j->windowAt[i]==start)w=i;
        if(w<0){
            w=oldest(j->windowUse,WINDOWS);uint32_t k=j->h.romSize-start;if(k>WINDOW)k=WINDOW;
            if(fseek(j->rom,start,SEEK_SET)||fread(j->window[w],1,k,j->rom)!=k){j->windowUse[w]=0;*error=ROM_PATCH_BAD_ROM;return NULL;}
            j->windowAt[w]=start;
        }
        j->windowUse[w]=++j->clock;
        uint32_t end=start+WINDOW;if(end>j->h.romSize)end=j->h.romSize;
        if(*n>end-at)*n=end-at;
        return j->window[w]+(at-start);
    }
    uint32_t lo=0,hi=j->h.packed;
    while(hi-lo>1){uint32_t m=(lo+hi)/2;if(j->base[m]<=at)lo=m;else hi=m;}
    const Packed* p=&j->packed[lo];
    if(!j->h.packed||at-j->base[lo]>=p->full){*error=ROM_PATCH_BAD_PATCH;return NULL;}
    int u=-1;for(int i=0;i<UNPACKED;i++)if(j->unpacked[i]&&j->unpackedId[i]==lo)u=i;
    if(u<0){
        u=oldest(j->unpackedUse,UNPACKED);free(j->unpacked[u]);j->unpacked[u]=NULL;
        uint8_t *raw=malloc(p->size),*full=malloc(p->full);
        if(!raw||!full){free(raw);free(full);*error=ROM_PATCH_MEMORY;return NULL;}
        int ok=!fseek(j->rom,p->at,SEEK_SET)&&fread(raw,1,p->size,j->rom)==p->size&&vpk0_decode(raw,p->size,full,p->full)==p->full;
        free(raw);if(!ok){free(full);*error=ROM_PATCH_BAD_ROM;return NULL;}
        j->unpacked[u]=full;j->unpackedId[u]=lo;
    }
    j->unpackedUse[u]=++j->clock;
    uint32_t off=at-j->base[lo];if(*n>p->full-off)*n=p->full-off;
    return j->unpacked[u]+off;
}
static uint32_t varint(const uint8_t** p,const uint8_t* end){
    uint32_t v=0;for(int s=0;*p<end&&s<35;s+=7){uint8_t c=*(*p)++;v|=(uint32_t)(c&127)<<s;if(c<128)break;}return v;
}
static int commands(Job* j,const uint8_t* p,const uint8_t* end){
    uint32_t next=0;
    while(p<end){
        int e=stored(j,varint(&p,end));if(e)return e;
        uint32_t n=varint(&p,end);if(!n)continue;
        uint32_t z=varint(&p,end);next+=z>>1^-(z&1);
        while(n){
            uint32_t k=n;const uint8_t* s=source(j,next,&k,&e);if(!s)return e;
            if((e=put(j,s,k)))return e;
            next+=k;n-=k;
        }
    }
    return flush(j);
}
/* One strip of an N64 sprite as the bottom screen wants it: RGB565 and an alpha of 0 to 32. */
static uint32_t pixel(unsigned r,unsigned g,unsigned b,unsigned a){return (r>>3)<<11|(g>>2)<<5|b>>3|((a*32+127)/255)<<16;}
static uint32_t rgba16(const uint8_t* p){
    unsigned v=p[0]<<8|p[1],r=v>>11&31,g=v>>6&31,b=v>>1&31;
    return pixel(r<<3|r>>2,g<<3|g>>2,b<<3|b>>2,v&1?255:0);
}
static uint32_t rd32(const uint8_t* p){return p[0]|p[1]<<8|p[2]<<16|(uint32_t)p[3]<<24;}
/* Sprites: count; then width, height, strips (0: the pixels are stored); for each strip its place in reloc.pak, width and
 * height, format | size << 4 | swapped rows << 12, and the palette's place. */
static int pictures(Job* j,const char* pakName){
    uint8_t* recipe=malloc(j->h.pictures);FILE* pak=fopen(pakName,"rb");int e=ROM_PATCH_BAD_PATCH;
    uint32_t* image=NULL;uint8_t* raw=NULL;
    if(!recipe||!pak||fread(recipe,1,j->h.pictures,j->patch)!=j->h.pictures)goto out;
    const uint8_t *p=recipe,*end=recipe+j->h.pictures;
    uint32_t count=rd32(p);p+=4;
    uint32_t head[2]={0x31495542u,count};if((e=put(j,(uint8_t*)head,8)))goto out;
    uint32_t start=8+count*12;const uint8_t* q=p;
    for(uint32_t i=0;i<count;i++){
        if(q+12>end){e=ROM_PATCH_BAD_PATCH;goto out;}
        uint32_t w=rd32(q),h=rd32(q+4),n=rd32(q+8),d[3]={w,h,start};
        if((e=put(j,(uint8_t*)d,12)))goto out;
        start+=w*h*4;q+=12+(n?n*20:w*h*4);
    }
    for(uint32_t i=0;i<count;i++){
        uint32_t w=rd32(p),h=rd32(p+4),n=rd32(p+8),y=0;p+=12;
        if(!n){if(p+w*h*4>end){e=ROM_PATCH_BAD_PATCH;goto out;}if((e=put(j,p,w*h*4)))goto out;p+=w*h*4;continue;}
        free(image);image=calloc(w*h,4);if(!image){e=ROM_PATCH_MEMORY;goto out;}
        for(;n--;p+=20){
            if(p+20>end){e=ROM_PATCH_BAD_PATCH;goto out;}
            uint32_t at=rd32(p),sw=rd32(p+4),sh=rd32(p+8),kind=rd32(p+12),lutAt=rd32(p+16);
            unsigned bits=kind>>4&255,row=(sw*bits+7)/8,half=bits==32?8:4;uint8_t lut[512];
            uint32_t size=(sw*sh*bits+7)/8;
            free(raw);raw=calloc(1,size+16);if(!raw){e=ROM_PATCH_MEMORY;goto out;}
            if(fseek(pak,at,SEEK_SET)||fread(raw,1,size,pak)!=size||(lutAt&&(fseek(pak,lutAt,SEEK_SET)||fread(lut,1,512,pak)<32))){e=ROM_PATCH_BAD_ROM;goto out;}
            if(kind>>12&&(bits==32||(row>=8&&!(row&7))))for(uint32_t r=1;r<sh;r+=2)for(uint32_t x=0;x+half*2<=row;x+=half*2){
                uint8_t t[8],*a=raw+r*row+x;memcpy(t,a,half);memcpy(a,a+half,half);memcpy(a+half,t,half);}
            for(uint32_t yy=0;yy<sh&&y+yy<h;yy++)for(uint32_t x=0;x<sw&&x<w;x++){
                uint32_t k=yy*sw+x,c;unsigned v=bits==4?raw[k/2]>>(k&1?0:4)&15:bits==8?raw[k]:0;
                switch(kind&15){
                case 0:c=bits==16?rgba16(raw+k*2):pixel(raw[k*4],raw[k*4+1],raw[k*4+2],raw[k*4+3]);break;
                case 2:c=rgba16(lut+(v&255)*2);break;
                case 3:c=pixel((v>>4)*17,(v>>4)*17,(v>>4)*17,(v&15)*17);break;
                default:c=bits==4?pixel(v*17,v*17,v*17,v*17):pixel(v,v,v,v);
                }
                image[(y+yy)*w+x]=c;
            }
            y+=sh;
        }
        if((e=put(j,(uint8_t*)image,w*h*4)))goto out;
    }
    e=flush(j);
out:
    free(image);free(raw);free(recipe);if(pak)fclose(pak);return e;
}
static int readHeader(FILE* f,Header* h){return fread(h,sizeof(*h),1,f)==1&&!memcmp(h->magic,"SRXPATC2",8);}
uint32_t romPatchId(const char* patch,uint32_t* romSize,uint32_t* romCrc,uint64_t* outBytes){
    FILE* f=fopen(patch,"rb");Header h;uint32_t id=0;
    if(!f)return 0;
    if(readHeader(f,&h)){
        id=h.id;if(romSize)*romSize=h.romSize;if(romCrc)*romCrc=h.romCrc;
        if(outBytes){
            uint8_t* names=malloc(h.names);*outBytes=0;
            if(names&&!fseek(f,sizeof(h)+h.packed*12,SEEK_SET)&&fread(names,1,h.names,f)==h.names)
                for(const uint8_t* p=names;p+17<=names+h.names;p+=17+p[0])*outBytes+=rd32(p+1+p[0]);
            free(names);
        }
    }
    fclose(f);return id;
}
static void folders(char* path,unsigned from){
    for(char* c=path+from;*c;c++)if(*c=='/'){*c=0;mkdir(path,0777);*c='/';}
}
int romPatchApply(const char* patch,const char* rom,const char* outDir,RomPatchProgress progress){
    Job* j=calloc(1,sizeof(*j));if(!j)return ROM_PATCH_MEMORY;
    int e=ROM_PATCH_BAD_PATCH;char path[256],name[64];
    j->progress=progress;j->name=name;
    j->patch=fopen(patch,"rb");j->rom=fopen(rom,"rb");
    if(!j->patch||!readHeader(j->patch,&j->h))goto out;
    if(!j->rom){e=ROM_PATCH_BAD_ROM;goto out;}
    j->packed=malloc(j->h.packed*12+1);j->base=malloc(j->h.packed*4+4);j->names=malloc(j->h.names);j->ops=malloc(j->h.ops);j->buffer=malloc(OUTBUF);
    int short_=!j->packed||!j->base||!j->names||!j->ops||!j->buffer;
    for(int i=0;i<WINDOWS;i++)if(!(j->window[i]=malloc(WINDOW)))short_=1;
    if(short_){e=ROM_PATCH_MEMORY;goto out;}
    if(fread(j->packed,12,j->h.packed,j->patch)!=j->h.packed||fread(j->names,1,j->h.names,j->patch)!=j->h.names||fread(j->ops,1,j->h.ops,j->patch)!=j->h.ops)goto out;
    uint32_t at=j->h.romSize;for(uint32_t i=0;i<j->h.packed;i++){j->base[i]=at;at+=j->packed[i].full;}
    const uint8_t *n=j->names,*op=j->ops;
    for(uint32_t i=0;i<j->h.files;i++)j->total+=rd32(n+1+n[0]),n+=17+n[0];
    n=j->names;snprintf(path,sizeof(path),"%s/",outDir);folders(path,(unsigned)(strrchr(outDir,'/')?strrchr(outDir,'/')-outDir:0)+1);
    for(uint32_t i=0;i<j->h.files;i++,n+=17+n[0]){
        const uint8_t* q=n+1+n[0];unsigned len=n[0]<63?n[0]:63;
        memcpy(name,n+1,len);name[len]=0;snprintf(path,sizeof(path),"%s/%s",outDir,name);folders(path,strlen(outDir)+1);
        j->out=fopen(path,"wb");if(!j->out){e=ROM_PATCH_WRITE;goto out;}
        setvbuf(j->out,NULL,_IONBF,0);j->crc=0;
        if(rd32(q+8))e=commands(j,op,op+rd32(q+8));
        else{char pak[256];snprintf(pak,sizeof(pak),"%s/reloc.pak",outDir);e=pictures(j,pak);}
        op+=rd32(q+8);
        if(fclose(j->out)&&!e)e=ROM_PATCH_WRITE;
        j->out=NULL;
        if(!e&&j->crc!=rd32(q+4))e=ROM_PATCH_BAD_ROM;
        if(e)goto out;
    }
    e=ROM_PATCH_OK;
out:
    if(j->out)fclose(j->out);
    if(j->patch)fclose(j->patch);
    if(j->rom)fclose(j->rom);
    for(int i=0;i<WINDOWS;i++)free(j->window[i]);
    for(int i=0;i<UNPACKED;i++)free(j->unpacked[i]);
    free(j->packed);free(j->base);free(j->names);free(j->ops);free(j->buffer);free(j);return e;
}
