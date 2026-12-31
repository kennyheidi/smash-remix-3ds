import sys;sys.path.insert(0,'.')
from mesh import *;from tex import *
d,sk=skeleton();P=parts(d,sk);R,T=world(sk)
def shade(tris,w=240,scale=11,cy=9,yaw=0.6,cx=0,ss=2):
    W=w*ss;buf=np.full((W,W,3),90,np.uint8);z=np.full((W,W),-1e9);c,s=np.cos(yaw),np.sin(yaw)
    for col,img,q,uv in tris:
        q=np.array(q);x=(q[:,0]*c+q[:,2]*s-cx)*scale*ss+W/2;y=W/2-(q[:,1]-cy)*scale*ss;d_=-q[:,0]*s+q[:,2]*c
        n=np.cross(q[1]-q[0],q[2]-q[0]);n=n/(np.linalg.norm(n) or 1);l=.65+.35*abs(n[1]*.5+(-n[0]*s+n[2]*c)*.8)
        den=(y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2])
        if abs(den)<1e-9:continue
        x0,x1,y0,y1=int(max(0,x.min())),int(min(W-1,x.max()+1)),int(max(0,y.min())),int(min(W-1,y.max()+1))
        if x0>x1 or y0>y1:continue
        Y,X=np.mgrid[y0:y1+1,x0:x1+1];a=((y[1]-y[2])*(X-x[2])+(x[2]-x[1])*(Y-y[2]))/den;b=((y[2]-y[0])*(X-x[2])+(x[0]-x[2])*(Y-y[2]))/den;g=1-a-b
        D=a*d_[0]+b*d_[1]+g*d_[2];M=(a>=-1e-6)&(b>=-1e-6)&(g>=-1e-6)&(D>z[y0:y1+1,x0:x1+1])
        if not M.any():continue
        if img is not None and uv[0] is not None:
            U=a*uv[0][0]+b*uv[1][0]+g*uv[2][0];V=a*uv[0][1]+b*uv[1][1]+g*uv[2][1];h_,w_=img.shape[:2]
            t=img[(V%1*h_).astype(int)%h_,(U%1*w_).astype(int)%w_];M&=t[...,3]>100;C=t[...,:3]*l
        else:C=np.broadcast_to(np.array(col[:3])*l,M.shape+(3,))
        buf[y0:y1+1,x0:x1+1][M]=C[M].clip(0,255);z[y0:y1+1,x0:x1+1][M]=D[M]
    return Image.fromarray(np.dstack([buf,np.where(z>-1e8,255,0).astype(np.uint8)])).resize((w,w),Image.LANCZOS)
MAT={}
def mat(m):
    if m not in MAT:
        c,i,rep=material(d,m);MAT[m]=(c,None if i is None else np.asarray(i),rep)
    return MAT[m]
def tris(nums,R=R,T=T):return[(mat(m)[0],mat(m)[1],q,[None if u is None else (u[0]*mat(m)[2][0],u[1]*mat(m)[2][1]) for u in uv]) for _,m,q,uv in posed(d,sk,P,R,T,nums)]
if __name__=='__main__':
    L=[{1,2,3,4,5,6,25,26},{7},{8},{9},{10},{11},{12,13},{14},{15,16},{17},{18},{19},{20},{21}]
    o=Image.new('RGB',(7*240,480))
    for k,n in enumerate(L):
        t=tris(n);q=np.array([v for x in t for v in x[2]]);c=(q.min(0)+q.max(0))/2;e=max(np.ptp(q,0))
        o.paste(shade(t,240,210/e,c[1],0.7,c[0]*np.cos(.7)+c[2]*np.sin(.7)),(k%7*240,k//7*240))
    o.save(sys.argv[1])
