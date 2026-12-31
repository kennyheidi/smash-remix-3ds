import sys;sys.path.insert(0,'.')
from mesh import *;import hsd
d,sk=skeleton();P=parts(d,sk);print(len(P),'parts',sum(len(p[3]) for p in P),'triangles')
R,T=world(sk)
for n,ji,m,t in P:
    q=np.array([v for _,_,q,_ in posed(d,sk,P,R,T,{n}) for v in q])
    if len(q):print(n,ji,len(t),q.min(0).round(1),q.max(0).round(1),sorted({b for tt in t for v in tt for b,_ in v[2]})[:8])
f,r=hsd.fighter();o=f.p(r+8);print([hex(f.u(o+4*i)) for i in range(8)])
