"""Fast numpy render of Gex 3 levels and objects (z up in the files). Triangles: (P[3], uv[3] or None, col[3], texkey)."""
import sys;sys.path.insert(0,'@WORKSPACE@/gex/tools')
import struct,math,numpy as np,gex3 as g
from level import terrain
from PIL import Image,ImageDraw
def page(v,cl,tp):
    X=(tp&15)*64-512;Y=(tp>>4&1)*256;cx=(cl&63)*16-512;cy=cl>>6;bpp=tp>>7&3
    A=np.frombuffer(v[:len(v)//1024*1024],'<u2').reshape(-1,512)
    if A.shape[0]<512:A=np.vstack([A,np.zeros((512-A.shape[0],512),'<u2')])
    n=16 if bpp==0 else 256;pal=A[cy%512][[(cx+i)%512 for i in range(n)]]
    w=A[Y:Y+256][:,[(X+(x>>2 if bpp==0 else x>>1))%512 for x in range(256)]]
    sh=np.array([(4*(x&3) if bpp==0 else 8*(x&1)) for x in range(256)]);c=pal[(w>>sh)&(n-1)].astype(int)
    return np.dstack([(c&31)*255//31,(c>>5&31)*255//31,(c>>10&31)*255//31,(c!=0)*255]).astype(np.uint8)
def level_tris(i,keep=None):
    x,L,T,V,F=terrain(i);co=T[13];to=T[17];out=[]
    for a,b,c,fl,at,q in F:
        P=[V[k][:3] for k in(a,b,c)]
        if keep and not keep(P):continue
        C=[tuple(x[co+4*V[k][3]+j] for j in range(3)) for k in(a,b,c)];o=q>>16
        if at&2==0 and 0 or o==0xffff:out.append((P,None,C,None,fl,at));continue
        u1,v1,cl,u2,v2,tp,u3,v3,_=struct.unpack_from('<BBHBBHBBH',x,to+o);out.append((P,((u1,v1),(u2,v2),(u3,v3)),C,(cl,tp),fl,at))
    return out
def object_tris(i,nm,mi=0):
    x,L=g.objects(i);m=g.model(x,L[nm],mi);out=[]
    for vs,fl,a,b,c,cl,tp,col in m['P']:
        P=[m['pos'][k] for k in vs]
        if fl&2:out.append((P,(a,b,c),[(128,)*3]*3,(cl,tp),fl,0))
        else:out.append((P,None,[(col&255,col>>8&255,col>>16&255)]*3,None,fl,0))
    return out
def render(ts,v,size,eye,at,fov=60,bg=(40,40,60),ortho=None,cull=False,zmax=1e9):
    W,H=size;img=np.zeros((H,W,3),np.uint8);img[:]=bg;zb=np.zeros((H,W));T={}
    e=np.array(eye,float);f=np.array(at,float)-e;f/=np.linalg.norm(f);r=np.cross(f,(0,0,1));r/=np.linalg.norm(r) or 1;u=np.cross(r,f)
    k=H/2/math.tan(math.radians(fov/2))
    for t in ts:
        P=np.array(t[0],float)-e;X=P@r;Y=P@u;Z=P@f
        if ortho:
            k=H/2/ortho;w=1/(Z+1e6);sx=W/2+X*k;sy=H/2-Y*k
        else:
            if Z.min()<20 or Z.min()>zmax:continue
            w=1/Z;sx=W/2+X*w*k;sy=H/2-Y*w*k
        x0,x1=max(0,int(sx.min())),min(W,int(sx.max())+2);y0,y1=max(0,int(sy.min())),min(H,int(sy.max())+2)
        if x0>=x1 or y0>=y1:continue
        d=(sy[1]-sy[2])*(sx[0]-sx[2])+(sx[2]-sx[1])*(sy[0]-sy[2])
        if abs(d)<1e-6 or cull and d>0:continue
        gx,gy=np.meshgrid(np.arange(x0,x1)+.5,np.arange(y0,y1)+.5)
        a=((sy[1]-sy[2])*(gx-sx[2])+(sx[2]-sx[1])*(gy-sy[2]))/d;b=((sy[2]-sy[0])*(gx-sx[2])+(sx[0]-sx[2])*(gy-sy[2]))/d;c=1-a-b
        iz=a*w[0]+b*w[1]+c*w[2];ok=(a>=0)&(b>=0)&(c>=0)&(iz>zb[y0:y1,x0:x1])
        if not ok.any():continue
        C=np.array(t[2],float);col=(a[...,None]*C[0]+b[...,None]*C[1]+c[...,None]*C[2])
        if t[1]:
            if t[3] not in T:T[t[3]]=page(v,*t[3])
            U=np.array(t[1],float);uv=(a[...,None]*w[0]*U[0]+b[...,None]*w[1]*U[1]+c[...,None]*w[2]*U[2])/iz[...,None];uv=np.clip(uv,0,255).astype(int)
            tx=T[t[3]][uv[...,1],uv[...,0]];col=tx[...,:3]*col/128;ok&=tx[...,3]>0
        s=img[y0:y1,x0:x1];s[ok]=np.clip(col,0,255)[ok];zb[y0:y1,x0:x1][ok]=iz[ok]
    return Image.fromarray(img)
