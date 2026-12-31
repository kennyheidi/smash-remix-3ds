import struct,glob,sys
sys.path.insert(0,'@WORKSPACE@/shantae/tools')
from hsd import Dat,fighter
iso=glob.glob('@WORKSPACE@/Super Smash Bros. Melee*.iso')[0]
def files(names):
    f=open(iso,'rb');f.seek(0x424);o,n=struct.unpack('>II',f.read(8));f.seek(o);t=f.read(n);c=struct.unpack_from('>I',t,8)[0];out={}
    for i in range(1,c):
        a,b,l=struct.unpack_from('>III',t,i*12)
        if a>>24:continue
        s=t[c*12+(a&0xFFFFFF):];s=s[:s.index(b'\0')].decode('latin1')
        if s in names:f.seek(b);out[s]=f.read(l)
    return out
def attrs(d,r):return [d.f(d.p(r)+4*i) for i in range(0x60)]
if __name__=='__main__':
    F=files({'PlMr.dat','PlCa.dat','PlZd.dat'})
    T={'shan':attrs(*fighter())}
    for k,b in F.items():d=Dat(b);T[k]=attrs(d,next(v for n,v in d.roots.items() if n.startswith('ftData')))
    for i in range(0x25):print(hex(4*i),{k:round(v[i],3) for k,v in T.items()})
    sys.path.insert(0,'@REPOSITORY@/3ds/tools')
    import install_gex as g
    from install_pichu import payload
    pak=(g.ASSETS/'reloc.pak').read_bytes()
    from install_robert_moves import motion_rows
    d=payload(pak,0xEC)[0]
    print('falcon',[round(x,3) for x in struct.unpack_from('>30f',d,0x488)])
    for fid in range(0xC0,0x100):
        try:d=payload(pak,fid)[0]
        except Exception:continue
        for at in range(0,min(len(d)-120,0x900),4):
            v=struct.unpack_from('>30f',d,at)
            if .7<v[0]<1.6 and 20<v[1]<200 and .02<v[19]<.1 and 1<v[22]<6 and 30<v[23]<90:print(hex(fid),hex(at),[round(x,3) for x in v]);break
