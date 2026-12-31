"""Effect samples that every level's sample file (PMSa) starts with: length, loudness and how the pitch moves."""
import glob,wave,array,numpy as np
from voice import K
B='@WORKSPACE@/gex/big/'
def split(f):
    d=open(f,'rb').read()[8:];out=[];a=0
    a=16 if 0 else 0
    for o in range(0,len(d)-15,16):
        if d[o+1]&1:
            out.append(d[a:o+16]);a=o+16
    return out
def dec(s):
    p=q=0;a=[]
    for o in range(0,len(s)-15,16):
        sh,f=s[o]&15,min(s[o]>>4,4)
        for b in s[o+2:o+16]:
            for n in(b&15,b>>4):
                v=((n-16 if n>7 else n)<<12>>sh)+((p*K[f][0]+q*K[f][1]+32)>>6);v=max(-32768,min(32767,v));q,p=p,v;a.append(v)
    return a
if __name__=='__main__':
    L=[split(f) for f in sorted(glob.glob(B+'*.bin')) if open(f,'rb').read(4)==b'PMSa'];from collections import Counter
    c=Counter(s for l in L for s in set(l));print(len(L),[len(l) for l in L]);k=0
    for s,n in c.most_common():
        if n<18:break
        a=np.array(dec(s),float);
        if len(a)<400 or abs(a).max()<800:continue
        R=11025;i=[l.index(s) for l in L if s in l][0];w=512;tr=[]
        for o in range(0,len(a)-w,max(256,(len(a)-w)//8)):
            q=abs(np.fft.rfft(a[o:o+w]*np.hanning(w)));q[:3]=0;tr.append(int(q.argmax()*R/w) if q.max()>3e4 else 0)
        print(k,'in',n,'place',i,'len %.2f'%(len(a)/R),'peak',int(abs(a).max()),tr[:10])
        with wave.open(f'@WORKSPACE@/gex/sfx/{k:03d}.wav','wb') as h:h.setparams((1,2,R,0,'NONE',''));h.writeframes(array.array('h',a.astype(int).tolist()).tobytes())
        k+=1
