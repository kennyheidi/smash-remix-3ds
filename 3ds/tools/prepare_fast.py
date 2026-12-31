"""Speed work on the generated renderer (runs last in prepare_render.py).

Same picture, less work: most triangles follow another one with the same
render state, so the state is worked out once and reused until a command
that can change it. Measure with -DSSB_STAGE_PROFILE."""
def once(text,old,new):
    if text.count(old)!=1:raise ValueError((text.count(old),old[:80]))
    return text.replace(old,new)

def frontend(pc):
    pc=once(pc,'static void gfx_sp_tri1(uint8_t vtx1_idx','''/* Render state shared by a run of triangles; see tools/prepare_fast.py. */
static struct {
    bool valid,texture,alpha,fog;
    uint8_t inputs;
    const struct RGBA* rgb[4];const struct RGBA* a[4]; /* NULL: the vertex's own */
    bool lone[4];                                     /* no source, but keeps vertex alpha */
    struct RGBA fixed[2];
    float scaleS[2],scaleT[2],offsetS[2],offsetT[2],invW[2];
} triState;
/* Floats that are only passed on travel as integers: the ARM11's float unit
 * charges for every move. */
static union{float f[256];uint32_t u[256];} colorFloat;
static void nativeTriangleFull(struct LoadedVertex* v1,struct LoadedVertex* v2,struct LoadedVertex* v3) __attribute__((noinline));
static __attribute__((noinline)) void nativeTriangleFast(struct LoadedVertex* const* v_arr){
    float* out=buf_vbo+buf_vbo_len;
    const unsigned inputs=triState.inputs;
    const bool texture=triState.texture,second=triState.invW[1]!=0.0f,alpha=triState.alpha;
    const float s0=triState.scaleS[0],os0=triState.offsetS[0],t0=triState.scaleT[0],ot0=triState.offsetT[0];
    for(int i=0;i<3;i++){
        const struct LoadedVertex* v=v_arr[i];
        const uint32_t* from=(const uint32_t*)v;uint32_t* to=(uint32_t*)out;
        uint32_t x=from[0],y=from[1],w=from[3];
        out[2]=v->depth;to[0]=x;to[1]=y;to[3]=w;out+=4;to+=4;
        if(texture){
            const float u=v->u,t=v->v;
            out[0]=u*s0-os0;
            out[1]=t*t0-ot0;
            if(second){
                out[2]=u*triState.scaleS[1]-triState.offsetS[1];
                out[3]=t*triState.scaleT[1]-triState.offsetT[1];
            }else to[2]=to[3]=0;
            out+=4;to+=4;
        }
        for(unsigned j=0;j<inputs;j++){
            const struct RGBA* c=triState.rgb[j]?triState.rgb[j]:&v->color;
            to[0]=colorFloat.u[c->r];to[1]=colorFloat.u[c->g];to[2]=colorFloat.u[c->b];out+=3;to+=3;
            if(alpha){
                const struct RGBA* a=triState.a[j];
                *to++=a?colorFloat.u[a->a]:triState.fog&&!triState.lone[j]?0x3f800000u:colorFloat.u[v->color.a];out++;
            }
        }
    }
    buf_vbo_len=out-buf_vbo;
    if(++buf_vbo_num_tris==MAX_BUFFERED)gfx_flush();
}
/* Keep what the full path just worked out, when a plain run can reuse it. */
static void nativeTriangleKeep(const struct ColorCombiner* comb,bool texture,bool alpha,bool fog,unsigned inputs,
    const bool* used,const float* scaleS,const float* scaleT,const float* offsetS,const float* offsetT,const float* invW,const float* invH){
    if(!colorFloat.u[255])for(int i=0;i<256;i++)colorFloat.f[i]=i*(1.0f/255.0f);
    if(inputs>4)return;
    triState.fixed[0]=(struct RGBA){rdp.prim_lod,rdp.prim_lod,rdp.prim_lod,rdp.prim_lod};
    triState.fixed[1]=(struct RGBA){255,255,255,255};
    static const struct RGBA none;
    for(int k=0;k<(alpha?2:1);k++)for(unsigned j=0;j<inputs;j++){
        const struct RGBA* c;bool lone=false;
        switch(comb->shader_input_mapping[k][j]){
            case CC_PRIM:c=&rdp.prim_color;break;
            case CC_SHADE:c=NULL;break;
            case CC_ENV:c=&rdp.env_color;break;
            case CC_PRIMLOD:c=&triState.fixed[0];break;
            case CC_ONE:c=&triState.fixed[1];break;
            case CC_LOD:return; /* depends on the triangle's distance */
            default:c=&none;if(k==1&&j==0){c=NULL;lone=true;}break;
        }
        if(k)triState.a[j]=c,triState.lone[j]=lone;else triState.rgb[j]=c;
    }
    if(texture)for(unsigned unit=0;unit<2;unit++){
        if(used[unit]){
            /* A tile whose clamp mode depends on each triangle's coordinates. */
            const struct NativeTile* t=&rdp.tiles[(rdp.first_tile+unit)&7];
            for(unsigned axis=0;axis<2;axis++){
                unsigned mode=axis?t->cmt:t->cms,mask=axis?t->maskt:t->masks;
                float hi=(axis?t->lrt:t->lrs)/4.0f-(axis?t->ult:t->uls)/4.0f;
                if((mode&G_TX_CLAMP)&&mask&&hi+1>(1u<<mask))return;
            }
        }
        /* Everything up to the shader's coordinates in one multiply and one subtract. */
        float half=!nativeRectangle&&(rdp.other_mode_h&(3u<<G_MDSFT_TEXTFILT))!=G_TF_POINT?0.5f:0.0f;
        triState.scaleS[unit]=scaleS[unit]*invW[unit];triState.offsetS[unit]=(offsetS[unit]-half)*invW[unit];
        triState.scaleT[unit]=-scaleT[unit]*invH[unit];triState.offsetT[unit]=-(offsetT[unit]-half)*invH[unit]-1.0f;
        triState.invW[unit]=used[unit]?1.0f:0.0f;
        if(!used[unit])triState.scaleS[unit]=triState.scaleT[unit]=triState.offsetS[unit]=triState.offsetT[unit]=0;
    }
    triState.texture=texture;triState.alpha=alpha;triState.fog=fog;triState.inputs=inputs;
    triState.valid=true;
}

static void gfx_sp_tri1(uint8_t vtx1_idx''')
    # Which side a triangle shows, without the three divisions.
    a=pc.index('        // Calculating these here saves a few divides');b=pc.index('#ifdef TARGET_N3DS\n        // Quick maffs',a)
    pc=pc[:a]+'''        /* cross, times w1*w2*w3: same sign once the three w signs are folded in. */
        const float scaled = v2->w * (v1->x * v3->y - v1->y * v3->x)
                           - v3->w * (v1->x * v2->y - v1->y * v2->x)
                           - v1->w * (v2->x * v3->y - v2->y * v3->x);
        if (((rsp.geometry_mode & G_CULL_BOTH) == G_CULL_BACK) ? !(scaled < 0.0f) : !(scaled > 0.0f)) return;
#if 0
'''+pc[b:]
    pc=once(pc,'''                return;
        }
#endif
    }
''','''                return;
        }
#endif
#endif
    }
    if(triState.valid)nativeTriangleFast(v_arr);
    else nativeTriangleFull(v1,v2,v3);
}
static void nativeTriangleFull(struct LoadedVertex* v1,struct LoadedVertex* v2,struct LoadedVertex* v3) {
    struct LoadedVertex *v_arr[3] = {v1, v2, v3};
''')
    a=pc.index('    extern volatile uint32_t ssb_frame_count;\n    static unsigned shadeTrace;');b=pc.index('    if (v1->clip_rej & v2->clip_rej & v3->clip_rej)',a)
    pc=pc[:a]+pc[b:]
    a=pc.index('            static unsigned uvTrace;');b=pc.index('            if(!nativeRectangle&&',a)
    pc=pc[:a]+pc[b:]
    pc=once(pc,'''    if (++buf_vbo_num_tris == MAX_BUFFERED) {
        gfx_flush();
    }
''','''    nativeTriangleKeep(comb,use_texture,use_alpha,use_fog,num_inputs,used_textures,uvScaleS,uvScaleT,uvOffsetS,uvOffsetT,uvInvW,uvInvH);
    if (++buf_vbo_num_tris == MAX_BUFFERED) {
        gfx_flush();
    }
''')
    # Commands that leave the shared state alone; everything else drops it.
    pc=once(pc,'''        uint32_t opcode = cmd->words.w0 >> 24;
''','''        uint32_t opcode = cmd->words.w0 >> 24;
        switch(opcode){
            case G_VTX:case G_MTX:case (uint8_t)G_POPMTX:case (uint8_t)G_TRI1:case (uint8_t)G_QUAD:
#if defined(F3DEX_GBI) || defined(F3DLP_GBI)
            case (uint8_t)G_TRI2:
#endif
            case G_DL:case (uint8_t)G_ENDDL:case G_CULLDL:case G_MODIFYVTX:
            case G_RDPLOADSYNC:case G_RDPPIPESYNC:case G_RDPTILESYNC:case G_RDPFULLSYNC:break;
            case (uint8_t)G_SETCOMBINE:
                if(combineKnown&&rdp.combine_raw[0]==cmd->words.w0&&rdp.combine_raw[1]==cmd->words.w1){++cmd;continue;}
                combineKnown=true;triState.valid=false;break;
            default:triState.valid=false;
        }
''')
    pc=once(pc,'static void gfx_run_dl(Gfx* cmd) {','static bool combineKnown;\nstatic void gfx_run_dl(Gfx* cmd) {')
    pc=once(pc,'    nativeDlFrameBegin();\n','    nativeDlFrameBegin();\n    triState.valid=false;combineKnown=false;\n')
    # SSB_STAGE_PROFILE: time per command, without the lists a command calls.
    pc=once(pc,'''static bool combineKnown;
''','''static bool combineKnown;
#ifdef SSB_STAGE_PROFILE
extern void nativeProfOpcode(unsigned opcode);
#else
#define nativeProfOpcode(opcode) ((void)0)
#endif
''')
    pc=once(pc,'        native_dl_check(cmd);\n','        nativeProfOpcode(cmd->words.w0>>24);\n        native_dl_check(cmd);\n')
    pc=once(pc,'    gfx_run_dl(commands);\n','    gfx_run_dl(commands);\n    nativeProfOpcode(256);\n')
    # The full path writes the shader's own texture coordinates too.
    pc=once(pc,'uvInvW[unit]=used_textures[unit]?1.0f/rdp.effective_width[unit]:0;','float poolS,poolT;nativeTextureScale(unit,&poolS,&poolT);uvInvW[unit]=used_textures[unit]?poolS/rdp.effective_width[unit]:0;')
    pc=once(pc,'uvInvH[unit]=used_textures[unit]?1.0f/rdp.effective_height[unit]:0;','uvInvH[unit]=used_textures[unit]?poolT/rdp.effective_height[unit]:0;')
    pc=once(pc,'buf_vbo[buf_vbo_len++]=used_textures[unit]?v*uvInvH[unit]:0;','buf_vbo[buf_vbo_len++]=used_textures[unit]?1.0f-v*uvInvH[unit]:0;')
    pc=once(pc,'static void gfx_flush_impl(void);','extern void nativeTextureScale(unsigned unit,float* s,float* t);\nstatic void gfx_flush_impl(void);')
    pc=once(pc,'    float u, v;\n    struct RGBA color;\n    uint8_t clip_rej;','    float u, v;\n    float depth; /* z as the 3DS wants it */\n    struct RGBA color;\n    uint8_t clip_rej;')
    pc=once(pc,'z = (v_arr[i]->z + w) / -2.0f; // 3DS is always 0 to 1','z = v_arr[i]->depth; // 3DS is always 0 to 1')
    for corner in ['ul','ll','lr','ur']:
        pc=once(pc,'    '+corner+'->w = 1.0f;\n','    '+corner+'->w = 1.0f;\n    '+corner+'->depth = native_depth_mask?-1.0f:0.0f;\n')
    # Rectangles: the second triangle may follow the first, nothing after them may.
    pc=once(pc,'    gfx_flush();nativeRectangle=0;','    triState.valid=false;\n    gfx_flush();nativeRectangle=0;')
    # Vertices: compare as integers, where larger float means larger integer.
    a=pc.index('        /* Trivial clip rejection; with 3D on');b=pc.index('        if (fog) {\n',a)
    pc=pc[:a]+'''        d->x = x;
        d->y = y;
        d->z = z;
        d->w = w;
        d->depth = (z + w) * -0.5f;
        const int32_t* bits=(const int32_t*)d;
        const int32_t bx=bits[0],by=bits[1],bz=bits[2],bw=bits[3];
        unsigned clip=0;
        if (!stereo && bw > 0) {
            if ((bx & 0x7fffffff) > bw) clip |= bx < 0 ? 1 : 2;
            if ((by & 0x7fffffff) > bw) clip |= by < 0 ? 4 : 8;
            if ((bz & 0x7fffffff) > bw) clip |= bz < 0 ? 16 : 32;
        } else {
            /* With 3D on, each eye shifts x by up to the stereo offset, so
             * widen the horizontal test accordingly. */
            float wx=w;
            if (stereo) wx=w+fabsf(stereoShift*(w-stereoFocus));
            if (x < -wx) clip |= 1;
            if (x > wx) clip |= 2;
            if (y < -w) clip |= 4;
            if (y > w) clip |= 8;
            if (z < -w) clip |= 16;
            if (z > w) clip |= 32;
        }
        d->clip_rej = clip;
'''+pc[b:]
    # Palettes: fixing one takes a search and three scorings, so remember results
    # for as long as the source bytes stay the same.
    a=pc.index('    rdp.texture_to_load.addr=(const uint8_t*)nativeFixTlutAddress');b=pc.index('\n}\n',a)
    pc=pc[:a]+'''    static struct Lut {const uint8_t *asked,*addr;unsigned bytes,frame;uint32_t raw[128],fixed[128];} luts[48];
    const uint8_t* asked=rdp.texture_to_load.addr;
    struct Lut* lut=&luts[(((uintptr_t)asked>>3)^((uintptr_t)asked>>9)^bytes)%48];
    bool known=lut->asked==asked&&lut->bytes==bytes&&asked&&ssb_frame_count-lut->frame<32; /* and look again now and then */
    if(known){
        nativeFixTexture(lut->addr,bytes);
        const uint32_t *now=(const uint32_t*)lut->addr;
        if((uintptr_t)now&3)known=!memcmp(lut->raw,now,bytes);
        else for(unsigned i=0;i<bytes/4;i++)if(lut->raw[i]!=now[i]){known=false;break;}
    }
    if(known)rdp.texture_to_load.addr=lut->addr;
    else{
        rdp.texture_to_load.addr=(const uint8_t*)nativeFixTlutAddress(asked,bytes);
        nativeFixTexture(rdp.texture_to_load.addr,bytes);
        /* The search reads the bytes, and the first use puts them in order: only keep an answer that still stands. */
        lut->asked=nativeFixTlutAddress(asked,bytes)==rdp.texture_to_load.addr?asked:NULL;
        lut->addr=rdp.texture_to_load.addr;lut->bytes=bytes;lut->frame=ssb_frame_count;
        memcpy(lut->raw,lut->addr,bytes);memcpy(lut->fixed,lut->addr,bytes);
        nativeFixRamImageCopy(lut->fixed,lut->addr,bytes);
        nativeFixTlutEndian(lut->fixed,bytes);
    }
    if(rdp.palette&&!(offset&3)){
        const uint32_t* current=(const uint32_t*)(rdp.palette_data+offset);unsigned i=0;
        while(i<bytes/4&&current[i]==lut->fixed[i])i++;
        if(i==bytes/4)return;
    }
    memcpy(rdp.palette_data+offset,lut->fixed,bytes);
    rdp.palette=rdp.palette_data; /* hashed when a texture uses it */
    rdp.textures_changed[0]=rdp.textures_changed[1]=true;'''+pc[b:]
    # Where texture memory came from: remember loads, not every eight bytes.
    pc=once(pc,'    const uint8_t* tmem_origin[512];\n','    struct {const uint8_t* data;uint16_t offset,size;} loads[64];unsigned load_next;\n')
    pc=once(pc,'    for(unsigned i=0;i<size;i+=8)rdp.tmem_origin[(offset+i)/8]=data+i;\n','    unsigned slot=rdp.load_next++&63;\n    rdp.loads[slot].data=data;rdp.loads[slot].offset=offset;rdp.loads[slot].size=size;\n')
    pc=once(pc,'    rdp.loaded_texture[unit].addr=rdp.tmem_origin[start/8]?rdp.tmem_origin[start/8]:rdp.tmem+start;\n','''    rdp.loaded_texture[unit].addr=rdp.tmem+start;
    for(unsigned i=1;i<=64;i++){
        unsigned slot=(rdp.load_next-i)&63,from=start-rdp.loads[slot].offset;
        if(start>=rdp.loads[slot].offset&&from<rdp.loads[slot].size){rdp.loaded_texture[unit].addr=rdp.loads[slot].data+from;break;}
    }
''')
    return pc

QUEUE_COMPARE='''static inline bool nativeSame(const void* a,const void* b,unsigned bytes){
    const u32 *p=a,*q=b;
    for(bytes/=4;bytes;bytes--)if(*p++!=*q++)return false;
    return true;
}
'''
def backend(text):
    # Compare the vertex colours as they are: converting each one cost more than the draw.
    a=text.index('    u32 firstColor0, firstColor1;');b=text.index('    offset = 0;\n    unsigned shadeInput',a)
    text=text[:a]+'''    const unsigned colorAt=hasTex?8:4,colorSize=hasAlpha?4:3;
    const float *input0=buf_vbo+colorAt,*input1=input0+colorSize;
    u32 firstColor0=vec4ToU32Color(input0[0],input0[1],input0[2],hasAlpha?input0[3]:1.0f);
    u32 firstColor1=vec4ToU32Color(input1[0],input1[1],input1[2],hasAlpha?input1[3]:1.0f);
    bool color1Constant=true;
    {   /* The first vertex to differ decides; input 1 counts as constant if it did not. */
        const u32 *first=(const u32*)input0,*p=first;
        for(u32 i=1;i<buf_vbo_num_tris*3;i++){
            p+=sVtxUnitSize;
            bool same0=true,same1=true;
            for(unsigned c=0;c<colorSize;c++){
                same0&=p[c]==first[c];same1&=p[colorSize+c]==first[colorSize+c];
            }
            if(!same1)color1Constant=false;
            if(!same0||!same1)break;
        }
    }
'''+text[b:]
    text=once(text,'''static void renderTwoColorTris(''','''/* From the front end's layout to the vertex shader's: position, two texture coordinates, colour. */
static void nativeCopyVertices(float* to,const float* from,unsigned count,bool hasTex,int colorAt,bool hasAlpha){
    u32* restrict dst=(u32*)to;const u32* restrict src=(const u32*)from;
    const unsigned step=sVtxUnitSize;const u32 one=0x3f800000u;
    if(hasTex&&colorAt==8&&hasAlpha&&step==12){memcpy(dst,src,count*48);return;}
    for(;count;count--,src+=step,dst+=12){
        dst[0]=src[0];dst[1]=src[1];dst[2]=src[2];dst[3]=src[3];
        if(hasTex){dst[4]=src[4];dst[5]=src[5];dst[6]=src[6];dst[7]=src[7];}
        else dst[4]=dst[5]=dst[6]=dst[7]=0;
        if(colorAt){
            const u32* c=src+colorAt;
            dst[8]=c[0];dst[9]=c[1];dst[10]=c[2];dst[11]=hasAlpha?c[3]:one;
        }else dst[8]=dst[9]=dst[10]=dst[11]=one;
    }
}
void nativeTextureScale(unsigned unit,float* s,float* t){*s=sTexturePoolScaleS[sTexUnits[unit]];*t=sTexturePoolScaleT[sTexUnits[unit]];}
static void renderTwoColorTris(''')
    for color in ['colorAt+(shadeInput?shadeInput-1:(!color1Constant?1:0))*(hasAlpha?4:3)','hasColor?(hasTex?8:4):0']:
        a=text.index('    for (u32 i = 0; i < 3 * buf_vbo_num_tris; i++)\n');b=text.index('    nativeQueueDraw(sBufIdx,buf_vbo_num_tris*3);',a)
        text=text[:a]+'    nativeCopyVertices(dst,buf_vbo,3*buf_vbo_num_tris,hasTex,'+color+',hasAlpha);\n\n'+text[b:]
    text=once(text,'#include "native_render_queue.h"',QUEUE_COMPARE+'#include "native_render_queue.h"')
    return text
