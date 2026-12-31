import struct
import numpy as np
from PIL import Image
def c565(v):return((v>>11)*255//31,(v>>5&63)*255//63,(v&31)*255//31,255)
def c5a3(v):return((v>>10&31)*255//31,(v>>5&31)*255//31,(v&31)*255//31,255) if v&0x8000 else((v>>8&15)*17,(v>>4&15)*17,(v&15)*17,(v>>12&7)*255//7)
def image(d,to):
    im=d.p(to+0x4C)
    if im is None:return None
    a=d.p(im);w,h,f=d.h(im+4),d.h(im+6),d.u(im+8);tl=d.p(to+0x50);o=np.zeros((h+8,w+8,4),np.uint8);b=d.d
    pal=None
    if tl is not None:
        pa,pf,n=d.p(tl),d.u(tl+4),d.h(tl+0xC);pal=[(c565 if pf==1 else c5a3 if pf==2 else (lambda v:(v&255,)*3+(v>>8,)))(d.h(pa+2*i)) for i in range(n)]
    bw,bh={0:(8,8),1:(8,4),2:(8,4),3:(4,4),4:(4,4),5:(4,4),6:(4,4),8:(8,8),9:(8,4),14:(8,8)}[f]
    for y in range(0,h,bh):
        for x in range(0,w,bw):
            if f==14:
                for sy,sx in((0,0),(0,4),(4,0),(4,4)):
                    p,q,bits=struct.unpack_from('>HHI',b,a);a+=8;A,B=c565(p),c565(q)
                    C=[A,B]+([tuple((2*i+j)//3 for i,j in zip(A,B)),tuple((i+2*j)//3 for i,j in zip(A,B))] if p>q else [tuple((i+j)//2 for i,j in zip(A,B)),(0,0,0,0)])
                    for k in range(16):o[y+sy+k//4,x+sx+k%4]=C[bits>>(30-2*k)&3]
                continue
            if f==6:
                for k in range(16):o[y+k//4,x+k%4]=(b[a+2*k+1],b[a+32+2*k],b[a+33+2*k],b[a+2*k])
                a+=64;continue
            for k in range(bw*bh):
                yy,xx=y+k//bw,x+k%bw
                if f in(0,8):
                    v=b[a+k//2]>>(4 if k%2==0 else 0)&15;c=pal[v] if f==8 else (v*17,)*3+(255,)
                elif f in(1,9,2):
                    v=b[a+k];c=pal[v] if f==9 and v<len(pal) else (v,)*3+(255,) if f==1 else ((v&15)*17,)*3+((v>>4)*17,)
                else:
                    v=d.h(a+2*k);c={3:lambda v:(v&255,)*3+(v>>8,),4:c565,5:c5a3}[f](v)
                if yy<h+8 and xx<w+8:o[yy,xx]=c
            a+={0:32,1:32,2:32,8:32,9:32,3:32,4:32,5:32}[f]
    return Image.fromarray(o[:h,:w],'RGBA')
def material(d,m):
    """(diffuse colour, texture image or None, (repeat u, repeat v))"""
    t=d.p(m+8);c=d.p(m+0xC);col=tuple(d.d[c+4:c+8]) if c is not None else (255,)*4
    while t is not None and (d.u(t+0x40)&15)!=0:t=d.p(t+4)
    return col,(image(d,t) if t is not None else None),(1,1) if t is None else (d.d[t+0x3C],d.d[t+0x3D])
