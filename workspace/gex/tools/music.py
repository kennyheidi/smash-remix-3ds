"""The songs on the user's own Gex 3 disc: a bank (aSND: programs, tones, wave offsets), its samples (aSMP) and MIDI-like events (aSEQ), played
the way the game's sound library does. python3 music.py list | music.py render BANK SEQ OUT.wav [seconds]"""
import glob,struct,sys,wave,numpy as np
B='@WORKSPACE@/gex/big/';R=32000
K=[(0,0),(60,0),(115,-52),(98,-55),(122,-60)]
def smp(d,o):
    p=q=0;a=[];loop=None;o+=8
    while o+16<=len(d):
        sh,f,fl=d[o]&15,min(d[o]>>4,4),d[o+1]
        if fl&4:loop=len(a)
        for b in d[o+2:o+16]:
            for n in(b&15,b>>4):
                v=((n-16 if n>7 else n)<<12>>sh)+((p*K[f][0]+q*K[f][1]+32)>>6);v=max(-32768,min(32767,v));q,p=p,v;a.append(v)
        o+=16
        if fl&1:
            if not fl&2:loop=None
            break
    return np.array(a,float),loop
def bank(name):
    d=open(glob.glob(B+name+'*')[0],'rb').read();P=d[11];Z,W,S,L=struct.unpack_from('<4H',d,12);o=0x80
    pr=[struct.unpack_from('<2H2B',d,o+i*8) for i in range(P)];o+=P*8
    to=[struct.unpack_from('<6BbB',b'',0) if 0 else struct.unpack_from('<5Bb4B2Hh',d,o+i*16) for i in range(Z)];o+=Z*16
    return d,pr,to,struct.unpack_from(f'<{W}I',d,o),[d.index(b'QESa')]and[i for i in range(len(d)) if d[i:i+4]==b'QESa']
def events(d,o):
    tempo,ppq=struct.unpack_from('<IH',d,o+4);p=o+12;t=0;st=0;out=[]
    while p<len(d):
        n=0
        while 1:
            b=d[p];p+=1;n=n<<7|b&127
            if b<128:break
        t+=n*tempo/ppq/1e6
        if d[p]==255:
            k,l=d[p+1],d[p+2];x=d[p+3:p+3+l];p+=3+l;out.append((t,255,k,x))
            if k==5 and l==3:tempo=int.from_bytes(x,'big')
            if k in(0x44,0x2f):break
            continue
        if d[p]&128:st=d[p];p+=1
        l=1 if st>>4 in(12,13) else 2;out.append((t,st,d[p],d[p+1] if l==2 else 0));p+=l
    return out,t
def env(a1,a2,n,off):
    """The console's envelope, 32 samples a step. n samples long, released at off."""
    def rate(r,down,exp,lev):
        sh,s=r>>2,r&3;st=(-8+s if down else 7-s)<<max(0,11-sh);cy=1<<max(0,sh-11)
        if exp and down:st=st*lev/32768
        if exp and not down and lev>0x6000:cy*=4
        return st/cy
    ar,ax,dr,sl=a1>>8&127,a1>>15,a1>>4&15,min(32767,((a1&15)+1)*2048);sr,sd,sx=a2>>6&127,a2>>14&1,a2>>15;rr,rx=a2&31,a2>>5&1
    lv=0.;ph=0;S=32;out=np.zeros(n//S+2);g=44100/R
    for i in range(len(out)):
        if i*S>=off and ph<3:ph=3
        r=[rate(ar,0,ax,lv),rate(dr<<2,1,1,lv),rate(sr,sd,sx,lv),rate(rr<<2,1,rx,lv)][ph]
        lv+=r*S*g
        if ph==0 and lv>=32767:lv=32767;ph=1
        elif ph==1 and lv<=sl:lv=sl;ph=2
        lv=min(32767,max(0,lv));out[i]=lv
        if ph==3 and lv<=0:break
    return np.interp(np.arange(n),np.arange(len(out))*S,out)/32767
def render(name,sm,k,limit=None,solo=None):
    d,pr,to,wv,sq=bank(name);s=open(glob.glob(B+sm+'*')[0],'rb').read();ev,T=events(d,sq[k]);T=min(T,limit or T);N=int((T+4)*R);mix=np.zeros((N,2));wet=np.zeros((N,2));cache={}
    pg=list(range(16));vol=[127]*16;pan=[64]*16;bend=[0]*16;on={};notes=[]
    for t,st,a,b in ev:
        c=st&15;h=st>>4
        if st==255:continue
        if t>T:break
        if h==9 and b:notes.append([t,None,c,a,b,pg[c],vol[c],pan[c],bend[c]]);on.setdefault((c,a),[]).append(notes[-1])
        elif h in(8,9):
            for x in on.pop((c,a),[]):x[1]=t
        elif h==11 and a==7:vol[c]=b
        elif h==11 and a==10:pan[c]=b
        elif h==12:pg[c]=a
        elif h==14:bend[c]=((b<<7|a)-8192)/8192
    sqv=lambda v:((v+1)**2-1)/16383
    pn=lambda q:(sqv(128-q-0) if q>64 else 1,sqv(q) if q<63 else 1)
    for t,e,c,a,v,p,cv,cp,bd in notes:
        if p>=len(pr):continue
        nt,ft,pv,pp=pr[p]
        for z in to[ft:ft+nt]:
            _,_,tv,tp,cn,fine,lo,hi,mode,pbm,a1,a2,w=z
            if not lo<=a<=hi or w<0:continue
            if w not in cache:cache[w]=smp(s,wv[w])
            x,loop=cache[w]
            if len(x)<2:continue
            rt=44100/R*2**((a-cn+fine/128+bd*pbm)/12);i0=int(t*R);off=int(((e or T)-t)*R);n=min(N-i0,off+3*R)
            if loop is None:n=min(n,int(len(x)/rt))
            if n<=0:continue
            pos=np.arange(n)*rt
            if loop is not None:pos=np.where(pos<len(x),pos,loop+(pos-loop)%max(1,len(x)-loop))
            i=pos.astype(int);j=i+1;j=np.where(j>=len(x),loop if loop is not None else len(x)-1,j);f=pos-i
            y=(x[np.minimum(i,len(x)-1)]*(1-f)+x[j]*f)*env(a1,a2,n,off)*sqv(v)*sqv(tv)*sqv(pv)*sqv(cv)
            L1,R1=pn(cp);L2,R2=pn(tp);q=np.stack([y*L1*L2,y*R1*R2],1);mix[i0:i0+n]+=q
            if mode==4:wet[i0:i0+n]+=q
    out=mix.copy()
    for ms,g in((37,.22),(61,.18),(97,.14),(149,.1),(211,.07),(293,.05)):k2=ms*R//1000;out[k2:]+=wet[:-k2,::-1]*g
    return out,len(notes),T
def pairs():
    f=sorted(glob.glob(B+'*.bin'));o=[(open(x,'rb').read(4),x[len(B):][:3]) for x in f]
    import os
    ds=[n for m,n in o if m==b'DNSa'];ps=[(n,os.path.getsize(glob.glob(B+n+'*')[0])) for m,n in o if m==b'PMSa'];return ds,ps
def match(name):
    """The sample file after the bank whose blocks end right before each wave's start."""
    d,pr,to,wv,sq=bank(name);best=None
    for n,size in pairs()[1]:
        if size<max(wv)+24:continue
        s=open(glob.glob(B+n+'*')[0],'rb').read();ok=sum(1 for w in wv[1:] if w and s[8+w-15]&1);r=(ok/len(wv),-abs(int(n)-int(name)))
        if best is None or r>best[0]:best=(r,n)
    return best
if __name__=='__main__':
    if sys.argv[1]=='list':
        for n in pairs()[0]:
            d,_,_,_,sq=bank(n);print(n,match(n),end=' ')
            for k,o in enumerate(sq):
                try:e,T=events(d,o);print(f'[{k}] {T:.1f}s {sum(1 for x in e if x[1]>>4==9 and x[3])} notes',end='  ')
                except Exception as x:print(k,'??',x,end=' ')
            print()
    else:
        n,k,out=sys.argv[2],int(sys.argv[3]),sys.argv[4];m=match(n);x,c,T=render(n,m[1],k,float(sys.argv[5]) if len(sys.argv)>5 else None)
        g=.89*32767/max(1,abs(x).max());print(n,k,'samples',m,'notes',c,'len %.2f'%T,'peak',round(abs(x).max()))
        with wave.open(out,'wb') as h:h.setnchannels(2);h.setsampwidth(2);h.setframerate(R);h.writeframes((x*g).astype('<i2').tobytes())
