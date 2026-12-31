"""Reader for the mod's Melee files."""
import struct
D='@WORKSPACE@/shantae/melee/'
class Dat:
    def __init__(s,b):
        s.size,s.dsize,s.nrel,s.nroot,s.nref=struct.unpack_from('>5I',b,0);s.d=b[0x20:0x20+s.dsize]
        o=0x20+s.dsize;s.rel=set(struct.unpack_from(f'>{s.nrel}I',b,o));o+=s.nrel*4
        st=o+(s.nroot+s.nref)*8;s.roots={}
        for i in range(s.nroot+s.nref):
            a,n=struct.unpack_from('>2I',b,o+i*8);e=b.index(b'\0',st+n);s.roots[b[st+n:e].decode()]=a
    def u(s,o):return struct.unpack_from('>I',s.d,o)[0]
    def h(s,o):return struct.unpack_from('>H',s.d,o)[0]
    def f(s,o):return struct.unpack_from('>f',s.d,o)[0]
    def p(s,o):return s.u(o) if o in s.rel else None
    def s_(s,o):return s.d[o:s.d.index(b'\0',o)].decode()
def fighter():
    d=Dat(open(D+'PlSt.dat','rb').read());r=next(iter(d.roots.values()));return d,r
def actions(d,r):
    t=d.p(r+0xC);out=[]
    for i in range(311):
        a=t+i*0x18;n=d.p(a);out.append((d.s_(n) if n is not None else None,d.u(a+4),d.u(a+8),d.p(a+0xC),d.u(a+0x10)))
    return out
if __name__=='__main__':
    d,r=fighter();print(d.roots,[ (hex(i),d.p(r+i)) for i in range(0,0x60,4)])
    for i,a in enumerate(actions(d,r)):print(i,(a[0] or '').replace('PlyZelda5K_Share_ACTION_','').replace('_figatree',''),a[2],hex(a[3] or 0),hex(a[4]))
