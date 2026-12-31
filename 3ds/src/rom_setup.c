/* First start of the public release: finds the player's Smash Remix 2.0.1 ROM in sdmc:/3ds/remix, checks it and
 * rebuilds the game data from it. Builds that carry the data themselves have no rom.patch and pass straight through. A build
 * that carries neither (package.py --empty) reads rom.patch from sdmc:/3ds/remix as well. */
#include "native_profile.h"
#include "rom_patch.h"
#include <3ds.h>
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>
#define ROM_DIR "sdmc:/3ds/remix"
#define PATCH_INSIDE "romfs:/rom.patch"
#define PATCH_CARD ROM_DIR "/rom.patch"
#define DATA_VERSION "/data.id"
static PrintConsole top,bottom;
static char romPath[320],message[512];

static int leave(void){hidScanInput();return !aptMainLoop()||(hidKeysHeld()&KEY_START);}
static void show(void){gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank();}
static void bar(const char* what,uint64_t done,uint64_t total,const char* detail){
    static uint64_t last;static int shown=-1;
    int percent=total?(int)(done*100/total):0;uint64_t now=osGetTime();
    if(percent==shown&&now-last<250)return;
    shown=percent;last=now;
    consoleSelect(&top);
    printf("\x1b[14;3H\x1b[37;1m%-44s\x1b[16;3H\x1b[33;1m[",what);
    for(int i=0;i<36;i++)putchar(i<percent*36/100?'#':' ');
    printf("] %3d%%\x1b[18;3H\x1b[0m%-44.44s",percent,detail?detail:"");show();
}
static int making(uint64_t done,uint64_t total,const char* file){bar("Building the game files...",done,total,file);return leave();}
static void header(void){
    consoleSelect(&top);consoleClear();
    printf("\n   \x1b[33;1mSMASH REMIX 3DS\x1b[0m\n   First start setup\n\n");
}
static void ask(const char* problem){
    header();
    printf("   \x1b[31;1m%s\x1b[0m\n\n"
        "   This game does not contain the original ROM.\n"
        "   Copy your own Smash Remix 2.0.1 ROM to the\n   SD card, in this folder:\n\n"
        "      \x1b[36;1m/3ds/remix/\x1b[0m\n\n"
        "   Any file name ending in .z64 works.\n"
        "   Size: 65,536,000 bytes.\n\n%s"
        "   \x1b[32;1mA\x1b[0m  look again       \x1b[32;1mSTART\x1b[0m  leave\n",problem,message);
    show();
}
static void credits(void){
    consoleSelect(&bottom);consoleClear();
    printf("\n \x1b[33;1mAI DISCLAIMER\x1b[0m\n"
        " Much of this port and its extra content\n was made with the help of AI (Claude).\n\n"
        " \x1b[33;1mFREE FAN PROJECT\x1b[0m\n"
        " Not made or endorsed by Nintendo, HAL\n Laboratory or the Smash Remix team.\n If you paid for this, you were cheated.\n\n"
        " \x1b[33;1mBUILT ON THE WORK OF\x1b[0m\n"
        " Nintendo and HAL Laboratory\n The Smash Remix team\n VetriTheRetri and the Smash 64 decomp\n"
        " JRickey (BattleShip)\n lucasliet (BattleShip Remix)\n 2gifts (3DS port)\n\n"
        " Full credits: tap the menu in the game,\n page CREDITS AND AI.\n");
    show();
}
/* 0 and romPath set when it is there. */
static int find(uint32_t size,uint32_t crc){
    int seen=0;message[0]=0;
    DIR* dir=opendir(ROM_DIR);
    for(struct dirent* d;dir&&(d=readdir(dir));){
        const char* ext=strrchr(d->d_name,'.');
        if(d->d_name[0]=='.'||!ext||(strcasecmp(ext,".z64")&&strcasecmp(ext,".n64")&&strcasecmp(ext,".v64")))continue;
        seen=1;snprintf(romPath,sizeof(romPath),ROM_DIR "/%s",d->d_name);
        FILE* f=fopen(romPath,"rb");if(!f)continue;
        uint8_t head[0x40]={0};size_t got=fread(head,1,sizeof(head),f);fseek(f,0,SEEK_END);uint32_t have=ftell(f);
        const char* why=NULL;
        if(got<sizeof(head)||head[0]!=0x80)why="is not a big-endian .z64 ROM";
        else if(have!=size)why=memcmp(head+0x20,"SMASH REMIX",11)?"is not a Smash Remix ROM":"is another Smash Remix version";
        else{
            uint8_t* buffer=malloc(262144);uint32_t sum=0,done=0;rewind(f);setvbuf(f,NULL,_IONBF,0);
            header();
            for(size_t n;buffer&&(n=fread(buffer,1,262144,f))>0;){
                sum=romPatchCrc(sum,buffer,n);done+=n;bar("Checking your ROM...",done,size,d->d_name);
                if(leave()){free(buffer);fclose(f);closedir(dir);return 2;}
            }
            free(buffer);
            if(sum==crc){fclose(f);closedir(dir);return 0;}
            why="is not an unchanged 2.0.1 ROM";
        }
        fclose(f);snprintf(message,sizeof(message),"   %.40s\n   %s.\n\n",d->d_name,why);
    }
    if(dir)closedir(dir);
    if(!seen)snprintf(message,sizeof(message),"   There is no ROM in that folder yet.\n\n");
    return 1;
}
static int exists(const char* path){FILE* f=fopen(path,"rb");if(f)fclose(f);return f!=NULL;}
static uint32_t storedId(const char* path){uint32_t v=0;FILE* f=fopen(path,"rb");if(f){if(fread(&v,4,1,f)!=1)v=0;fclose(f);}return v;}
int romSetupRun(const char* dataDir){
    uint32_t size=0,crc=0;uint64_t bytes=0;char stamp[160];
    const char* patch=PATCH_INSIDE;
    uint32_t id=romPatchId(patch,&size,&crc,&bytes);
    snprintf(stamp,sizeof(stamp),"%s" DATA_VERSION,dataDir);
    if(!id){
        if(exists("romfs:/reloc.pak")||exists(SSB_DATA_DIR "/reloc.pak"))return 0;
        patch=PATCH_CARD;id=romPatchId(patch,&size,&crc,&bytes);
        if(!id&&storedId(stamp))return 0;       /* built before; the patch is no longer needed */
    }
    if(id&&storedId(stamp)==id)return 0;
    mkdir(ROM_DIR,0777);mkdir(dataDir,0777);
    aptSetSleepAllowed(false);
    consoleInit(GFX_TOP,&top);consoleInit(GFX_BOTTOM,&bottom);credits();
    int result=1;const char* problem="Smash Remix 2.0.1 ROM needed";
    for(;;){
        int found=1;
        if(!id)id=romPatchId(patch,&size,&crc,&bytes);
        if(id)found=find(size,crc);
        else{
            problem="rom.patch needed";
            snprintf(message,sizeof(message),"   This build is empty: it also needs the file\n   rom.patch in that folder.\n\n");
        }
        if(found==2)break;
        if(!found){
            remove(stamp);header();
            printf("   ROM found. The game files are built once from\n   it; this takes a few minutes and about %u MB.\n\n"
                "   Please leave the console on.\n   Hold START to stop.\n",(unsigned)(bytes>>20)+1);
            struct statvfs disk;
            int e=!statvfs("sdmc:/",&disk)&&(uint64_t)disk.f_bavail*disk.f_frsize<bytes+(8<<20)?ROM_PATCH_WRITE:romPatchApply(patch,romPath,dataDir,making);
            if(!e){
                FILE* f=fopen(stamp,"wb");
                if(f){int ok=fwrite(&id,4,1,f)==1;if(!fclose(f)&&ok){result=0;break;}}
                e=ROM_PATCH_WRITE;
            }
            if(e==ROM_PATCH_STOPPED)break;
            problem=e==ROM_PATCH_WRITE?"The SD card is full or cannot be written":e==ROM_PATCH_MEMORY?"Not enough memory":"The files could not be built";
            snprintf(message,sizeof(message),"   Free about %u MB on the SD card and check it\n   for errors. (code %d)\n\n",(unsigned)(bytes>>20)+9,e);
        }
        ask(problem);problem="Smash Remix 2.0.1 ROM needed";
        while(aptMainLoop()){
            hidScanInput();uint32_t k=hidKeysDown();
            if(k&KEY_START)goto out;
            if(k&KEY_A)break;
            gspWaitForVBlank();
        }
        if(!aptMainLoop())break;
    }
out:
    if(!result){consoleSelect(&top);consoleClear();consoleSelect(&bottom);consoleClear();show();}
    gfxSetScreenFormat(GFX_TOP,GSP_BGR8_OES);gfxSetScreenFormat(GFX_BOTTOM,GSP_BGR8_OES);
    gfxSetDoubleBuffering(GFX_TOP,true);gfxSetDoubleBuffering(GFX_BOTTOM,true);
    aptSetSleepAllowed(true);
    return result;
}
