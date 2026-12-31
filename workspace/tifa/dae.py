"""Read @WORKSPACE@/Tifa/Tifa.dae: parts as triangles of (position, uv, colour, material), y up, facing +z."""
from pathlib import Path
from xml.etree import ElementTree as E
SRC=Path('@WORKSPACE@/tifa/model')
NS='{http://www.collada.org/2005/11/COLLADASchema}'
def mat(t): v=[float(x) for x in t.split()]; return [v[i:i+4] for i in range(0,16,4)]
def mul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def app(m,p): return tuple(m[i][0]*p[0]+m[i][1]*p[1]+m[i][2]*p[2]+m[i][3] for i in range(3))
def load():
    r=E.parse(SRC/'Tifa.dae').getroot(); geo={}
    for g in r.iter(NS+'geometry'):
        src={}
        for s in g.iter(NS+'source'):
            a=s.find(NS+'float_array'); st=int(s.find(f'{NS}technique_common/{NS}accessor').get('stride'))
            v=[float(x) for x in a.text.split()] if a.text else []; src['#'+s.get('id')]=[v[i:i+st] for i in range(0,len(v),st)]
        vid={'#'+v.get('id'):v.find(NS+'input').get('source') for v in g.iter(NS+'vertices')}
        tris=[]
        for t in g.iter(NS+'triangles'):
            inp={i.get('semantic'):(int(i.get('offset')),i.get('source')) for i in t.findall(NS+'input')}
            n=max(o for o,_ in inp.values())+1; p=[int(x) for x in t.find(NS+'p').text.split()]
            def at(k,c): o,s=inp[k]; return src[vid.get(s,s)][p[c*n+o]]
            for k in range(0,len(p)//n,3):
                tris.append(([(at('VERTEX',k+c),at('TEXCOORD',k+c),at('COLOR',k+c)) for c in range(3)],t.get('material')))
        geo['#'+g.get('id')]=(g.get('name'),tris)
    parts=[];bones={}
    def walk(n,m,par):
        x=n.find(NS+'matrix'); m=mul(m,mat(x.text)) if x is not None else m
        bones[n.get('name')]=(app(m,(0,0,0)),par)
        for i in n.findall(NS+'instance_geometry'):
            name,tr=geo[i.get('url')]
            parts.append((name,par,[([(app(m,p),uv,c) for p,uv,c in t],ma) for t,ma in tr]))
        for c in n.findall(NS+'node'): walk(c,m,n.get('name'))
    I=[[float(i==j) for j in range(4)] for i in range(4)]
    for v in r.iter(NS+'visual_scene'):
        for n in v.findall(NS+'node'): walk(n,I,None)
    return parts,bones
if __name__=='__main__':
    from collections import Counter
    parts,bones=load()
    for n,(p,par) in bones.items():
        if 'Bone' in n: print(n,[round(x,2) for x in p],par)
    cols=Counter();mixed=0
    for name,par,t in parts:
        P=[v[0] for tr,_ in t for v in tr]
        print(name,par,len(t),[ (round(min(p[i] for p in P),1),round(max(p[i] for p in P),1)) for i in range(3)])
        for tr,ma in t:
            s={tuple(round(x*255) for x in v[2][:3]) for v in tr}; mixed+=len(s)>1
            for c in s: cols[c]+=1
    print('mixed',mixed,cols.most_common(40))
