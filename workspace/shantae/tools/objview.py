import sys,numpy as np
from PIL import Image
D='@WORKSPACE@/shantae/n64/'
def load():
    V=[];T=[];F=[];m=None;g=None
    for l in open(D+'ShantaeV2.obj'):
        p=l.split()
        if not p:continue
        if p[0]=='v':V.append([float(x) for x in p[1:4]])
        elif p[0]=='vt':T.append([float(x) for x in p[1:3]])
        elif p[0] in 'og':g=p[1] if len(p)>1 else None
        elif p[0]=='usemtl':m=p[1]
        elif p[0]=='f':
            q=[tuple(int(y or 0)-1 for y in x.split('/')[:2]) for x in p[1:]]
            for i in range(1,len(q)-1):F.append((m,g,(q[0],q[i],q[i+1])))
    return np.array(V),np.array(T),F
if __name__=='__main__':
    V,T,F=load();print(len(V),len(F),V.min(0),V.max(0))
