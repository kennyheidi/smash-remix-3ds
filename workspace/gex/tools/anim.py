"""Gex 3 animations: keys(i) -> name, list over frames of (rot[40], trans[40]), angles in 1/4096 turns."""
import sys,struct,re
sys.path.insert(0,'@WORKSPACE@/gex/tools')
import gex3
SRC=open('@WORKSPACE@/gex/src/soulre/src/Game/G2/ANIMG2.c').read()
tab=lambda n:[int(v,0) for v in re.search(n+r'\[\] = \{(.*?)\}',SRC,re.S).group(1).replace('\n',' ').split(',') if v.strip()]
IDX,STEP=tab('_indexTable'),tab('_stepSizeTable')
X,_=gex3.drm(3);M=gex3.model(X,0);BONES=M['bones'];N=len(BONES)
s16=lambda v:(v&0xFFFF)-((v&0x8000)<<1)
def channel(w,o,n):
    """The keys of one channel at word o, and the word after it."""
    kind=w[o]>>13
    if kind in(0,7):return [s16(v) for v in w[o:o+n]],o+n
    if kind==1:return [(w[o]&0xFFF)-(w[o]&0x1000)]*n,o+1
    if kind==2:
        i,v,out=w[o]&0xFF,w[o+1],[s16(w[o+1])]
        for k in range(n-1):
            t=w[o+2+(k>>2)]>>((k&3)*4);step=STEP[i];i=max(0,min(63,i+IDX[t&15]));d=step>>3
            if t&4:d+=step
            if t&2:d+=step>>1
            if t&1:d+=(step>>2)+(step&1)
            v+=-d if t&8 else d;out.append(s16(v))
        return out,o+2+((n+2)>>2)
    if kind==3:
        size=w[o]&0xFFF;out=[];base=s16(w[o+1])
        for c in w[o+2:o+size]:
            l=c&31;off=s16(c)>>5
            out+=[s16(base+int(off*t/l)) for t in range(l)] if l else [];base+=off
        out.append(s16(base));return (out+[out[-1]]*n)[:n],o+size
    raise ValueError(f'type {kind}')
def pointers():return struct.unpack_from(f'<{M["na"]}I',X,M['an'])
def keys(i,info=False):
    p=pointers()[i];a,n,fl,data,nm=struct.unpack_from('<2H3I',X,p)
    name=X[nm:nm+8].split(b'\0')[0].decode('latin1');act=X[fl];bits=(3*N+7)&~7;at=fl*8+8;F={}
    big=int.from_bytes(X[fl:fl+64],'little')
    for t,b in(('r',1),('s',2),('t',4)):
        if act&b:F[t]=[big>>(at-fl*8+3*k)&7 for k in range(N)];at+=bits
    w=struct.unpack_from(f'<{(len(X)-data)//2}H',X,data) if (len(X)-data)%2==0 else struct.unpack_from(f'<{(len(X)-data)//2}H',X,data)
    o=0;R=[[(0,0,0)]*N for _ in range(n)];T=[[tuple(b[2]) for b in BONES] for _ in range(n)];kinds=[0]*8
    for b in range(N):
        for t in 'rst':
            f=F.get(t,[0]*N)[b]
            for ax in range(3):
                if f>>ax&1:
                    kinds[w[o]>>13]+=1;v,o=channel(w,o,n)
                    if t!='s':
                        G=R if t=='r' else T
                        for k in range(n):q=list(G[k][b]);q[ax]=v[k];G[k][b]=tuple(q)
    return (name,R,T,dict(a=a,frames=n,act=act,start=data,end=data+2*o,kinds=kinds)) if info else (name,R,T)
if __name__=='__main__':
    P=pointers();S=sorted(set(P))
    for i in range(len(P)):
        try:
            nm,R,T,d=keys(i,True);nx=[q for q in S if q>P[i]];e=(nx[0] if nx else 0)
            print(i,nm,'OK' if sum(d['kinds'])==d['a'] else '??',d['a'],d['frames'],d['kinds'],'gap to next',e-d['end'] if e else '-')
        except Exception as x:print(i,'FAILED',type(x).__name__,x)
