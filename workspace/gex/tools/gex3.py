"""Gex 3 objects: bones, vertices, polygons and textures of a model in an unpacked .drm / level."""
import struct,glob,re
B='@WORKSPACE@/gex/big/'
def drm(i):
    d=open(glob.glob(B+f'{i:03d}_*.bin')[0],'rb').read();a,b=struct.unpack_from('<II',d);return d[((a>>9)<<11)+0x800:],b
def objects(i):
    x,b=drm(i)
    if b:return x,{name(x,0):0}
    t,=struct.unpack_from('<I',x,0x3c);o=t;L={}
    while 1:
        v,=struct.unpack_from('<I',x,o);o+=4
        if v==t:break
        if v:L[name(x,v)]=v
    return x,L
def name(x,o):
    q,=struct.unpack_from('<I',x,o+0x24);return x[q:q+8].decode('latin1').rstrip('_')
def model(x,o,m=0):
    nm,na,ms,an=struct.unpack_from('<HHII',x,o+8);p,=struct.unpack_from('<I',x,ms+4*m)
    nv,_,np,nb,vs,_,_,ps,bs,mt=struct.unpack_from('<4H6I',x,p)
    V=[list(struct.unpack_from('<3hH',x,vs+8*i)) for i in range(nv)]
    bones=[]
    for b in range(nb):
        a=bs+24*b;f,l,px,py,pz,par=struct.unpack_from('<HH3hH',x,a+8);bones.append((f,l,(px,py,pz),par,x[a:a+8].hex(),x[a+20:a+24].hex()))
    W=[]
    owner=[None]*nv
    for b,(f,l,t,par,_,_) in enumerate(bones):
        w=list(t);q=par;c=b
        while q!=0xffff and q!=c:
            for k in range(3):w[k]+=bones[q][2][k]
            c=q;q=bones[q][3]
        W.append(w)
        if f!=0xffff and l!=0xffff:
            for v in range(f,l+1):owner[v]=b
    P=[]
    for i in range(np):
        a=ps+12*i;v1,v2,v3,_,fl,m4=struct.unpack_from('<3HBBI',x,a)
        if fl&2:
            u1,w1,cl,u2,w2,tp,u3,w3,_,col=struct.unpack_from('<BBHBBHBBHI',x,m4);P.append(((v1,v2,v3),fl,(u1,w1),(u2,w2),(u3,w3),cl,tp,col))
        else:P.append(((v1,v2,v3),fl,None,None,None,0,0,m4))
    pos=[tuple(V[i][k]+(W[owner[i]][k] if owner[i] is not None else 0) for k in range(3)) for i in range(nv)]
    return dict(V=V,pos=pos,bones=bones,world=W,owner=owner,P=P,na=na,an=an)
def vram(i):
    d=open(glob.glob(B+f'{i:03d}_*.bin')[0],'rb').read()[20:];return d
if __name__=='__main__':
    x,L=objects(3);m=model(x,0)
    print(len(m['pos']),'verts',len(m['P']),'polys',len(m['bones']),'bones');
    for i,b in enumerate(m['bones']):print(i,b,m['world'][i])
    print({(hex(p[5]),hex(p[6])) for p in m['P']}, [ (min(v[k] for v in m['pos']),max(v[k] for v in m['pos'])) for k in range(3)])
    m1=model(x,0,1);print('model 1',len(m1['pos']),len(m1['P']),len(m1['bones']))
