import struct,sys,json,wave
import numpy as np
D='@WORKSPACE@/shantae/melee/sound/'
d=open(D+'shantae.ssm','rb').read();hs,ds,n,first=struct.unpack_from('>4I',d);o=16;S=[]
for i in range(n):
    ch,rate=struct.unpack_from('>2I',d,o);q=o+8
    lf,fmt,ls,le,ca=struct.unpack_from('>HHIII',d,q);co=struct.unpack_from('>16h',d,q+16);S.append((ch,rate,lf,ls,le,ca,co));o+=8+ch*64
base=16+hs if 16+hs+ds<=len(d) else len(d)-ds
def decode(i):
    ch,rate,lf,ls,le,ca,co=S[i];h1=h2=0;out=[]
    a=base+(ca//16)*8;end=base+(le//16)*8+8
    while a<end:
        p=d[a];sc=1<<(p&15);c1,c2=co[2*(p>>4&7)],co[2*(p>>4&7)+1]
        for k in range(14):
            b=d[a+1+k//2];v=(b>>4) if k%2==0 else b&15;v=v-16 if v>7 else v
            x=((v*sc)<<11)+1024+c1*h1+c2*h2>>11;x=max(-32768,min(32767,x));h2,h1=h1,x;out.append(x)
        a+=8
    return rate,np.array(out[:(le-ca)//16*14+14],np.int16)
if __name__=='__main__':
    names=json.load(open(D+'group.json'))['sounds'];print(n,len(names),base,len(d),hs,ds)
    sem=open(D+'scripts.sem','rb').read();sj=json.load(open(D+'scripts.json'))
    print(len(sem),len(sj),sem[:96].hex())
    seen={}
    for i in range(n):
        r,x=decode(i);k=(S[i][5],S[i][4]);seen.setdefault(k,i)
        nm=names[i]['name'].strip() if i<len(names) else '?'
        with wave.open(f'@WORKSPACE@/shantae/sounds/{i:02d}_{nm}.wav','wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(r);w.writeframes(x.tobytes())
        print(i,nm,r,round(len(x)/r,2),'s peak',int(abs(x.astype(int)).max()),'' if seen[k]==i else f'same as {seen[k]}')
