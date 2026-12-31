"""The mod's props, cut down to an N64's triangle budget: writes props.json. Colours: 0-255 triples."""
import sys,json,heapq,zipfile
sys.path.insert(0,'@WORKSPACE@/shantae/tools')
import numpy as np
import drawp as DP,hsd
from melee import *
from PIL import Image
def simplify(V,F,C,target):
    """Quadric edge collapse. V points, F triples, C a colour index per face; borders and colour seams are held."""
    V=[np.array(v,float) for v in V];F=[list(f) for f in F];alive=[True]*len(F);Q=[np.zeros((4,4)) for _ in V];VF=[set() for _ in V];E={}
    def plane(f):
        a,b,c=(V[i] for i in f);n=np.cross(b-a,c-a);l=np.linalg.norm(n)
        return None if l<1e-9 else (np.append(n/l,-n@a/l),l)
    for i,f in enumerate(F):
        p=plane(f)
        for v in f:VF[v].add(i)
        for a,b in((0,1),(1,2),(2,0)):E.setdefault(tuple(sorted((f[a],f[b]))),[]).append(i)
        if p:
            for v in f:Q[v]+=np.outer(p[0],p[0])*p[1]
    for (a,b),fs in E.items():
        if len(fs)==1 or len({C[i] for i in fs})>1:
            for i in fs:
                p=plane(F[i])
                if p is None:continue
                e=V[b]-V[a];n=np.cross(e,p[0][:3]);l=np.linalg.norm(n)
                if l<1e-9:continue
                n/=l;q=np.append(n,-n@V[a]);w=np.outer(q,q)*(e@e)*3;Q[a]+=w;Q[b]+=w
    dead=[False]*len(V);ver=[0]*len(V)
    def cost(a,b):
        q=Q[a]+Q[b];best=None
        try:x=np.linalg.solve(q[:3,:3]+np.eye(3)*1e-7*np.trace(q[:3,:3]),-q[:3,3]+1e-7*np.trace(q[:3,:3])*(V[a]+V[b])/2);c=[x]
        except np.linalg.LinAlgError:c=[]
        for p in c+[V[a],V[b],(V[a]+V[b])/2]:
            h=np.append(p,1);e=h@q@h
            if best is None or e<best[0]:best=(e,p)
        return best
    H=[]
    def push(a,b):e,p=cost(a,b);heapq.heappush(H,(e,a,b,ver[a],ver[b],tuple(p)))
    for a,b in E:push(a,b)
    n=len(F)
    while n>target and H:
        e,a,b,va,vb,p=heapq.heappop(H)
        if dead[a] or dead[b] or ver[a]!=va or ver[b]!=vb:continue
        p=np.array(p);bad=False
        for v in(a,b):
            for i in VF[v]:
                if not alive[i] or (a in F[i] and b in F[i]):continue
                o=[V[k] for k in F[i]];m=[p if k in(a,b) else V[k] for k in F[i]]
                x=np.cross(o[1]-o[0],o[2]-o[0]);y=np.cross(m[1]-m[0],m[2]-m[0])
                if x@y<.2*np.linalg.norm(x)*np.linalg.norm(y):bad=True
        if bad:continue
        V[a]=p;Q[a]=Q[a]+Q[b];dead[b]=True;ver[a]+=1
        for i in list(VF[b]):
            if not alive[i]:continue
            if a in F[i]:alive[i]=False;n-=1
            else:F[i]=[a if k==b else k for k in F[i]];VF[a].add(i)
        for k in {k for i in VF[a] if alive[i] for k in F[i]}-{a}:push(a,k)
    used=sorted({k for i,f in enumerate(F) if alive[i] for k in f});ix={k:i for i,k in enumerate(used)}
    return [V[k] for k in used],[[ix[k] for k in f] for i,f in enumerate(F) if alive[i]],[C[i] for i in range(len(F)) if alive[i]]
def gather(nums,R,T,inv):
    """Welded mesh of parts at a pose, moved into the space of a bone."""
    r,t=inv;V=[];ix={};F=[];C=[];pal=[]
    for num,m,q,uv in posed_(nums,R,T):
        col,img,rep=DP.mat(m)
        if num in FIX:c=FIX[num]
        elif img is not None:
            u=np.mean([[a*rep[0],b*rep[1]] for a,b in uv],0)%1;h,w=img.shape[:2];c=tuple(int(x) for x in img[int(u[1]*h),int(u[0]*w)][:3])
            if num==7:c=(236,170,20) if c[0]>c[2]+60 else (150,150,162)
        else:c=tuple(col[:3])
        if c not in pal:pal.append(c)
        f=[]
        for p in q:
            p=r.T@(p-t);k=tuple(np.round(p,2))
            if k not in ix:ix[k]=len(V);V.append(p)
            f.append(ix[k])
        if len(set(f))==3:F.append(f);C.append(pal.index(c))
    return V,F,C,pal
from mesh import posed as _p
def posed_(nums,R,T):return _p(DP.d,DP.sk,DP.P,R,T,nums)
FIX={8:(44,64,196),9:(229,194,155),10:(189,132,238),11:(214,180,40),12:(20,16,24),13:(250,250,250),14:(244,236,148),15:(62,34,92),16:(170,120,60),17:(240,236,230),21:(250,252,255)}
if __name__=='__main__':
    f,r=hsd.fighter();A=hsd.actions(f,r);out={}
    for name,act,fr,bone,sets in (('sword',52,12,113,[({7},64)]),('elephant',67,3,4,[({9},36),({10},190),({11,14},70),({8},24),({12},8),({13},8)]),('cannon',303,20,1,[({15},84),({16},10)]),
                                  ('pillow',55,16,113,[({17},56)]),('clouds',308,4,1,[({21},150)])):
        R,T=world(DP.sk,Anim(A[act][1],A[act][2]),fr);o=[]
        for nums,n in sets:
            V,F,C,pal=gather(nums,R,T,(R[bone],T[bone]));a=len(F);V,F,C=simplify(V,F,C,n);print(name,nums,a,'->',len(F),pal[:6])
            o.append(dict(v=[list(map(float,v)) for v in V],f=F,c=[pal[c] for c in C],parts=sorted(nums)))
        out[name]=dict(bone=bone,meshes=o)
    json.dump(out,open('@WORKSPACE@/shantae/props.json','w'))
    # pictures from the side and the front
    W=Image.new('RGB',(5*260,520))
    for i,(k,p) in enumerate(out.items()):
        t=[(c,None,[np.array(m['v'][q]) for q in f],[None]*3) for m in p['meshes'] for f,c in zip(m['f'],m['c'])];q=np.array([v for x in t for v in x[2]]);lo,hi=q.min(0),q.max(0);c=(lo+hi)/2;e=max(hi-lo)
        for j,yaw in enumerate((1.3,.3)):W.paste(DP.shade(t,260,220/e,c[1],yaw,c[0]*np.cos(yaw)+c[2]*np.sin(yaw)),(i*260,j*260))
        print(k,lo.round(1),hi.round(1))
    W.save(sys.argv[1])
