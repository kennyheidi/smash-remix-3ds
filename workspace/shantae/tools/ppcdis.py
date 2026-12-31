import sys;sys.path.insert(0,'@WORKSPACE@/shantae/tools')
import hsd,struct,capstone
f,r=hsd.fighter()
def show(code,rel,nrel,tab,n):
    R={}
    for i in range(nrel):
        a,b=f.u(rel+8*i),f.u(rel+8*i+4);R[a&0xFFFFFF]=(a>>24,b)
    ent={f.u(tab+8*i+4):f.u(tab+8*i) for i in range(n)}
    end=max(R)+0x60
    md=capstone.Cs(capstone.CS_ARCH_PPC,capstone.CS_MODE_32|capstone.CS_MODE_BIG_ENDIAN)
    print('entries',{hex(k):v for k,v in ent.items()},'relocs',nrel)
    for o in range(0,end,4):
        w=f.d[code+o:code+o+4]
        if o in ent:print('=== FUNC',ent[o])
        x=next(md.disasm(w,o),None)
        t=f'{x.mnemonic} {x.op_str}' if x else '.word '+w.hex()+' '+str(round(struct.unpack('>f',w)[0],4))
        q=R.get(o) or R.get(o+2)
        if q and q[0]==6:continue
        print(f'{o:4x}: {t}',(f'  <{q[0]} {q[1]:x}'+(f' = {round(struct.unpack_from(">f",f.d,code+q[1])[0],5)}' if q[0]==4 else '')+'>') if q else '')
        if x and x.mnemonic=='blr':print()
