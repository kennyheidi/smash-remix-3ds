import sys;sys.path[:0]=['@WORKSPACE@/gex/tools','@WORKSPACE@/tifa']
sys.dont_write_bytecode=True
import struct,glob
from PIL import Image,ImageDraw
from multiprocessing import get_context
import gex3 as g
from view import render
def texture(v,cl,tp):
    X=(tp&15)*64-512;Y=(tp>>4&1)*256;cx=(cl&63)*16-512;cy=cl>>6
    bpp=tp>>7&3;im=Image.new('RGBA',(256,256));pal=[]
    def hw(x,y):
        o=(y%512*512+x%512)*2;return struct.unpack_from('<H',v,o)[0]
    def c(w):return (0,0,0,0) if w==0 else ((w&31)*255//31,(w>>5&31)*255//31,(w>>10&31)*255//31,255)
    pal=[c(hw(cx+i,cy)) for i in range(16 if bpp==0 else 256)]
    for y in range(256):
        for x in range(256):
            w=hw(X+(x>>2 if bpp==0 else x>>1),Y+y)
            im.putpixel((x,y),pal[w>>4*(x&3)&15] if bpp==0 else pal[w>>8*(x&1)&255])
    return im
def tris(m):
    out=[]
    for vs,fl,a,b,c,cl,tp,col in m['P']:
        P=[(m['pos'][i][0],m['pos'][i][2],-m['pos'][i][1]) for i in vs]
        if fl&2:out.append((P,[(u/256,1-(v+.5)/256) for u,v in(a,b,c)],f'{cl:x}_{tp:x}',0))
        else:out.append((P,None,(col&255,col>>8&255,col>>16&255),0))
    return out
def pic(job):
    lv,nm,vr,size,yaw,mi=job
    x,L=g.objects(lv);m=g.model(x,L[nm],mi);t=tris(m);v=g.vram(vr);F={}
    for q in m['P']:
        if q[1]&2:F.setdefault(f'{q[5]:x}_{q[6]:x}',(q[5],q[6]))
    F={k:texture(v,*a) for k,a in F.items()}
    zs=[p[1] for q in t for p in q[0]];h=max((max(zs)-min(zs))/2*1.12,90)
    for q in range(2):
        r=render(t,size,yaw,(0,(max(zs)+min(zs))/2,0),h,faces=F,ss=2)
        if q==0:
            t2=[(P[::-1],u and u[::-1],c,b) for P,u,c,b in t];r2=render(t2,size,yaw,(0,(max(zs)+min(zs))/2,0),h,faces=F,ss=2)
            break
    return r,r2,len(m['P']),len(m['pos']),len(m['bones'])
if __name__=='__main__':
    J=[(3,'gex',18,(300,420),y,0) for y in(0,.6,1.57,3.14)]
    # each costume once, with the texture memory of the level it is in
    lev={15:18,21:24,27:31,35:40,43:48,45:50,53:58,55:61,62:66,67:70,74:77,85:88,91:97,92:98,106:115,107:116,111:118,121:125,127:132,129:134,136:139,144:156,161:164}
    seen={}
    for lv,vr in lev.items():
        for nm in g.objects(lv)[1]:
            if (nm.startswith('gex') or nm in('indygex','changex')) and nm not in('gexhead','gexeyes','gextin','gexchar','gexicea','gexiceb','gexicec','gexiced') and nm not in seen:
                try:
                    if len(g.model(*(lambda a:(a[0],a[1][nm]))(g.objects(lv)))['P'])>150:seen[nm]=(lv,nm,vr,(230,300),.5,0)
                except Exception as e:print(nm,repr(e))
    J+=list(seen.values())
    with get_context('fork').Pool(4) as p:R=p.map(pic,J)
    W=Image.new('RGB',(1610,430+310*((len(J)-4+6)//7)),(90,110,140));d=ImageDraw.Draw(W)
    for i,(r,r2,a,b,c) in enumerate(R):
        x,y=(i*320,0) if i<4 else ((i-4)%7*230,430+(i-4)//7*310)
        W.paste(r,(x,y),r);d.text((x+4,y+4),f'{J[i][1]} {a}t {b}v {c}b',fill='white')
    W.save('@WORKSPACE@/previews/gex.png');print(len(J)-4,'costumes')
    R[1][1].save('@WORKSPACE@/previews/gexflip.png')
