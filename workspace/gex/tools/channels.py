"""The four channels' backdrops, drawn from the disc's own levels: 300x220 pictures into gex/channels/."""
import sys;sys.path.insert(0,'@WORKSPACE@/gex/tools')
from draw import *
from multiprocessing import get_context
OUT='@WORKSPACE@/gex/channels/'
def grad(*stops):
    y=np.linspace(0,1,440);P,C=zip(*stops);c=np.stack([np.interp(y,P,[q[k] for q in C]) for k in range(3)],1);return np.repeat(c[:,None],600,1)
def stars(im,n,seed,low=.6):
    r=np.random.default_rng(seed)
    for _ in range(n):
        x,y=r.integers(0,598),r.integers(0,int(440*low));im[y:y+2,x:x+2]=r.integers(110,255)
    return im
def disc(im,x,y,r,c,glow):
    yy,xx=np.mgrid[:440,:600];d=np.hypot(xx-x,yy-y);g=np.clip(1-(d-r)/glow,0,1)[...,None]**2*.55;im=im*(1-g)+np.array(c)*g;a=np.clip(r-d+.5,0,1)[...,None];return im*(1-a)+np.array(c)*a
def sky(k):
    if k=='horror':return grad((0,(20,6,26)),(1,(40,10,30)))
    if k=='pirate':return disc(stars(grad((0,(8,14,44)),(.5,(34,52,104)),(1,(60,86,130))),170,2),365,52,24,(238,236,206),70)
    if k=='egypt':return disc(grad((0,(46,20,84)),(.3,(170,62,92)),(.55,(250,160,84)),(1,(255,214,130))),470,110,30,(255,240,180),110)
    return disc(grad((0,(52,30,96)),(.25,(182,66,86)),(.5,(250,140,66)),(1,(255,206,120))),300,170,34,(255,236,170),130)
S={'horror':(43,48,(-3491,-10,1480),0,.1,75,3e4,1.55),'pirate':(136,139,(18352,-15400,-15395),4,0,80,3e4,1.25),
   'egypt':(129,134,(12800,-12800,1926),7,.02,75,16000,1.0),'western':(106,115,(-21000,2000,2000),12,-.06,78,4e4,1.45)}
def one(k):
    lv,vr,e,y,p,fv,far,gain=S[k];e=np.array(e,float);yaw=y*math.pi/8;d=(math.cos(yaw),math.sin(yaw),p)
    a=np.asarray(render(level_tris(lv),g.vram(vr),(600,440),e,e+d,fov=fv,bg=(255,0,255),zmax=far)).astype(float)
    hole=(a==(255,0,255)).all(2);
    if k=='western':hole|=(a[...,1]>1.35*a[...,0])&(a[...,1]>120)|(a[...,1]>190)&(a[...,2]<90)   # torn textures
    a=np.clip(a*gain,0,255);s=sky(k);a[hole]=s[hole];return k,Image.fromarray(a.astype('u1')).resize((300,220),Image.Resampling.BOX)
if __name__=='__main__':
    import os;os.makedirs(OUT,exist_ok=True)
    with get_context('fork').Pool(4) as p:R=dict(p.map(one,S))
    W=Image.new('RGB',(1200,220))
    for i,(k,im) in enumerate(R.items()):im.save(OUT+k+'.png');W.paste(im,(i*300,0))
    W.save('@WORKSPACE@/previews/ch.png')
