"""Skeleton and animations of the Melee mod."""
import struct,functools
import numpy as np
from hsd import *
def euler(x,y,z):
    cx,sx,cy,sy,cz,sz=np.cos(x),np.sin(x),np.cos(y),np.sin(y),np.cos(z),np.sin(z)
    return np.array([[cy*cz,sx*sy*cz-cx*sz,cx*sy*cz+sx*sz],[cy*sz,sx*sy*sz+cx*cz,cx*sy*sz-sx*cz],[-sy,sx*cy,cx*cy]])
def skeleton(path=D+'PlStNr/PlStNr.dat'):
    d=Dat(open(path,'rb').read());r=next(v for k,v in d.roots.items() if k.endswith('_joint') and 'matanim' not in k)
    out=[]
    def walk(o,p):
        while o is not None:
            i=len(out);out.append(dict(parent=p,flags=d.u(o+4),off=o,srt=[d.f(o+0x14+4*k) for k in range(9)],dobj=d.p(o+0x10),env=d.p(o+0x38)))
            c=d.p(o+8)
            if c is not None:walk(c,i)
            o=d.p(o+0xC)
    walk(r,None);return d,out
def fobj(b,vf,sf,n):
    """Keys: (op, value, slope, wait)."""
    def num(o,f):
        t=f>>5;s=1/(1<<(f&31))
        if t==0:return struct.unpack_from('<f',b,o)[0],4
        return struct.unpack_from({1:'<h',2:'<H',3:'b',4:'B'}[t],b,o)[0]*s,{1:2,2:2,3:1,4:1}[t]
    o=0;K=[]
    while o<n:
        c=b[o];o+=1;op=c&15;k=(c>>4&7);sh=3
        while c&0x80:c=b[o];o+=1;k|=(c&0x7F)<<sh;sh+=7
        for _ in range(k+1):
            if o>=n:break
            v=s=0.0
            if op in(1,2,3,4,6):v,q=num(o,vf);o+=q
            if op in(4,5):s,q=num(o,sf);o+=q
            w=0
            if op!=5:
                sh=0
                while o<n:
                    c2=b[o];o+=1;w|=(c2&0x7F)<<sh;sh+=7
                    if not c2&0x80:break
            K.append((op,v,s,w))
    return K
def curve(K,start):
    """Knots (time, value, slope in, slope out, op of the stretch after)."""
    out=[];t=-start;slope=None
    for op,v,s,w in K:
        if op==5:
            if out:out[-1][3]=s
            continue
        sl=s if op==4 else 0.0
        out.append([t,v,sl,sl,op]);t+=w
    return out
def value(C,t):
    if t<=C[0][0]:return C[0][1]
    for a,b in zip(C,C[1:]):
        if t<b[0]:
            L=b[0]-a[0]
            if a[4] in(1,6) or L<=0:return a[1]
            u=(t-a[0])/L
            if a[4]==2:return a[1]+(b[1]-a[1])*u
            return (2*u**3-3*u*u+1)*a[1]+(3*u*u-2*u**3)*b[1]+L*((u**3-2*u*u+u)*a[3]+(u**3-u*u)*b[2])
    return C[-1][1]
AJ=open(D+'PlStAJ.dat','rb').read()
class Anim:
    def __init__(s,off,size,blob=AJ):
        d=Dat(blob[off:off+size]);r=next(iter(d.roots.values()));s.frames=d.f(r+8)
        n=d.p(r+12);t=d.p(r+16);s.tracks=[]
        while d.d[n]!=255:
            j={}
            for _ in range(d.d[n]):
                ln,st=d.h(t),struct.unpack_from('>h',d.d,t+2)[0];ty,vf,sf=d.d[t+4:t+7];p=d.p(t+8)
                j[ty]=curve(fobj(d.d[p:p+ln],vf,sf,ln),st);t+=12
            s.tracks.append(j);n+=1
    def srt(s,j,rest,t):
        v=list(rest)
        if j<len(s.tracks):
            for ty,c in s.tracks[j].items():
                k={1:0,2:1,3:2,5:6,6:7,7:8,8:3,9:4,10:5}.get(ty)
                if k is not None:v[k]=value(c,t)
        return v
def world(sk,anim=None,t=0):
    R=[];T=[]
    for j,b in enumerate(sk):
        v=anim.srt(j,b['srt'],t) if anim else b['srt']
        r=euler(*v[:3]);o=np.array(v[6:9]);p=b['parent']
        if p is None:R.append(r);T.append(o)
        else:R.append(R[p]@r);T.append(R[p]@o+T[p])
    return R,T
