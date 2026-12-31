"""Flat-shaded software render of the mesh: used for a look, the portrait and the stock icon."""
import math
from PIL import Image
from dae import load,SRC
def tris():
    """(points x,y,z with y up and z forward, uvs, rgb or texture name, bone)"""
    parts,_=load();out=[]
    for name,bone,t in parts:
        for tr,ma in t:
            P=[(v[0][0],v[0][2],-v[0][1]) for v in tr]
            tex=None if 'vertex' in ma else ma
            out.append((P,[v[1] for v in tr],tuple(round(x*255) for x in tr[0][2][:3]) if not tex else tex,bone))
    return out
def render(ts,size,yaw,centre,half,pitch=0,faces=None,bg=(0,0,0,0),ss=4,recolour=None):
    W,H=size[0]*ss,size[1]*ss;img=Image.new('RGBA',(W,H),bg);px=img.load();zb=[[-1e9]*W for _ in range(H)]
    cy,sy=math.cos(yaw),math.sin(yaw);cp,sp=math.cos(pitch),math.sin(pitch);k=H/2/half
    def rot(p):
        x,y,z=p[0]-centre[0],p[1]-centre[1],p[2]-centre[2]
        x,z=x*cy+z*sy,-x*sy+z*cy; y,z=y*cp-z*sp,y*sp+z*cp
        return x,y,z
    for P,uv,col,bone in ts:
        q=[rot(p) for p in P];s=[(W/2+x*k,H/2-y*k,z) for x,y,z in q]
        a,b,c=q;n=[(b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]),(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]),(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])]
        l=math.sqrt(sum(v*v for v in n)) or 1
        if n[2]<=0: continue
        sh=.62+.38*max(0,(n[0]*-.3+n[1]*.5+n[2]*.8)/l)
        (x0,y0,z0),(x1,y1,z1),(x2,y2,z2)=s;d=(y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
        if abs(d)<1e-9: continue
        im=faces[col] if isinstance(col,str) else None
        rgb=None if im else (recolour or {}).get(col,col)
        for y in range(max(0,int(min(y0,y1,y2))),min(H,int(max(y0,y1,y2))+2)):
            for x in range(max(0,int(min(x0,x1,x2))),min(W,int(max(x0,x1,x2))+2)):
                u=((y1-y2)*(x+.5-x2)+(x2-x1)*(y+.5-y2))/d;v=((y2-y0)*(x+.5-x2)+(x0-x2)*(y+.5-y2))/d;w=1-u-v
                if min(u,v,w)<-1e-6: continue
                z=u*z0+v*z1+w*z2+(.02*k if im else 0)
                if z<=zb[y][x]: continue
                if im:
                    tu=u*uv[0][0]+v*uv[1][0]+w*uv[2][0];tv=u*uv[0][1]+v*uv[1][1]+w*uv[2][1]
                    t=im.getpixel((int(tu%1*im.width)%im.width,int((1-tv)%1*im.height)%im.height))
                    if t[3]<128: continue
                    px[x,y]=t[:3]+(255,);zb[y][x]=z;continue
                zb[y][x]=z;px[x,y]=tuple(min(255,int(c*sh)) for c in rgb)+(255,)
    return img.resize(size,Image.Resampling.LANCZOS) if ss>1 else img
if __name__=='__main__':
    ts=tris();mats={t[2] for t in ts if isinstance(t[2],str)};print(mats)
    for t in ts:
        if isinstance(t[2],str): print(t[2],[tuple(round(c,2) for c in p) for p in t[0]],[tuple(round(c,2) for c in u) for u in t[1]])
    e=Image.open(SRC/'eye1.png').convert('RGBA');mo=Image.open(SRC/'mouth1.png').convert('RGBA')
    f={'aahcMaterial-material':e,'aahdMaterial-material':e,'aaheMaterial-material':mo}
    W=Image.new('RGB',(1200,420),(90,110,140));c=(0,14.3,0)
    for i,(y,ce,h) in enumerate(((0,c,15),(.6,c,15),(1.57,c,15),(3.14,c,15),(.35,(0,23,0),6.5))):
        r=render(ts,(240,420),y,ce,h if i<4 else 11,faces=f,ss=2);W.paste(r,(i*240,0),r)
    W.save('@WORKSPACE@/previews/tv.png')
