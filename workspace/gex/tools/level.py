"""Gex 3 level geometry: terrain of an unpacked level as triangles, for scenery."""
import sys;sys.path.insert(0,'@WORKSPACE@/gex/tools')
import struct,gex3 as g
def terrain(i):
    x,L=g.objects(i);t,=struct.unpack_from('<I',x,0);T=struct.unpack_from('<22I',x,t)
    nv,ncol,nf=T[6],T[7],T[8];vo,co,fo=T[12],T[13],T[14]
    V=[struct.unpack_from('<3hH',x,vo+8*k) for k in range(nv)];F=[struct.unpack_from('<3H2BI',x,fo+12*k) for k in range(nf)]
    return x,L,T,V,F
def intros(i):
    x,L,T,V,F=terrain(i);n,o=T[4],T[5];return x,n,o
if __name__=='__main__':
    from collections import Counter
    for i in(15,43,144):
        x,L,T,V,F=terrain(i);print(i,[hex(a) for a in T]);print(V[:3])
        for k in(0,1,2,50,51,400):print(' f',F[k],x[T[14]+12*k:T[14]+12*k+12].hex())
        print(max(max(f[:3]) for f in F),len(V),Counter(f[3] for f in F).most_common(8),Counter(f[4] for f in F).most_common(8),Counter(f[5]&3 for f in F),hex(min(f[5] for f in F)),hex(max(f[5] for f in F)))
        for a in(T[0],T[5],T[13],T[15],T[16],T[17],T[18],T[19]):print(' ',hex(a),x[a:a+64].hex(' ',4))
        print([(min(v[k] for v in V),max(v[k] for v in V)) for k in range(4)])
