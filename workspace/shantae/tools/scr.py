"""The mod's move scripts, readable."""
import struct,sys
from hsd import *
SIZE={0:4,1:4,2:4,3:4,4:4,5:8,6:4,7:8,8:4,9:4,10:20,11:20,12:4,13:4,14:4,15:4,16:4,17:12,18:4,19:4,20:4,21:4,22:4,23:4,24:4,25:4,26:4,27:4,28:4,29:4,30:4,31:4,32:4,33:4,34:12,35:4,36:4,37:4,38:28,39:12,40:4,41:4,42:4,43:4,44:4,45:4,46:4,47:4,48:4,49:4,50:4,51:8,52:4,53:4,54:12,55:12,56:8,57:8,58:16}
ELEM='normal fire electric slash coin ice sleep70 sleep100 grounded cape inert disable dark screw lipstick reflect'.split()
def s16(v):return v-65536 if v&32768 else v
def parse(d,o,depth=0):
    out=[]
    while True:
        w=d.u(o);op=w>>26;n=SIZE[op];W=struct.unpack_from(f'>{n//4}I',d.d,o)
        if op==0 or op==6:break
        if op==5 and depth<4:out+=parse(d,d.p(o+4),depth+1);o+=8;continue
        if op==7:o=d.p(o+4);continue
        if op==1:out.append(('sync',w&0xFFFFFF))
        elif op==2:out.append(('at',w&0xFFFFFF))
        elif op==3:out.append(('loop',w&0xFFFFFF))
        elif op==4:out.append(('endloop',))
        elif op==11:
            out.append(('hit',dict(id=w>>23&7,grp=w>>20&7,bone=w>>11&0x7F,dmg=w&0x1FF,size=(W[1]>>16)/256,z=s16(W[1]&0xFFFF)/256,y=s16(W[2]>>16)/256,x=s16(W[2]&0xFFFF)/256,ang=W[3]>>23,kbg=W[3]>>14&0x1FF,wdsk=W[3]>>5&0x1FF,hitg=W[3]&3,bkb=W[4]>>23,elem=ELEM[W[4]>>18&0x1F] if (W[4]>>18&0x1F)<16 else W[4]>>18&0x1F,shd=W[4]>>10&0xFF,sfx=W[4]>>2&0xFF)))
        elif op==15:out.append(('remove',w&0xFFFFFF))
        elif op==16:out.append(('clear',))
        elif op==17:out.append(('sfx',w>>18&0xFF,W[1],hex(W[2])))
        elif op==10:out.append(('gfx',w>>18&0xFF,W[1]>>16,[s16(x)/256 for q in W[2:] for x in(q>>16,q&65535)][:3]))
        elif op==34:out.append(('throw',dict(type=w>>23&7,dmg=w&0x1FF,ang=W[1]>>23,kbg=W[1]>>14&0x1FF,wdsk=W[1]>>5&0x1FF,bkb=W[2]>>23,elem=W[2]>>19&15)))
        elif op==23:out.append(('iasa',))
        elif op==19:out.append(('flag',w>>24&3,w&0xFFFFFF))
        elif op==56:out.append(('charge',w&0x3FFFFFF,W[1]))
        elif op==26:out.append(('body',w&0x3FFFFFF))
        elif op==28:out.append(('bone',w>>18&0xFF,w&0x3FFFF))
        elif op==24:out.append(('proj',w&0x3FFFFFF))
        elif op==29:out.append(('jabnext',w&0x3FFFFFF))
        elif op==30:out.append(('rapid',w&0x3FFFFFF))
        else:out.append((op,*map(hex,W)))
        o+=n
    return out
if __name__=='__main__':
    d,r=fighter();A=actions(d,r)
    for i in map(int,sys.argv[1].split(',')):
        a=A[i];print('==',i,(a[0] or '').split('ACTION_')[-1].replace('_figatree',''),a[2])
        for e in parse(d,a[3]):
            if e[0]=='hit':h=e[1];print('   hit',' '.join(f'{k}={v}' for k,v in h.items()))
            else:print('  ',*e)
