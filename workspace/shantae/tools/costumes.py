import sys,io,zipfile,json
sys.path.insert(0,'@WORKSPACE@/shantae/tools')
import numpy as np
from mesh import *
import tex
out={};base=None
for c in ('Nr','Re','Bu','Gr','Wh'):
    z=zipfile.ZipFile(f'@WORKSPACE@/shantae/melee/PlSt{c}.zip');open(f'@WORKSPACE@/shantae/melee/t.dat','wb').write(z.read(f'PlSt{c}.dat'))
    d,sk=skeleton('@WORKSPACE@/shantae/melee/t.dat');P=parts(d,sk);I={n:tex.material(d,m)[1] for n,_,m,_ in P if n in(2,3,4,5,1)}
    a=np.asarray(I[3])[...,:3].astype(int)
    if base is None:base=a;print({n:i.size for n,i in I.items() if i});I[3].save('@WORKSPACE@/previews/t3.png')
    r,g,b=base[...,0],base[...,1],base[...,2]
    M=dict(cloth=(r>150)&(g<90)&(b<90),gold=(r>200)&(g>180)&(b<150),skin=(r>200)&(g>140)&(g<200)&(b>90)&(b<170),dark=(r<60)&(g<60)&(b<60))
    out[c]={k:[int(x) for x in np.median(a[m],0)] for k,m in M.items() if m.any()};out[c]['hair']=[int(x) for x in np.asarray(I[2])[0,0,:3]]
    print(c,a.shape,out[c],{k:int(m.sum()) for k,m in M.items()})
json.dump(out,open('@WORKSPACE@/shantae/costumes.json','w'))
