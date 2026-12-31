"""The Melee mod's model: parts (DObj) with skinned triangles."""
import struct
import numpy as np
from melee import *
from PIL import Image
def cmp(b,o,t,f,n):
    s=1/(1<<f)
    if t==4:return struct.unpack_from(f'>{n}f',b,o)
    return [v*s for v in struct.unpack_from('>'+str(n)+'BbHh'[t],b,o)]
SZ=[1,1,2,2,4]
def parts(d,sk):
    """[(number, joint, mobj, [tri of 3 (pos, uv, {bone:weight})])], in Melee's DObj order; positions in the space the weights expect."""
    byoff={b['off']:i for i,b in enumerate(sk)};out=[];num=0
    for ji,b in enumerate(sk):
        do=b['dobj']
        if b['flags']&(1<<5|1<<14):continue
        while do is not None:
            mob=d.p(do+8);po=d.p(do+12);T=[]
            while po is not None:
                at=d.p(po+8);fl=d.h(po+12);nd=d.h(po+14);dl=d.p(po+16);wp=d.p(po+20);A=[]
                while d.u(at)!=255:
                    A.append((d.u(at),d.u(at+4),d.u(at+8),d.u(at+12),d.d[at+16],d.h(at+18),d.p(at+20)));at+=24
                env=[]
                if fl&0x3000==0x2000:
                    q=wp
                    while d.p(q) is not None:
                        e=d.p(q);w=[]
                        while d.p(e) is not None:w.append((byoff[d.p(e)],d.f(e+4)));e+=8
                        env.append(w);q+=4
                o=dl;end=dl+nd*32
                while o<end and d.d[o]:
                    prim=d.d[o]&0xF8;n=struct.unpack_from('>H',d.d,o+1)[0];o+=3;V=[]
                    for _ in range(n):
                        pos=uv=None;m=None
                        for a,ty,cc,ct,fr,st,arr in A:
                            if ty==0:continue
                            if a<=8:i=d.d[o];o+=1;m=i//3 if a==0 else m;continue
                            if ty==1:
                                if a in(11,12):o+={0:2,1:3,2:4,3:2,4:3,5:4}[ct];continue
                                n2=(3 if cc else 2) if a==9 else 3 if a==10 else (2 if cc else 1);v=cmp(d.d,o,ct,fr,n2);o+=n2*SZ[ct]
                            else:
                                if ty==2:i=d.d[o];o+=1
                                else:i=struct.unpack_from('>H',d.d,o)[0];o+=2
                                if a in(9,13):v=cmp(d.d,arr+i*st,ct,fr,3 if a==9 and cc else 2)
                            if a==9:pos=np.array(v if len(v)==3 else (*v,0),float)
                            if a==13:uv=tuple(v)
                        w=env[m] if env and m is not None and m<len(env) else [(d_joint(sk,byoff,wp,ji),1.0)]
                        V.append((pos,uv,w,bool(env)))
                    if prim==0x90:T+=[V[k:k+3] for k in range(0,n-2,3)]
                    elif prim==0x98:T+=[[V[k],V[k+1+(k&1)],V[k+2-(k&1)]] for k in range(n-2)]
                    elif prim==0xA0:T+=[[V[0],V[k+1],V[k+2]] for k in range(n-2)]
                    elif prim==0x80:
                        for k in range(0,n-3,4):T+=[[V[k],V[k+1],V[k+2]],[V[k],V[k+2],V[k+3]]]
                po=d.p(po+4)
            out.append((num,ji,mob,T));num+=1
            do=d.p(do+4)
    return out
def d_joint(sk,byoff,wp,ji):return ji
def ibm(d,sk,R0,T0,j):
    o=d.p(sk[j]['off']+0x38)
    if o is not None:
        m=np.array(struct.unpack_from('>12f',d.d,o)).reshape(3,4);return m[:,:3],m[:,3]
    return R0[j].T,-R0[j].T@T0[j]
def posed(d,sk,P,R,T,only=None):
    R0,T0=world(sk);inv={}
    for num,ji,mob,tr in P:
        if only is not None and num not in only:continue
        for t in tr:
            q=[]
            for pos,uv,w,env in t:
                if len(w)==1:b=w[0][0];q.append(R[b]@pos+T[b])
                else:
                    s=0
                    for b,k in w:
                        if b not in inv:inv[b]=ibm(d,sk,R0,T0,b)
                        i=inv[b];s=s+k*(R[b]@(i[0]@pos+i[1])+T[b])
                    q.append(s)
            yield num,mob,q,[v[1] for v in t]
