import sys;sys.path.insert(0,'@WORKSPACE@/shantae/tools')
import melee as M,hsd
from PIL import Image,ImageDraw
d,sk=M.skeleton();f,r=hsd.fighter();A=hsd.actions(f,r)
L=[int(x) for x in sys.argv[2].split(',')]
o=Image.new('RGB',(12*110,len(L)*100));g=ImageDraw.Draw(o)
for row,k in enumerate(L):
    a=M.Anim(A[k][1],A[k][2])
    for c in range(12):
        t=a.frames*c/11;R,T=M.world(sk,a,t);P=lambda p:(c*110+45+p[2]*2.6,row*100+88-p[1]*3.4)
        for j,b in enumerate(sk):
            if b['parent'] not in(None,0):g.line((*P(T[b['parent']]),*P(T[j])),fill='magenta' if 15<j<66 else 'yellow' if j<16 else 'white' if 88<=j<96 else 'cyan')
    g.text((2,row*100+2),f"{k} {A[k][0].split('ACTION_')[1][:12]} {a.frames:.0f}",fill='red')
o.save(sys.argv[1])
