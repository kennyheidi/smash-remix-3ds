"""Gex's model posed by an animation. python3 pose.py OUT.png name:frame ..."""
import sys;sys.path[:0]=['@WORKSPACE@/gex/tools','@WORKSPACE@/tifa']
sys.dont_write_bytecode=True
import numpy as np
import gex3 as g,anim
from view import render
from PIL import Image,ImageDraw
def R(ax,a):
    c,s=np.cos(a),np.sin(a);i,j={'x':(1,2),'y':(2,0),'z':(0,1)}[ax];m=np.eye(3);m[i,i]=m[j,j]=c;m[i,j]=-s;m[j,i]=s;return m
def mats(rot,trans,order='zyx'):
    W=[]
    for b,bone in enumerate(anim.BONES):
        a={k:v*np.pi/2048 for k,v in zip('xyz',rot[b])};L=R(order[0],a[order[0]])@R(order[1],a[order[1]])@R(order[2],a[order[2]]);t=np.array(trans[b],float);p=bone[3]
        if p in(0xffff,b):W.append((L,t))
        else:W.append((W[p][0]@L,W[p][0]@t+W[p][1]))
    return W
def posed(m,W):
    return [tuple(W[m['owner'][i]][0]@np.array(v[:3],float)+W[m['owner'][i]][1]) if m['owner'][i] is not None else tuple(v[:3]) for i,v in enumerate(m['V'])]
if __name__=='__main__':
    names={}
    for i in range(len(anim.pointers())):
        k=anim.keys(i);names.setdefault(k[0],k)
    order='zyx';J=[]
    for a in sys.argv[2:]:
        if a.startswith('order='):order=a[6:];continue
        n,f=a.split(':');J+=[(n,int(q)) for q in f.split(',')]
    m=dict(anim.M);w=9;O=Image.new('RGB',(170*w,200*((len(J)+w-1)//w)),(90,110,140))
    for i,(n,f) in enumerate(J):
        _,r,t=names[n];pos=posed(m,mats(r[f],t[f],order))
        T=[]
        for vs,fl,*_,col in m['P']:
            P=[(pos[v][0],pos[v][2],-pos[v][1]) for v in vs][::-1];T.append((P,None,(col&255,col>>8&255,col>>16&255) if not fl&2 else (240,240,200),0))
        im=render(T,(170,200),1.1,(0,120,0),210,faces={},ss=2);O.paste(im,(i%w*170,i//w*200),im);ImageDraw.Draw(O).text((i%w*170+3,i//w*200+3),f'{n} {f}',fill='white')
    O.save(sys.argv[1])
