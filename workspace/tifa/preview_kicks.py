"""Drafts for Tifa's up tilt and a livelier down special: pictures only, the game does not use this file."""
import sys
sys.path.insert(0,'@REPOSITORY@/3ds/tools')
import numpy as np
import tifa_kicks as K
from tifa_kicks import pose, REST
P=lambda leg,lift=0,**k:dict(pose(leg,**k),lift=lift)
R=lambda turn=0:dict(REST,turn=turn,lift=0)
UP=dict(la=((60,-70),(40,-40)),ra=((-130,-35),(-110,10)))        # arms thrown down and back by the kick
WOUND=dict(la=((20,-30),(-40,40)),ra=((-95,-60),(-40,20)))
CRISS=dict(la=((70,5),(20,40)),ra=((-150,-30),(-110,0)))
OPEN=dict(la=((110,10),(95,30)),ra=((-100,0),(-85,25)))
UPTILT=[(0,R()),
 (2,P(((-15,-45),(-10,-125)),pelvis=(20,-18,0),chest=(14,-22,0),stand=((34,-56),(4,-122)),**WOUND)),
 (4,P(((-8,30),(-5,-55)),pelvis=(4,20,0),chest=(4,0,0),stand=((26,-68),(8,-104)),**WOUND)),
 (6,P(((-4,70),(-4,72)),lift=70,pelvis=(-34,48,6),chest=(-14,-18,0),stand=((12,-86),(-6,-98)),toe=1.0,**UP)),
 (8,P(((-2,82),(0,86)),lift=130,pelvis=(-46,58,8),chest=(-18,-24,0),stand=((14,-84),(-14,-104)),toe=1.0,**UP)),
 (10,P(((0,90),(4,96)),lift=120,pelvis=(-44,60,8),chest=(-14,-24,0),stand=((14,-84),(-10,-100)),toe=1.0,**OPEN)),
 (12,P(((-4,70),(-2,66)),lift=60,pelvis=(-32,50,8),chest=(-8,-20,0),stand=((14,-84),(2,-92)),toe=.9,**OPEN)),
 (14,P(((-12,45),(-8,-50)),pelvis=(-8,30,4),chest=(0,-10,0),stand=((26,-70),(10,-100)),**CRISS)),
 (18,P(((-15,-40),(-5,-105)),pelvis=(12,8,0),chest=(8,-4,0),stand=((32,-62),(6,-112)),mix=0.9)),
 (22,P(((-6,-62),(-3,-96)),pelvis=(2,4,0),stand=((24,-80),(14,-90)),mix=0.5)),(26,R())]
G2=dict(la=((45,-20),(-30,55)),ra=((-50,-45),(20,50)))
low=lambda t=0,**k:P(((-22,-8),(-8,-95)),turn=t,pelvis=(6,30,0),chest=(6,10,0),stand=((30,-66),(6,-108)),**{**G2,**k})
FLURRY=[(0,low()),
 # low and quick at the shins
 (3,P(((-12,-34),(-6,-30)),pelvis=(4,58,8),chest=(10,-40,0),stand=((30,-66),(8,-106)),toe=.7,**CRISS)),(4,P(((-12,-30),(-4,-26)),pelvis=(2,62,8),chest=(10,-44,0),stand=((28,-68),(8,-104)),toe=.7,**CRISS)),
 # side kick at the waist, hips all the way over
 (7,P(((-30,35),(-6,-45)),pelvis=(-12,30,0),chest=(4,20,0),stand=((26,-72),(8,-98)),**G2)),
 (10,P(((-6,16),(-4,18)),pelvis=(-30,78,14),chest=(-6,-34,0),stand=((16,-82),(8,-88)),toe=.6,**OPEN)),(11,P(((-6,19),(-4,21)),pelvis=(-32,82,14),chest=(-6,-38,0),stand=((14,-84),(6,-88)),toe=.6,**OPEN)),
 # round on her heel, and the other side of the boot comes past
 (14,P(((-20,-10),(-10,-90)),turn=70,pelvis=(8,40,0),chest=(12,34,0),stand=((32,-62),(6,-114)),**WOUND)),
 (17,P(((-60,25),(-65,20)),turn=215,lift=20,pelvis=(-16,20,-10),chest=(0,10,0),stand=((20,-80),(10,-90)),toe=.5,**K.HOOK)),
 (20,P(((-8,34),(-6,34)),turn=345,lift=35,pelvis=(-26,30,-12),chest=(-4,-20,0),stand=((14,-84),(8,-88)),toe=.7,**K.HOOK)),
 (21,P(((14,32),(18,32)),turn=360,lift=30,pelvis=(-26,34,-12),chest=(-4,-20,0),stand=((14,-84),(8,-88)),toe=.7,**K.HOOK)),
 # knee, then snapped up at the chin
 (24,P(((-20,40),(-8,-50)),turn=360,pelvis=(0,26,0),chest=(6,6,0),stand=((30,-66),(6,-106)),**G2)),
 (27,P(((-6,56),(-4,60)),turn=360,lift=20,pelvis=(-30,56,6),chest=(-6,-24,0),stand=((14,-84),(8,-88)),toe=.9,**UP)),(28,P(((-6,60),(-4,64)),turn=360,lift=20,pelvis=(-32,58,6),chest=(-6,-26,0),stand=((14,-84),(8,-88)),toe=.9,**UP)),
 # straight on with the heel, all of her behind it
 (31,P(((-24,48),(-6,-30)),turn=360,pelvis=(-8,24,0),chest=(10,12,0),stand=((30,-66),(6,-108)),**WOUND)),
 (34,P(((-6,6),(-4,8)),turn=360,pelvis=(-10,66,6),chest=(2,-40,0),stand=((-4,-74),(-14,-72)),toe=-.2,**CRISS)),(35,P(((-6,8),(-4,10)),turn=360,pelvis=(-10,68,6),chest=(2,-42,0),stand=((-6,-73),(-16,-71)),toe=-.2,**CRISS)),
 (39,low(360))]
BEGIN=[(0,R()),(3,P(((-15,-50),(-5,-110)),pelvis=(16,-14,0),chest=(12,-20,0),stand=((36,-56),(2,-122)),mix=.9,**WOUND)),(8,low())]
FINISH=[(0,low()),(4,P(((-25,-40),(-10,-115)),turn=30,pelvis=(22,30,0),chest=(18,36,0),stand=((36,-54),(2,-126)),**WOUND)),
 (8,P(((-30,0),(-15,-85)),turn=170,lift=60,pelvis=(6,0,0),chest=(8,25,0),stand=((22,-78),(4,-96)),**WOUND)),
 (11,P(((-55,38),(-60,38)),turn=285,lift=130,pelvis=(-26,10,-16),chest=(-6,-10,0),stand=((14,-84),(-10,-100)),toe=.8,**K.HOOK)),
 (13,P(((-10,46),(-8,48)),turn=345,lift=145,pelvis=(-34,25,-16),chest=(-6,-20,0),stand=((14,-84),(-20,-105)),toe=.8,**K.HOOK)),
 (15,P(((32,44),(38,42)),turn=385,lift=125,pelvis=(-30,30,-12),chest=(-4,-18,0),stand=((14,-84),(-20,-105)),toe=.8,**K.HOOK)),
 (19,P(((38,0),(28,-70)),turn=395,lift=30,pelvis=(0,25,0),chest=(8,-10,0),stand=((26,-72),(8,-96)),**OPEN)),
 (23,P(((0,-50),(-4,-112)),turn=372,pelvis=(22,8,0),chest=(12,-6,0),stand=((38,-54),(0,-124)),mix=.95,**CRISS)),(30,P(((-4,-66),(-2,-96)),turn=360,pelvis=(4,4,0),stand=((24,-80),(14,-90)),mix=.45)),(36,R(360))]
class Body(K.Body):
    def posed(self,how):
        how=dict(how);boot=K.LEGS['right'][2];floor=self.foot[1]
        for _ in range(14):
            l,r=super().posed(how);turns,places=self.world(l,r)
            low=min(places[boot][1],(places[boot]+turns[boot]@self.toes*70)[1])-floor
            if low>-4 or how['mix']<.6:break
            (a,b),(c,d)=how['leg'];how['leg']=((a,b+5),(c,d+1.5))
        return l,r+(0,how.get('lift',0),0)
if __name__=='__main__':
    sys.modules['anim']=K.tool('anim');L=K.tool('look');b=Body(L.pak,L.blob,L.B.SCALES)
    from multiprocessing import get_context
    names=[('uptilt',[UPTILT]),('downb',[BEGIN,FLURRY,FINISH])]
    made={n:[K.animation(b,k) for k in ks] for n,ks in names}
    made['old']=K.animations(L.pak,L.blob,L.B.SCALES);S=300
    def cell(a):
        n,i,t=a;data,slots=made[n][i];W=L.A.pose(data,slots,t,0,L.REST,L.B.SCALES)
        tris,faces=L.B.picture_tris([(j,[L.A.apply_row(L.A.apply_row(p,L.INV[j]),W[j]) for p in Q],r,uv) for j,Q,r,uv in L.TR])
        img=L.render(tris,(S,S),1.35,(0,440,0),600,0,faces,ss=1);c=L.Image.new('RGB',(S,S),(96,116,146));L.ImageDraw.Draw(c).rectangle((0,int(S*(.5+440/1200)),S,S),fill=(60,84,70));c.paste(img,(0,0),img);return c
    out=sys.argv[1]
    with get_context('fork').Pool(6) as pool:
        J={'uptilt':[('uptilt',0,t) for t in range(27)],'downb':[('downb',0,t) for t in range(8)]+[('downb',1,t) for t in range(39)]+[('downb',2,t) for t in range(37)]}
        for n,j in J.items():
            f=pool.map(cell,j);print(n,len(f))
            d=[33]*len(f);f[0].save(f'{out}/{n}.gif',save_all=True,append_images=f[1:]+[f[0]]*8,duration=33,loop=0)
            pick=f if n=='uptilt' else f[::2];pick=pick[:28] if n=='uptilt' else pick
            w=9;o=L.Image.new('RGB',(w*150,150*-(-len(pick)//w)))
            for i,c in enumerate(pick):o.paste(c.resize((150,150)),(i%w*150,i//w*150))
            o.save(f'{out}/{n}.png')
