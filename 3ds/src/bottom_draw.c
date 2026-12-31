/* CPU compositor. Original sprites are cached once; no PICA state, texture
 * uploads, scene-arena pointers, or filesystem reads occur during drawing. */
#include "native_bottom.h"
#include "bottom_art_ids.h"
#include "native_perf.h"
#include "native_controls.h"
#include "port_menu_bridge.h"
#include "native_prompts.h"
#include "native_spinner.h"
#include <math.h>
#include "bottom_remix_portraits.h"
#include "remix/remix_added_fighters.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define RGB(r,g,b) ((((r)>>3)<<11)|(((g)>>2)<<5)|((b)>>3))
static const uint16_t paper=RGB(244,237,213),gold=RGB(248,198,62),muted=RGB(167,165,151);
static const uint16_t panel=RGB(41,41,37),panelAlt=RGB(35,35,32),panelEdge=RGB(61,58,49),panelOn=RGB(84,68,32),panelOff=RGB(58,57,51);
static const uint16_t colors[4]={RGB(235,68,63),RGB(75,140,235),RGB(241,190,43),RGB(65,188,105)};
static const char* names[12]={"MARIO","FOX","DONKEY KONG","SAMUS","LUIGI","LINK","YOSHI","C. FALCON","KIRBY","PIKACHU","JIGGLYPUFF","NESS"};
static const char* stages[9]={"PEACH'S CASTLE","SECTOR Z","KONGO JUNGLE","PLANET ZEBES","HYRULE CASTLE","YOSHI'S ISLAND","DREAM LAND","SAFFRON CITY","MUSHROOM KINGDOM"};
typedef struct {uint32_t w,h,offset;} Art;
typedef struct {uint16_t color;uint8_t alpha,pad;} Pixel;
static unsigned char* art;
static Art* sprites;
static uint16_t* canvas;
static uint16_t backdrop[320*240];
static unsigned backdropReady;
static uint16_t blend(uint16_t a,uint16_t b,unsigned alpha){
    unsigned rb=(((a&0xf81f)*alpha+(b&0xf81f)*(32-alpha))>>5)&0xf81f;
    unsigned g=(((a&0x07e0)*alpha+(b&0x07e0)*(32-alpha))>>5)&0x07e0;return rb|g;
}
static void pixel(int x,int y,uint16_t c,unsigned a){
    if((unsigned)x<320&&(unsigned)y<240){uint16_t* p=canvas+x*240+239-y;*p=a>=32?c:blend(c,*p,a);}
}
static void rect(int x,int y,int w,int h,uint16_t c){
    int ex=x+w,ey=y+h;if(x<0)x=0;if(y<0)y=0;if(ex>320)ex=320;if(ey>240)ey=240;
    for(int xx=x;xx<ex;xx++){uint16_t* p=canvas+xx*240+240-ey;for(int yy=y;yy<ey;yy++)*p++=c;}
}
static void image(unsigned id,int x,int y,int w,int h,int tint,unsigned opacity){
    if(!art||id>=BART_COUNT||w<=0||h<=0)return;
    const Art* s=&sprites[id];const Pixel* pixels=(const Pixel*)(art+s->offset);
    unsigned cols[320];if(w>320)w=320;
    for(int xx=0;xx<w;xx++)cols[xx]=xx*s->w/w;
    for(int yy=0;yy<h;yy++)for(int xx=0;xx<w;xx++){
        Pixel p=pixels[(yy*s->h/h)*s->w+cols[xx]];unsigned a=p.alpha*opacity/32;
        if(a)pixel(x+xx,y+yy,tint<0?p.color:tint,a);
    }
}
int nativeBottomArtInit(const char* path){
    FILE* f=fopen(path,"rb");if(!f)return 0;
    fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);
    if(n<8+BART_COUNT*12||n>1024*1024){fclose(f);return 0;}
    art=malloc(n);if(!art){fclose(f);return 0;}
    int ok=fread(art,1,n,f)==(size_t)n;fclose(f);
    if(!ok||memcmp(art,"BUI1",4)||*(uint32_t*)(art+4)!=BART_COUNT)goto bad;
    sprites=(Art*)(art+8);
    for(unsigned i=0;i<BART_COUNT;i++){
        Art* a=&sprites[i];if(!a->w||!a->h||a->w>320||a->h>240||a->offset>n||a->w*a->h*4>(unsigned)n-a->offset)goto bad;
    }
    backdropReady=0;return 1;
bad:free(art);art=NULL;sprites=NULL;return 0;
}
void nativeBottomArtExit(void){free(art);art=NULL;sprites=NULL;backdropReady=0;}
static unsigned glyph(unsigned ch){
    if(ch>='a'&&ch<='z')ch-=32;
    if(ch>='A'&&ch<='Z')return BART_FONT_A+ch-'A';
    if(ch>='0'&&ch<='9')return BART_FONT_0+ch-'0';
    if(ch=='%')return BART_FONT_PERCENT;if(ch=='.')return BART_FONT_PERIOD;
    if(ch=='\'')return BART_FONT_APOSTROPHE;return BART_COUNT;
}
static int advance(unsigned ch,int h){
    if(ch=='.'||ch=='\''||ch==','||ch=='!'||ch=='('||ch==')')return h/3+1;
    unsigned id=glyph(ch);if(ch==' ')return h/2;
    return id<BART_COUNT&&sprites?(sprites[id].w*h+sprites[id].h/2)/sprites[id].h+1:h/2+1;
}
static int width(const char* s,int h){int n=0;if(!s)return 0;for(;*s;s++)n+=advance((unsigned char)*s,h);return n?n-1:0;}
static void text(int x,int y,const char* s,int h,uint16_t c){
    if(!s)return;
    for(;*s;s++){
        unsigned ch=(unsigned char)*s,id=glyph(ch);int w=advance(ch,h)-1;
        if(ch=='.')rect(x,y+h-(h/5+1),h/5+1,h/5+1,c);
        else if(ch==',')rect(x+w/2,y+h-h/4,h/5+1,h/5+1,c);
        else if(ch=='\'')rect(x,y,h/5+1,h/3+1,c);
        else if(ch=='!'){int bw=w>2?w/2:w;rect(x+bw,y,1,h-h/4,c);rect(x+bw,y+h-1,1,1,c);}
        else if(ch=='('||ch==')'){
            for(int i=1;i<h-1;i++){int mid=(h-1)/2;int off=i<mid?(mid-i-1)/2:(i-mid)/2;if(off>w-1)off=w-1;
                int px=ch=='('?x+off:x+w-1-off;pixel(px,y+i,c,32);}
        }
        else if(ch=='?'){int qw=w>2?w-1:1;rect(x,y+h/6,qw,1,c);rect(x+qw-1,y+h/6+1,1,h/4,c);
            rect(x+(qw>2?qw/2:0),y+h/6+1+h/4,1,h/5+1,c);rect(x+(qw>2?qw/2:0),y+h-2,1,1,c);}
        else if(ch=='&'){rect(x,y+h/2,w,1,c);rect(x+w/2,y,1,h,c);}
        else if(ch=='<'||ch=='>'){
            int half=h/2?h/2:1,cw=w>1?w-1:1;
            for(int i=0;i<h;i++){int d=i<half?i:h-1-i;if(d>half)d=half;
                int px=ch=='>'?x+d*cw/half:x+cw-d*cw/half;pixel(px,y+i,c,32);}
        }
        else if(ch=='='){rect(x,y+h*3/8,w,1,c);rect(x,y+h*5/8,w,1,c);}
        else if(ch=='_')rect(x,y+h-1,w,1,c);
        else if(ch==';'){rect(x+1,y+h/4,2,2,c);rect(x+1,y+3*h/4,2,2,c);rect(x+1,y+h-2,1,2,c);}
        else if(id<BART_COUNT){image(id,x+1,y+1,w,h,0,24);image(id,x,y,w,h,c,32);}
        else if(ch==':'){rect(x+1,y+h/4,2,2,c);rect(x+1,y+3*h/4,2,2,c);}
        else if(ch=='-'||ch=='+'){rect(x,y+h/2,w,1,c);if(ch=='+')rect(x+w/2,y+h/4,1,h/2+1,c);}
        else if(ch=='/')for(int i=0;i<h;i++)pixel(x+w-1-i*w/h,y+i,c,32);
        x+=w+1;
    }
}
static void fit(int x,int y,const char* s,int h,int maxw,uint16_t c){while(h>6&&width(s,h)>maxw)h--;text(x,y,s,h,c);}
static void right(int x,int y,const char* s,int h,uint16_t c){text(x-width(s,h),y,s,h,c);}
static void center(int x,int y,const char* s,int h,uint16_t c){text(x-width(s,h)/2,y,s,h,c);}
static void plate(int x,int y,int w,int h,uint16_t c){
    rect(x,y,w,h,c);rect(x,y,w,1,RGB(127,122,108));rect(x,y,1,h,RGB(98,94,85));
    rect(x+w-1,y+1,1,h-1,RGB(12,12,12));rect(x+1,y+h-1,w-1,1,RGB(8,8,8));
}
static unsigned fighterArt(unsigned c){return c==13?0:c==26?2:c>=14&&c<26?c-14:c;}
static const char* remixNames[]={
    "MARIO","FOX","DONKEY KONG","SAMUS","LUIGI","LINK","YOSHI","C. FALCON","KIRBY","PIKACHU","JIGGLYPUFF","NESS",
    "MASTER HAND","METAL MARIO",
    "POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON",
    "GIANT DK","RANDOM","SELECT",
    "FALCO","GANONDORF","YOUNG LINK","DR. MARIO","WARIO","DARK SAMUS",
    "E. LINK","J. SAMUS","J. NESS","LUCAS","J. LINK","J. FALCON","J. FOX","J. MARIO","J. LUIGI","J. DK",
    "E. PIKACHU","J. PUFF","E. PUFF","J. KIRBY","J. YOSHI","J. PIKA","E. SAMUS",
    "BOWSER","GIGA BOWSER","MAD PIANO","WOLF","CONKER","MEWTWO","MARTH","SONIC","SANDBAG","SUPER SONIC",
    "SHEIK","MARINA","DEDEDE","GOEMON","PEPPY","SLIPPY","BANJO","METAL LUIGI","EBISUMARU","DRAGON KING",
    "CRASH","PEACH","ROY","DR. LUIGI","LANKY",
    "POLYGON","POLYGON","POLYGON","POLYGON","TIFA","GEX","BRIAN","SHANTAE","POLYGON","POLYGON",
    "POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","POLYGON","PICHU",
    "YOUNG ZELDA","GILBERT","CLOUD"
};
_Static_assert(sizeof remixNames/sizeof remixNames[0]==BOTTOM_REMIX_FKIND_COUNT,"remixNames");
static const char* fighterName(unsigned c){
    if(c<BOTTOM_REMIX_FKIND_COUNT&&remixNames[c])return remixNames[c];
    if(c==12)return "MASTER HAND";
    if(c==13)return "METAL MARIO";
    if(c==26)return "GIANT DK";
    if(c>=14&&c<26)return "POLYGON";
    return c<12?names[c]:"SELECT";
}
static unsigned portraitId(unsigned c){
    if(c<BOTTOM_REMIX_FKIND_COUNT){unsigned id=kBottomRemixPortrait[c];if(id<BART_COUNT)return id;}
    unsigned a=fighterArt(c);return a<12?BART_PORTRAIT_MARIO+a:BART_COUNT;
}
static unsigned stockId(unsigned c){
    unsigned p=portraitId(c);
    if(p>=BART_PORTRAIT_MARIO&&p<=BART_PORTRAIT_NESS)return BART_STOCK_MARIOMODEL+(p-BART_PORTRAIT_MARIO);
    return BART_COUNT;
}
static void background(void){
    if(backdropReady){memcpy(canvas,backdrop,sizeof(backdrop));return;}
    rect(0,0,320,240,RGB(29,29,27));
    if(art){Art* s=&sprites[BART_STONE];for(unsigned x=0;x<320;x+=s->w)for(unsigned y=0;y<240;y+=s->h)image(BART_STONE,x,y,s->w,s->h,-1,4);}
    memcpy(backdrop,canvas,sizeof(backdrop));backdropReady=1;
}
static void header(const char* title,const char* side){
    rect(0,0,320,29,RGB(24,24,22));rect(0,29,320,2,gold);
    for(int y=0;y<29;y++)rect(0,y,5+(28-y)/4,1,RGB(165,41,34));
    fit(18,9,title,12,214,paper);if(side&&*side)right(309,10,side,10,gold);
}
static void footer(unsigned fps,unsigned wide,unsigned page){
    static const int x[3]={5,108,211};int back=page==BOTTOM_CONTROLS||page==BOTTOM_GUIDE||page==BOTTOM_SPINNER;
    for(unsigned i=0;i<3;i++)plate(x[i],212,104,25,page==i+1?RGB(84,68,32):RGB(53,52,46));
    char b[24];snprintf(b,sizeof(b),fps?"%u.%u FPS":"--.- FPS",fps/10,fps%10);
    center(57,221,b,8,page==BOTTOM_PERFORMANCE?gold:paper);
    center(160,221,wide?"VIEW: WIDE":"VIEW: 4:3",8,paper);
    center(263,221,back?"BACK":"CONTROLS",8,back?gold:paper);
}
unsigned nativeBottomHit(unsigned x,unsigned y){return x>=320||y<212||y>=240?BOTTOM_NONE:x<108?BOTTOM_PERFORMANCE:x<212?BOTTOM_DISPLAY:BOTTOM_CONTROLS;}
unsigned nativeBottomControlsHit(unsigned x,unsigned y){
    if(x<8||x>=312)return BOTTOM_NONE;
    return y>=40&&y<90?BOTTOM_TAP_JUMP:y>=98&&y<148?BOTTOM_CSTICK:y>=166&&y<196?BOTTOM_GUIDE:BOTTOM_NONE;
}
static void damage(int x,int y,unsigned n,int h,unsigned hp,int dim){
    char b[16];snprintf(b,sizeof(b),"%u",n>999?999:n);int total=0;
    for(const char* s=b;*s;s++){Art* a=&sprites[BART_DAMAGE_0+*s-'0'];total+=a->w*h/a->h;}
    int ph=h*2/3,pw=sprites[BART_DAMAGE_PERCENT].w*ph/sprites[BART_DAMAGE_PERCENT].h;
    total+=hp?width("HP",10)+2:pw;x-=total;
    int tint=dim?muted:(hp?n<=50:n>=150)?RGB(245,93,76):(hp?n<=100:n>=100)?gold:paper;
    for(const char* s=b;*s;s++){unsigned id=BART_DAMAGE_0+*s-'0';Art* a=&sprites[id];int w=a->w*h/a->h;
        image(id,x+1,y+1,w,h,0,32);image(id,x,y,w,h,tint,32);x+=w;}
    if(hp)text(x+2,y+h-10,"HP",10,paper);else image(BART_DAMAGE_PERCENT,x,y+h-ph,pw,ph,tint,32);
}
static const char* playerName(const NativeBottomPlayer* p){
    const RemixSkin* skin=remixSkin((int)p->character,(int)p->costume);
    return skin?skin->winner_name:fighterName(p->character);
}
static unsigned playerPortrait(const NativeBottomPlayer* p){
    return remixSkin((int)p->character,(int)p->costume)?(p->costume==1?BART_SKIN_GOOGLE:BART_SKIN_MICROSOFT):portraitId(p->character);
}
static void card(int x,int y,int w,int h,const NativeBottomPlayer* p,unsigned slot,unsigned page,unsigned training){
    unsigned active=p->kind<2,pid=playerPortrait(p),sid=stockId(p->character),valid=pid<BART_COUNT;
    int out=page==BOTTOM_BATTLE&&p->stock_limited&&!p->stocks;
    uint16_t color=active?colors[p->color%4]:muted;
    plate(x,y,w,h,active?RGB(54,54,48):RGB(36,36,33));
    rect(x+1,y+1,w-2,18,active?blend(color,RGB(15,15,14),15):RGB(47,47,43));
    rect(x+1,y+19,w-2,1,color);char b[48];
    if(active&&page==BOTTOM_BATTLE&&p->combo_hits>=2){
        snprintf(b,sizeof(b),"%u HIT COMBO",p->combo_hits);fit(x+7,y+6,b,9,w-34,p->combo_active?gold:paper);
    }else fit(x+7,y+6,active?playerName(p):"NO ENTRY",9,w-42,out?muted:paper);
    snprintf(b,sizeof(b),"%uP",slot+1);right(x+w-6,y+6,b,9,color);
    if(!active){center(x+w/2,y+38,"CLOSED",10,muted);return;}
    int large=w>200,pw=45,ph=43,px=x+6,py=y+25;
    if(valid)image(pid,px,py,pw,ph,-1,out?11:32);
    else{image(BART_LOGO,px,py,pw,ph,muted,24);}
    int tx=x+pw+13;
    if(page==BOTTOM_BATTLE&&art){
        if(out)right(x+w-9,y+29,"OUT",18,muted);
        else damage(x+w-8,y+25,p->damage,large?34:27,p->character==12,0);
    }else if(page==BOTTOM_RESULTS){
        static const char* ranks[]={"","1ST","2ND","3RD","4TH"};
        right(x+w-8,y+27,ranks[p->place<=4?p->place:0],large?24:18,p->place==1?gold:paper);
    }else if(page==BOTTOM_SELECT&&!p->ready&&p->character!=~0u){
        const char* hover=playerName(p);
        fit(tx,y+28,(hover&&strcmp(hover,"SELECT")!=0)?hover:"CHOOSING",large?15:10,w-(tx-x)-7,gold);
    }else{
        fit(tx,y+28,p->ready?"READY":"CHOOSING",large?15:10,w-(tx-x)-7,p->ready?gold:muted);
    }
    if(page==BOTTOM_BATTLE&&p->stock_limited){
        unsigned n=p->stocks;int cy=y+h-15;
        if(sid<BART_COUNT&&n<=5&&n>0){for(unsigned i=0;i<n;i++)image(sid,tx+i*13,cy-1,11,11,-1,32);}
        else{snprintf(b,sizeof(b),"STOCK %u",n);text(tx,cy,b,8,out?muted:paper);}
    }else if(page==BOTTOM_BATTLE&&!training||page==BOTTOM_RESULTS){
        snprintf(b,sizeof(b),"KO %d / FALL %d",p->kos,p->falls);fit(tx,y+h-14,b,8,w-(tx-x)-5,muted);
    }else{
        snprintf(b,sizeof(b),p->kind==1?"CPU LV %u":"HUMAN",p->level);text(tx,y+h-15,b,8,paper);
    }
}
static const char* menuTitle(unsigned scene){
    switch(scene){case 7:return "SMASH REMIX";case 8:return "1P MODE";case 9:return "VS MODE";
    case 10:return "VS OPTIONS";case 11:return "ITEM SWITCH";case 13:return "CHALLENGER";
    case 25:return "VS RECORDS";case 26:return "CHARACTER DATA";case 56:return "STAFF ROLL";
    case 57:return "OPTIONS";case 58:return "DATA";case 59:return "SOUND TEST";
    default:return "SMASH REMIX";}
}
static void controls(void){
    header("CONTROL OPTIONS","1P");
    plate(8,40,304,50,RGB(39,39,35));
    text(18,49,"TAP JUMP",12,paper);right(302,49,native_tap_jump_disabled?"OFF":"ON",12,gold);
    text(18,73,native_tap_jump_disabled?"X / Y JUMP. UP DOES NOT JUMP.":"CIRCLE PAD UP OR X / Y TO JUMP.",8,muted);
    plate(8,98,304,50,RGB(39,39,35));
    text(18,107,"C-STICK",12,paper);right(302,107,nativeCstickModeName(),12,gold);
    static const char* const cstickHelp[CSTICK_MODE_COUNT]={"SMASH ATTACKS. AERIALS IN THE AIR.","TILT ATTACKS. AERIALS IN THE AIR.","JUMP. A QUICK FLICK IS A SHORT HOP."};
    text(18,131,cstickHelp[native_cstick_mode],8,muted);
    plate(8,166,304,30,RGB(39,39,35));center(160,175,"BUTTON GUIDE",10,paper);
    center(160,201,"TAP AN OPTION TO CHANGE. AUTO SAVED.",7,muted);
}
static void guide(void){
    header("HOW TO PLAY","NEW 3DS");
    const char* key[]={"CIRCLE PAD","A","B","X / Y","L / R","ZL / ZR","D-PAD UP","START","D-PAD","SELECT"};
    const char* action[]={native_tap_jump_disabled?"MOVE":"MOVE / JUMP","ATTACK","SPECIAL","JUMP","SHIELD","GRAB","TAUNT","PAUSE","CSS COLOR","OPTIONS"};
    plate(8,40,304,160,RGB(39,39,35));
    for(unsigned i=0;i<10;i++){int y=47+i*15;text(14,y,key[i],8,gold);text(108,y,action[i],8,paper);}
    int gw,gh;nativePromptGuideSize(&gw,&gh);
    int gx=194,gy=40+(160-gh)/2;
    for(int yy=0;yy<gh;yy++)for(int xx=0;xx<gw;xx++){
        uint16_t c;unsigned a;nativePromptGuideTexel(xx,yy,&c,&a);
        if(a)pixel(gx+xx,gy+yy,c,a>32?32:a);
    }
}
static void performance(unsigned fps,unsigned reports,unsigned errors){
    header("PERFORMANCE","LIVE");char b[64];
    snprintf(b,sizeof(b),"%u.%u FPS",fps/10,fps%10);center(160,47,b,22,paper);
    const char* labels[]={"CPU RENDER","PREVIOUS GPU","BOTTOM SCREEN","DRAW CALLS"};
    float values[]={native_perf_render.submit_ms,native_perf_render.gpu_previous_ms,native_bottom_last_ms,0};
    for(unsigned i=0;i<4;i++){int y=83+i*20;text(17,y,labels[i],9,muted);
        if(i==3)snprintf(b,sizeof(b),"%u",native_perf_render.draw_calls);else snprintf(b,sizeof(b),"%.2f MS",values[i]);
        right(303,y,b,9,paper);}
    snprintf(b,sizeof(b),errors?"REPORT WRITE FAILED":"REPORTS SAVED: %u",reports);text(17,172,b,9,errors?colors[0]:gold);
    text(17,190,"LATEST 8 MATCHES KEPT ON SD",8,muted);
}
/* The spinner is drawn once as a picture, a byte per pixel: colour in the high half, cover in the low half.
 * Each frame turns that picture; a fast one fades into the rings that its colours make when they turn. */
#define SPIN_D (SPINNER_R*2)
enum {SPIN_NONE,SPIN_BODY,SPIN_EDGE,SPIN_RED,SPIN_BLUE,SPIN_GOLD,SPIN_METAL,SPIN_SHINE,SPIN_DARK,SPIN_CAP,SPIN_COLORS};
static const uint8_t spinRgb[SPIN_COLORS][3]={{0,0,0},{62,64,74},{34,35,42},{235,68,63},{75,140,235},{248,198,62},{178,182,190},{232,235,240},{26,26,28},{84,68,32}};
static uint8_t* spinPicture;            /* SPIN_D*SPIN_D, then the distance from the middle for a quarter */
static uint16_t spinRing[SPINNER_R+1];static uint8_t spinRingCover[SPINNER_R+1];
static float smooth(float a,float b,float k){float h=k-fabsf(a-b);if(h<0)h=0;return (a<b?a:b)-h*h/(k*4);}
static int spinnerPicture(void){
    if(spinPicture)return 1;
    spinPicture=malloc(SPIN_D*SPIN_D+SPINNER_R*SPINNER_R);if(!spinPicture)return 0;
    uint8_t* dist=spinPicture+SPIN_D*SPIN_D;
    uint32_t* sum=calloc((SPINNER_R+1)*5,sizeof(*sum));
    static const float lobe[3][2]={{0,-49},{42.435f,24.5f},{-42.435f,24.5f}};
    for(int y=0;y<SPIN_D;y++)for(int x=0;x<SPIN_D;x++){
        float px=x-SPINNER_R+0.5f,py=y-SPINNER_R+0.5f,r=sqrtf(px*px+py*py),near=1e9f,body=r-25;int which=0;
        for(int i=0;i<3;i++){
            float dx=px-lobe[i][0],dy=py-lobe[i][1],d=sqrtf(dx*dx+dy*dy);
            if(d<near){near=d;which=i;}
            body=smooth(body,d-26,16);
        }
        float cover=0.5f-body;cover=cover<0?0:cover>1?1:cover;
        int c=body>-2.5f?SPIN_EDGE:SPIN_BODY;
        if(near<22)c=near>17?SPIN_RED+which:near>15.5f?SPIN_EDGE:near>8?(near>11&&near<13?SPIN_SHINE:SPIN_METAL):SPIN_DARK;
        if(r<22)c=r>20.5f?SPIN_EDGE:r>17?SPIN_METAL:SPIN_CAP;
        if(r<16&&art){
            const Art* s=&sprites[BART_LOGO];int u=(int)((px+14)*s->w/28),v=(int)((py+14)*s->h/28);
            if(px>-14&&px<14&&py>-14&&py<14&&((const Pixel*)(art+s->offset))[v*s->w+u].alpha>15)c=SPIN_GOLD;
        }
        int a=(int)(cover*15+0.5f);
        spinPicture[y*SPIN_D+x]=a?c<<4|a:0;
        int k=(int)r;
        if(x>=SPINNER_R&&y>=SPINNER_R)dist[(y-SPINNER_R)*SPINNER_R+x-SPINNER_R]=k>SPINNER_R?SPINNER_R:k;
        if(sum&&k<=SPINNER_R){uint32_t* q=sum+k*5;for(int i=0;i<3;i++)q[i]+=spinRgb[c][i]*a;q[3]+=a;q[4]++;}
    }
    for(int k=0;sum&&k<=SPINNER_R;k++){
        uint32_t* q=sum+k*5;if(!q[3])continue;
        spinRing[k]=RGB(q[0]/q[3],q[1]/q[3],q[2]/q[3]);spinRingCover[k]=q[3]*32/(q[4]*15);
    }
    free(sum);return 1;
}
static void spinnerNumber(int y,const char* label,unsigned value,int h){
    char b[16];snprintf(b,sizeof(b),"%u",value);
    text(196,y,label,8,muted);fit(196,y+12,b,h,118,paper);
}
void nativeBottomDrawSpinner(uint16_t* target,int numbers){
    canvas=target;
    uint16_t color[SPIN_COLORS];
    for(int i=0;i<SPIN_COLORS;i++)color[i]=RGB(spinRgb[i][0],spinRgb[i][1],spinRgb[i][2]);
    if(numbers){
        for(int x=192;x<320;x++)memcpy(canvas+x*240+240-210,backdrop+x*240+240-210,(210-36)*2);
        spinnerNumber(44,"SPINS THIS MATCH",native_spinner.match,20);
        spinnerNumber(84,"ALL SPINS",native_spinner.total,16);
        spinnerNumber(120,"SPINS PER MINUTE",nativeSpinnerRpm(),14);
        spinnerNumber(152,"FASTEST",native_spinner.best,14);
        text(196,185,"FLICK IT AGAIN AND",7,muted);text(196,196,"AGAIN TO SPEED UP",7,muted);
    }
    if(!spinnerPicture()){center(SPINNER_X,SPINNER_Y,"NO MEMORY LEFT",9,muted);return;}
    const uint8_t* dist=spinPicture+SPIN_D*SPIN_D;
    int co=(int)(cosf(native_spinner.angle)*65536),si=(int)(sinf(native_spinner.angle)*65536);
    float speed=fabsf(native_spinner.speed);
    int blur=(int)((speed-0.16f)*(27/0.34f));blur=blur<0?0:blur>27?27:blur;
    for(int x=0;x<SPIN_D;x++){
        int dx=2*x+1-SPIN_D,half=(int)sqrtf((float)(SPINNER_R*SPINNER_R)-dx*dx*0.25f);
        const uint16_t* back=backdrop+(SPINNER_X-SPINNER_R+x)*240+239-SPINNER_Y;
        uint16_t* to=canvas+(SPINNER_X-SPINNER_R+x)*240+239-SPINNER_Y;
        int y=-half,dy=2*y+1,u=(dx*co+dy*si)/2+(SPINNER_R<<16),v=(dy*co-dx*si)/2+(SPINNER_R<<16);
        int across=x>=SPINNER_R?x-SPINNER_R:SPINNER_R-1-x;
        for(;y<half;y++,u+=si,v+=co){
            uint16_t bg=back[-y],out=bg;
            unsigned uu=u>>16,vv=v>>16;
            unsigned p=uu<SPIN_D&&vv<SPIN_D?spinPicture[vv*SPIN_D+uu]:0;
            if(p){unsigned a=p&15;out=a==15?color[p>>4]:blend(color[p>>4],bg,a*32/15);}
            if(blur){unsigned k=dist[(y>=0?y:-1-y)*SPINNER_R+across];out=blend(blend(spinRing[k],bg,spinRingCover[k]),out,blur);}
            to[-y]=out;
        }
    }
}
#define MENU_VALUE_X 186
#define MENU_ARROW_W 14
#define MENU_ROW_END 304
#define MENU_BAR_X 308
/* Draw text on one line, shrinking a little and then cutting it short. */
static void clip(int x,int y,const char* s,int h,int min,int maxw,uint16_t c){
    int hh=h;while(hh>min&&width(s,hh)>maxw)hh--;
    if(width(s,hh)<=maxw){text(x,y+(h-hh)/2,s,hh,c);return;}
    char b[256];int n=0,w=width("..",hh);
    for(;s[n]&&n<250;n++){int a=advance((unsigned char)s[n],hh);if(w+a>maxw)break;b[n]=s[n];w+=a;}
    b[n]='.';b[n+1]='.';b[n+2]=0;text(x,y+(h-hh)/2,b,hh,c);
}
static void wrapped(int x,int y,const char* s,int h,int maxw,int lines,uint16_t c){
    char line[256];
    for(int i=0;i<lines&&*s;i++){
        while(*s==' ')s++;
        if(i==lines-1){clip(x,y+i*(h+3),s,h,h,maxw,c);return;}
        int n=0,w=0,cut=0;
        while(s[n]&&n<(int)sizeof(line)-1){int a=advance((unsigned char)s[n],h);if(w+a>maxw)break;
            if(s[n]==' ')cut=n;line[n]=s[n];n++;w+=a;}
        if(s[n]&&cut)n=cut;
        if(!n)return;
        line[n]=0;text(x,y+i*(h+3),line,h,c);s+=n;
    }
}
static int adjustable(int kind){return kind==PORT_MENU_ROW_BOOL||kind==PORT_MENU_ROW_COMBO||kind==PORT_MENU_ROW_SLIDER;}
static void portMenu(void){
    int pages=portMenuPageCount(),page=native_bottom_menu_page,rows=portMenuRowCount(page);
    char b[32];
    rect(0,0,320,22,RGB(24,24,22));rect(0,22,320,2,gold);
    for(int y=0;y<22;y++)rect(0,y,4+(21-y)/4,1,RGB(165,41,34));
    text(14,6,"SMASH REMIX OPTIONS",10,paper);
    snprintf(b,sizeof(b),"%d / %d",page+1,pages);right(284,7,b,8,gold);
    plate(292,2,26,18,RGB(110,38,32));center(305,7,"X",9,paper);
    plate(4,27,34,18,panelOff);center(21,32,"< L",8,gold);
    plate(282,27,34,18,panelOff);center(299,32,"R >",8,gold);
    const char* name=portMenuPageName(page);int nh=10;while(nh>7&&width(name,nh)>232)nh--;
    center(160,31,name,nh,gold);
    for(int i=0;i<BOTTOM_MENU_VISIBLE;i++){
        int r=native_bottom_menu_scroll+i;PortMenuRowInfo info;
        if(r>=rows||!portMenuRowInfo(page,r,&info))break;
        int y=BOTTOM_MENU_VIEW_Y+i*BOTTOM_MENU_ROW_H;
        if(info.kind==PORT_MENU_ROW_HEADER){
            clip(8,y+4,info.title,9,7,MENU_ROW_END-12,gold);
            rect(4,y+BOTTOM_MENU_ROW_H-1,MENU_ROW_END-4,1,gold);continue;
        }
        if(info.kind==PORT_MENU_ROW_TEXT){clip(8,y+4,info.title,8,7,MENU_ROW_END-12,muted);continue;}
        int on=(uint32_t)r==native_bottom_menu_cursor;
        rect(4,y,MENU_ROW_END-4,BOTTOM_MENU_ROW_H-1,on?panelEdge:(r&1)?panelAlt:panel);
        if(on)rect(4,y,2,BOTTOM_MENU_ROW_H-1,gold);
        if(info.kind==PORT_MENU_ROW_BUTTON){clip(10,y+4,info.title,8,7,MENU_ROW_END-30,on?gold:paper);text(MENU_ROW_END-12,y+4,">",8,gold);continue;}
        if(info.kind==PORT_MENU_ROW_INPUT){
            clip(10,y+4,info.title,8,7,MENU_VALUE_X-16,on?gold:paper);
            rect(MENU_VALUE_X,y+1,MENU_ROW_END-MENU_VALUE_X-1,BOTTOM_MENU_ROW_H-3,panelOff);
            clip(MENU_VALUE_X+5,y+4,info.value,8,7,MENU_ROW_END-MENU_VALUE_X-10,paper);continue;
        }
        clip(10,y+4,info.title,8,7,MENU_VALUE_X-16,on?gold:paper);
        int filled=info.kind==PORT_MENU_ROW_BOOL&&info.current;
        rect(MENU_VALUE_X,y+1,MENU_ROW_END-MENU_VALUE_X-1,BOTTOM_MENU_ROW_H-3,filled?panelOn:panelOff);
        if(info.kind==PORT_MENU_ROW_SLIDER&&info.max>info.min){
            int w=(MENU_ROW_END-MENU_VALUE_X-1)*(info.current-info.min)/(info.max-info.min);
            rect(MENU_VALUE_X,y+BOTTOM_MENU_ROW_H-4,w,2,gold);
        }
        text(MENU_VALUE_X+4,y+4,"<",8,muted);right(MENU_ROW_END-5,y+4,">",8,muted);
        int maxw=MENU_ROW_END-MENU_VALUE_X-2*MENU_ARROW_W,h=8;while(h>7&&width(info.value,h)>maxw)h--;
        int w=width(info.value,h);
        clip((MENU_VALUE_X+MENU_ROW_END)/2-(w<maxw?w:maxw)/2,y+4,info.value,8,7,maxw,filled?gold:paper);
    }
    if(rows>BOTTOM_MENU_VISIBLE){
        rect(MENU_BAR_X,BOTTOM_MENU_VIEW_Y,8,BOTTOM_MENU_VIEW_H,panelAlt);
        int th=BOTTOM_MENU_VIEW_H*BOTTOM_MENU_VISIBLE/rows;if(th<12)th=12;
        int ty=BOTTOM_MENU_VIEW_Y+(BOTTOM_MENU_VIEW_H-th)*(int)native_bottom_menu_scroll/(rows-BOTTOM_MENU_VISIBLE);
        rect(MENU_BAR_X+1,ty,6,th,muted);
    }
    int fy=BOTTOM_MENU_VIEW_Y+BOTTOM_MENU_VIEW_H+2;
    rect(0,fy,320,240-fy,RGB(24,24,22));rect(0,fy,320,1,gold);
    const char* tip=portMenuRowTip(page,native_bottom_menu_cursor);
    if(*tip)wrapped(8,fy+5,tip,8,304,3,paper);
    text(8,229,"D-PAD / A CHANGE   L / R PAGE   B CLOSE",7,muted);
}
void nativeBottomMenuHitTest(unsigned x,unsigned y,NativeBottomMenuHit* hit){
    hit->zone=BOTTOM_MENU_ZONE_NONE;hit->row=-1;
    if(y<24){if(x>=288)hit->zone=BOTTOM_MENU_ZONE_CLOSE;return;}
    if(y<BOTTOM_MENU_VIEW_Y){
        if(x<60)hit->zone=BOTTOM_MENU_ZONE_PREV_PAGE;else if(x>=260)hit->zone=BOTTOM_MENU_ZONE_NEXT_PAGE;return;
    }
    if(y>=BOTTOM_MENU_VIEW_Y+BOTTOM_MENU_VIEW_H||x>=MENU_ROW_END+2)return;
    int r=native_bottom_menu_scroll+(y-BOTTOM_MENU_VIEW_Y)/BOTTOM_MENU_ROW_H;PortMenuRowInfo info;
    if(!portMenuRowInfo(native_bottom_menu_page,r,&info))return;
    hit->row=r;
    if(!adjustable(info.kind)){hit->zone=BOTTOM_MENU_ZONE_ROW_ACTIVATE;return;}
    if(x<MENU_VALUE_X)return;
    int middle=(MENU_VALUE_X+MENU_ROW_END)/2;
    hit->zone=(info.kind!=PORT_MENU_ROW_BOOL&&x<(unsigned)middle)?BOTTOM_MENU_ZONE_ROW_LEFT:BOTTOM_MENU_ZONE_ROW_RIGHT;
}
int nativeBottomMenuScrollFromBar(unsigned y){
    int rows=portMenuRowCount(native_bottom_menu_page),max=rows-BOTTOM_MENU_VISIBLE;
    if(max<=0||y<=BOTTOM_MENU_VIEW_Y)return 0;
    int v=((int)y-BOTTOM_MENU_VIEW_Y)*max/BOTTOM_MENU_VIEW_H;return v>max?max:v;
}
void nativeBottomDraw(uint16_t* target,const NativeBottomState* s,unsigned fps,unsigned wide,unsigned page,unsigned reports,unsigned errors,unsigned audio){
    canvas=target;background();
    if(page==BOTTOM_PORT_MENU){portMenu();return;}
    if(page==BOTTOM_CONTROLS)controls();
    else if(page==BOTTOM_SPINNER){header("FIDGET SPINNER","");nativeBottomDrawSpinner(target,1);}
    else if(page==BOTTOM_GUIDE)guide();
    else if(page==BOTTOM_PERFORMANCE)performance(fps,reports,errors);
    else if(s->page!=BOTTOM_MENU){
        const char* title=s->page==BOTTOM_SELECT?"SELECT FIGHTERS":s->page==BOTTOM_STAGE?"SELECT STAGE":s->page==BOTTOM_RESULTS?"RESULTS":s->training?"TRAINING":s->bonus?"BONUS GAME":s->sudden_death?"SUDDEN DEATH":s->teams?"TEAM BATTLE":"FREE-FOR-ALL";
        char side[32];
        if(s->page==BOTTOM_BATTLE){
            if(s->status==2||s->status==3)strcpy(side,"PAUSED");
            else if(s->status>=5)strcpy(side,"GAME SET");
            else if(s->status==0)strcpy(side,"READY");
            else if(s->training)side[0]=0;
            else if(s->timer||s->bonus)snprintf(side,sizeof(side),"%u:%02u",s->seconds/60,s->seconds%60);
            else strcpy(side,s->stock_mode?"STOCK":"NO LIMIT");
        }else if(s->stock_mode)snprintf(side,sizeof(side),"%u STOCK",s->rule_stocks);
        else if(s->rule_minutes&&s->rule_minutes<100)snprintf(side,sizeof(side),"%u MIN",s->rule_minutes);
        else strcpy(side,s->training?"PRACTICE":"");
        header(title,side);
        unsigned slots[4],n=0;for(unsigned i=0;i<4;i++)if(s->players[i].kind<2)slots[n++]=i;
        if(s->page==BOTTOM_SELECT&&s->scene==16){n=4;for(unsigned i=0;i<4;i++)slots[i]=i;}
        if(n<=2){for(unsigned j=0;j<n;j++)card(8,40+j*79,304,73,&s->players[slots[j]],slots[j],s->page,s->training);}
        else for(unsigned j=0;j<4;j++)card(8+(j%2)*156,40+(j/2)*79,148,73,&s->players[j],j,s->page,s->training);
        if(s->page==BOTTOM_BATTLE&&s->stage<9)center(160,201,stages[s->stage],7,muted);
        else if(s->page==BOTTOM_SELECT)center(160,201,"A SELECT / B BACK / D-PAD COLOR",7,muted);
        else if(s->page==BOTTOM_STAGE)center(160,201,"CHOOSE A STAGE ON THE TOP SCREEN",7,muted);
    }else{
        header(menuTitle(s->scene),"");
        image(BART_LOGO,111,44,98,98,gold,28);
        center(160,154,s->status==~0u?"LOADING GAME":s->scene==1||s->scene>=27&&s->scene<=45?"PRESS START":"A SELECT   /   B BACK",12,paper);
        center(160,177,"3D SLIDER ADJUSTS DEPTH",8,muted);
        if(s->status!=~0u)center(160,188,"SELECT: REMIX OPTIONS",8,gold);
    }
    if(errors){rect(0,198,320,12,RGB(88,34,23));center(160,201,"SD WRITE FAILED / TAP FPS",7,gold);}
    if(!audio){rect(0,198,320,12,RGB(88,34,23));center(160,201,"AUDIO NEEDS /3DS/DSPFIRM.CDC",7,gold);}
    footer(fps,wide,page);
}
