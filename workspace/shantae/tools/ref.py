import sys;sys.path.insert(0,'.')
import hsd
from melee import *
from PIL import Image,ImageDraw
import drawp as D
from multiprocessing import get_context
B={1,2,3,4,5,6,25,26};PR={0:set(),1:{7},2:{8,9,10,11,12,13,14},3:{15,16},4:{17},5:{18,19,20},6:{21}}
f,r=hsd.fighter();A=hsd.actions(f,r)
J=[(52,1,(3,12,30,60)),(55,4,(5,12,16,30)),(67,2,(3,12,24,32)),(72,1,(6,10,18,40)),(70,1,(4,6,9,20)),(303,3,(11,20,30,45)),(308,6,(1,4,8,10)),(247,2,(10,15,20,34)),(248,4,(12,22,30,45)),(46,0,(3,4,6,9)),(69,0,(6,9,13,18)),(295,0,(10,20,25,35)),(239,0,(20,45,70,100)),(37,0,(1,3,5,7))]
def job(a):
    n,s,fr=a;o=[]
    an=Anim(A[n][1],A[n][2])
    for t in fr:
        R,T=world(D.sk,an,t);off=T[1]*[0,0,1];T=[x-off for x in T]
        body=B if s!=2 else set()
        o.append(D.shade(D.tris(body|PR[s],R,T),190,6.4,9,1.35))
    return n,o
if __name__=='__main__':
    W=Image.new('RGB',(8*190,7*190));g=ImageDraw.Draw(W)
    with get_context('fork').Pool(5) as p:
        for i,(n,o) in enumerate(p.imap(job,J)):
            for k,im in enumerate(o):W.paste(im,((i%2*4+k)*190,i//2*190))
            g.text((i%2*760+4,i//2*190+4),str(n)+' '+A[n][0].split('ACTION_')[1].split('_fig')[0],fill='yellow')
    W.save(sys.argv[1])
