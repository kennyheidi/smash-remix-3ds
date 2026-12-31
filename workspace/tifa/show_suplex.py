import sys
sys.path.insert(0,'@REPOSITORY@/3ds/tools')
import tifa_kicks as K,tifa_suplex as X
sys.modules['anim']=K.tool('anim');L=K.tool('look');made=X.animations(L.pak,L.blob,L.B.SCALES);b=X.Body(L.pak,L.blob,L.B.SCALES)
print([len(m[0]) for m in made]);import numpy as np;from multiprocessing import get_context
S=300;Z=S/1500
def cell(a):
    i,t=a;data,slots=made[i];W=L.A.pose(data,[s for s in slots if s[0]<25],t,0,L.REST,L.B.SCALES)
    tris,faces=L.B.picture_tris([(j,[L.A.apply_row(L.A.apply_row(p,L.INV[j]),W[j]) for p in Q],r,uv) for j,Q,r,uv in L.TR])
    img=L.render(tris,(S,S),1.57,(0,520,0),750,0,faces,ss=1);c=L.Image.new('RGB',(S,S),(96,116,146));d=L.ImageDraw.Draw(c);d.rectangle((0,int(S*.5+520*Z),S,S),fill=(60,84,70));c.paste(img,(0,0),img)
    if i:
        h=K.between(X.SUPLEX,t);m=b.posed(h);T,P=X.held(t,m,h);px=lambda v:(S/2+v[2]*Z,S/2-(v[1]-520)*Z)
        if t<=26:
            for u in ((0,-300,0),(0,280,0)):d.line((*px(P),*px(P+T@np.array(u))),fill=(255,240,60) if u[1]<0 else (255,60,60),width=4)
    d.text((2,2),f'{i}:{t}',fill='yellow');return c
J=[(0,t) for t in range(0,38,3)]+[(1,t) for t in range(0,58,2)]
with get_context('fork').Pool(6) as p:f=p.map(cell,J)
w=9;o=L.Image.new('RGB',(w*210,210*-(-len(f)//w)))
for i,c in enumerate(f):o.paste(c.resize((210,210)),(i%w*210,i//w*210))
o.save(sys.argv[1])
