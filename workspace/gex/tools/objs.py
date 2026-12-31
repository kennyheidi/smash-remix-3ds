import struct,glob
for f in sorted(glob.glob('@WORKSPACE@/gex/big/*.bin')):
    d=open(f,'rb').read()
    if len(d)<0x900 or d[:4] in(b'PMSa',b'DNSa',b'aSMP') or d[:4]==b'\x10\0\0\0':continue
    a,b=struct.unpack_from('<II',d);s=((a>>9)<<11)+0x800
    if s>len(d)-64:continue
    x=d[s:]
    if b==0:kind='level'
    else:kind='object'
    try:
        if kind=='object':
            nm,=struct.unpack_from('<I',x,0x24);print(f[-16:],len(d),'OBJ',x[nm:nm+8],struct.unpack_from('<HHII',x,8))
        else:
            t,=struct.unpack_from('<I',x,0x3c);o=t;L=[]
            while 1:
                v,=struct.unpack_from('<I',x,o);o+=4
                if v==t or len(L)>80:break
                if v:
                    q,=struct.unpack_from('<I',x,v+0x24);L.append((x[q:q+8].decode('latin1'),struct.unpack_from('<HH',x,v+8)))
            print(f[-16:],len(d),'LVL',' '.join(f'{a}{b}' for a,b in L if 'gex' in a or a[:2] in('ge',)))
    except Exception as e:print(f[-16:],kind,repr(e)[:60])
