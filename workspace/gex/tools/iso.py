"""List or extract files of a MODE2/2352 PlayStation image: iso.py IMAGE [OUTDIR]"""
import struct,sys,os
f=open(sys.argv[1],'rb')
def sec(n,raw=False):
    f.seek(n*2352);d=f.read(2352);return d if raw else d[24:24+2048]
def rd(l,s):return b''.join(sec(l+i) for i in range((s+2047)//2048))[:s]
pvd=sec(16);print(pvd[1:6],pvd[40:72]);root=pvd[156:190]
out=[]
def walk(l,s,p):
    d=rd(l,s);o=0
    while o<len(d):
        n=d[o]
        if n==0:o=(o//2048+1)*2048;continue
        r=d[o:o+n];name=r[33:33+r[32]];L,=struct.unpack_from('<I',r,2);S,=struct.unpack_from('<I',r,10);xa=r[33+r[32]+(1-r[32]%2):]
        if name not in(b'\0',b'\1'):
            nm=p+name.decode('ascii','replace').split(';')[0]
            if '..' in nm or nm.startswith('/'):raise SystemExit('bad name')
            if r[25]&2:walk(L,S,nm+'/')
            else:
                attr=struct.unpack_from('>H',xa,4)[0] if len(xa)>=6 else 0
                sub=sec(L,True)[18];out.append((nm,L,S,hex(attr),hex(sub)))
        o+=n
walk(*[struct.unpack_from('<I',root,k)[0] for k in(2,10)],'')
for x in out:print(*x)
if len(sys.argv)>2:
    for nm,L,S,a,sub in out:
        t=os.path.join(sys.argv[2],nm);os.makedirs(os.path.dirname(t) or '.',exist_ok=True)
        with open(t,'wb') as g:
            for i in range((S+2047)//2048):g.write(sec(L+i))
            g.truncate(S)
