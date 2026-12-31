"""Voice clips of VOICE.DAT: a 2 kB header (lip movement), then PlayStation ADPCM at 11025 Hz."""
import struct,glob,wave,array,os
from multiprocessing import get_context
d=open(glob.glob('@WORKSPACE@/gex/big/019_*')[0],'rb').read();OUT=os.path.expanduser('@WORKSPACE@/gex/voices/')
H=[] if __name__!='__main__' else [i for i in range(len(d)//2048) if d[i*2048+2032:i*2048+2048]==b'c:\\g3\\sounds\\voi']+[len(d)//2048]
K=((0,0),(60,0),(115,-52),(98,-55),(122,-60))
def one(k):
    a=[];p=q=0
    for o in range((H[k]+1)*2048,H[k+1]*2048,16):
        s,f=d[o]&15,min(d[o]>>4,4)
        for b in d[o+2:o+16]:
            for n in(b&15,b>>4):
                v=((n-16 if n>7 else n)<<12>>s)+((p*K[f][0]+q*K[f][1]+32)>>6);v=max(-32768,min(32767,v));q,p=p,v;a.append(v)
    e=len(a)
    while e and abs(a[e-1])<60:e-=1
    a=a[:e]
    if max(map(abs,a),default=0)<400:return k,0,0
    with wave.open(OUT+f'{k:03d}.wav','wb') as w:w.setparams((1,2,11025,0,'NONE',''));w.writeframes(array.array('h',a).tobytes())
    return k,len(a)/11025,d[H[k]*2048+4]
if __name__=='__main__':
    with get_context('fork').Pool(4) as p:R=p.map(one,range(len(H)-1))
    g=[r for r in R if r[1]];print(len(H)-1,'clips',len(g),'with sound',round(sum(r[1] for r in g)/60,1),'min; lip frames per second',sorted(round(r[2]/r[1]) for r in g)[::max(1,len(g)//12)])
    print('under 1 s',sum(r[1]<1 for r in g),'1-3 s',sum(1<=r[1]<3 for r in g),'over 3 s',sum(r[1]>=3 for r in g))
