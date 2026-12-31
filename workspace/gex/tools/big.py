"""Unpack Gex 3's BIGFILE.DAT into big/NNN_HASH.bin (LZ: 16 flag bits, 1 = copy: 4 bits+8 bits back, 4 bits length-1)."""
import struct,sys
from multiprocessing import get_context
R='@WORKSPACE@/gex/'
d=open(R+'files/BIGFILE.DAT','rb').read()
n,=struct.unpack_from('<I',d);E=[struct.unpack_from('<6I',d,4+i*24) for i in range(n)]
def un(s,size):
    o=bytearray();p=0;L=len(s)
    while len(o)<size and p<L:
        f=s[p]|s[p+1]<<8;p+=2
        for _ in range(16):
            if len(o)>=size or p>=L:break
            if f&1:
                a,b=s[p],s[p+1];p+=2;off=(a&0xf0)<<4|b;ln=(a&15)+1;q=len(o)-off
                if off==0 or q<0:raise ValueError((len(o),off))
                for k in range(ln):o.append(o[q+k])
            else:o.append(s[p]);p+=1
            f>>=1
    return bytes(o),p
def one(i):
    h,s,c,o,_,_=E[i]
    try:r,p=(d[o:o+s],s) if not c else un(d[o:o+c],s)
    except ValueError as e:return i,'BAD',str(e)
    open(R+f'big/{i:03d}_{h:08x}.bin','wb').write(r);return i,len(r)==s,(c and c-p)
if __name__=='__main__':
    with get_context('fork').Pool(4) as p:r=p.map(one,range(n))
    print([x for x in r if x[1] is not True or x[2] not in(0,1,2,3)][:20],len(r))
