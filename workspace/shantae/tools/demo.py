import sys;sys.path.insert(0,'@WORKSPACE@/shantae/tools')
import melee as M,hsd,struct
def load(name='GmRstMZd.dat'):
    b=open(hsd.D+name,'rb').read();o=0x20;out=[]
    size=struct.unpack_from('>I',b)[0];end=0x20+struct.unpack_from('>I',b,4)[0]
    while o+32<=end:
        n=struct.unpack_from('>I',b,o)[0]
        if n<0x40 or o+n>len(b):break
        d=hsd.Dat(b[o:o+n]);out.append((next(iter(d.roots)),M.Anim(0,n,b[o:o+n])));o+=n+(-n%32)
    return out
if __name__=='__main__':
    for x in ('GmRstMZd.dat',):
        for i,(n,a) in enumerate(load(x)):print(i,n.split('_ACTION_')[-1],a.frames,len(a.tracks))
