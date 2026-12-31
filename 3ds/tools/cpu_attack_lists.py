"""Writes ftremixaiaddedlists.h, what the CPU knows about the moves of the added fighters, from measured hitboxes.

cpu_attack_lists.py LOGS OUTPUT: LOGS has hb-FIGHTER-g.log and hb-FIGHTER-a.log, each from a match in which the fighter does every
ground or air move once, with a line per frame: "HBS frame status ga" when the status changes, and for every active hitbox
"HB status frame x y size damage 0" (from the fighter's feet; status with a W in front for a projectile).
"""
import sys
T={'gjab': 470, 'gftilt': 585, 'gutilt': 700, 'gdtilt': 815, 'gfsmash': 930, 'gusmash': 1045, 'gdsmash': 1160, 'gdash': 1275, 'ggrab': 1390, 'gnsp': 1505, 'gdsp': 1620, 'gusp': 1735, 'anair': 470, 'afair': 585, 'abair': 700, 'auair': 815, 'adair': 930, 'aansp': 1045, 'aadsp': 1160, 'aausp': 1275}     # the frame of each move in the input scripts
N={81:'TIFA',82:'GEX',83:'BRIAN',84:'SHANTAE',96:'PICHU',97:'YZELDA',98:'GILBERT',99:'CLOUD'}
NEU={10}
def rows(f,part):
    p=f'{sys.argv[1]}/hb-{f}-{part}.log'
    st=[];hb=[]
    cur=0
    for l in open(p,errors='ignore'):
        i=l.find('HBS ')
        if i>=0:
            a=l[i:].split();st.append((int(a[1]),int(a[2])));cur=int(a[1]);continue
        i=l.find('HB ')
        if i>=0:
            a=l[i:].split();hb.append((cur+int(a[2])-1,a[1],*map(float,a[3:6]),int(a[6])))
    # game frames are counted from the players' first update: line the first jab up
    out={}
    keys=[k for k in T if k[0]==part];off=None
    firsts=[s for s in st if s[0]>100 and s[1]!=10]
    first=next(s for s in st if s[0]>430)      # the first move, or the jump
    off=first[0]-(T[keys[0]]) 
    for k in keys:
        t=T[k]+off;nxt=t+113
        s0=[s for s in st if t-1<=s[0]<nxt]
        h=[x for x in hb if t-1<=x[0]<nxt]
        # the attack begins at the last state change before the first hit from neutral
        lead=14 if k[1:] =='dash' else 0
        out[k]=(t,s0,h)
    return out
G=dict(jab=0x13,ftilt=5,utilt=0x17,dtilt=0x20,fsmash=0x15,usmash=0x19,dsmash=0x22,grab=0x1c,nsp=9,dsp=0x1b,usp=0xd)
A=dict(nair=0x13,fair=0x43,bair=0x44,uair=0x17,dair=0x20,ansp=9,adsp=0x1b,ausp=0xd)
COUNTER={('BRIAN','dsp'),('SHANTAE','dsp'),('YZELDA','dsp')}
NOATTACK={('PICHU','usp'),('YZELDA','usp'),('SHANTAE','usp')}
def box(q):return [min(x[2]-x[4] for x in q),max(x[2]+x[4] for x in q),min(x[3]-x[4] for x in q),max(x[3]+x[4] for x in q)]
out=['''/* Attack lists of the CPUs that play the fighters this port adds. Written by tools/cpu_attack_lists.py from measured hitboxes:
 * input, first frame, 0, nearest x, farthest x, lowest y, highest y, all from her or his feet. */
''']
for f,name in N.items():
    o=[f'static FTComputerAttack sFTRemixAiAdded{name}[] =\n{{']
    for part,M in (('g',G),('a',A)):
        for k,(t,st,h) in rows(f,part).items():
            m=k[1:]
            if m=='dash':
                w=[x for x in h if x[1][0]!='W']
                b=box([x for x in w if x[0]<w[0][0]+3]) if w else [0,400,0,300]
                fr=max(4,(w[0][0]-t-15) if w else 8)
                o.append(f'    {{ 0x47, {fr}, 0, {b[1]-100:.0f}.0F, {b[1]+90*fr**.5*2.2:.0f}.0F, {max(b[2],0):.0f}.0F, {b[3]:.0f}.0F }},   /* dash attack */');continue
            kind=M[m];lead={'dtilt':13}.get(m,14 if part=='a' else 0)
            b0=m.lstrip('a') if m in('ansp','adsp','ausp') else m
            if (name,b0) in COUNTER:
                o.append(f'    {{ 0x1B, 5, 0, -150.0F, 450.0F, -50.0F, 450.0F }},   /* answers an attack */');continue
            if (name,b0) in NOATTACK:continue
            own=[x for x in h if x[1][0]!='W' and x[0]-t>=lead];wp=[x for x in h if x[1][0]=='W' and x[0]-t>=lead]
            q=own or wp
            if not q:print('none',name,m,file=sys.stderr);continue
            a=q[0][0];fr=max(1,a-t-lead+1)
            if name=='TIFA' and b0=='nsp':b=[130,760,60,340]          # where the orb stays
            elif name=='TIFA' and b0=='dsp':b=[20,540,60,400]         # with her lunge
            elif name=='PICHU' and b0=='dsp':                           # the bolt above, then the burst round Pichu
                o.append(f'    {{ 0x1B, {fr+14}, 0, -190.0F, 190.0F, 900.0F, 4500.0F }},   /* {m} */');continue
            elif not own:
                b=box([x for x in wp if x[0]<a+3]);far=box([x for x in wp if x[0]<a+22]);b=[b[1],min(far[1],1500),b[2],b[3]];fr+=8
            else:b=box([x for x in q if x[0]<a+3])
            o.append(f'    {{ 0x{kind:02X}, {fr}, 0, {b[0]:.0f}.0F, {b[1]:.0f}.0F, {b[2]:.0f}.0F, {b[3]:.0f}.0F }},   /* {m} */')
            if m=='usmash':o.append(f'    {{ 0x46, {fr+4}, 0, {b[0]:.0f}.0F, {b[1]:.0f}.0F, {b[2]:.0f}.0F, {b[3]:.0f}.0F }},   /* up smash out of a dash */')
            if m=='grab':o.append(f'    {{ 0x45, {fr+4}, 0, {b[0]:.0f}.0F, {b[1]:.0f}.0F, {b[2]:.0f}.0F, {b[3]:.0f}.0F }},   /* grab out of a dash */')
            if own and b0 not in('dsp',) :      # a move that sweeps on to somewhere else
                l=[x for x in own if x[0]>=a+5]
                if l:
                    c=box(l)
                    if max(b[0]-c[0],c[1]-b[1],c[3]-b[3])>110:
                        far=next(x[0] for x in l if x[2]-x[4]<b[0]-60 or x[2]+x[4]>b[1]+60 or x[3]+x[4]>b[3]+60)
                        d=box([x for x in own if far-1<=x[0]<=far+2]);fl=far-t-lead+1
                        o.append(f'    {{ 0x{kind:02X}, {fl}, 0, {d[0]:.0f}.0F, {d[1]:.0f}.0F, {d[2]:.0f}.0F, {d[3]:.0f}.0F }},')
        o.append('    { -1, 0, 0, 0.0F, 0.0F, 0.0F, 0.0F },')
    out.append('\n'.join(o)+'\n};\n')
open(sys.argv[2],'w').write('\n'.join(out))
