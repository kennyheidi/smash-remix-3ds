"""Build a private development CIA/CXI for install and launch testing."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import wave
import shutil
import argparse
from PIL import Image, ImageDraw, ImageFont
from build import ROOT,OUT,tool

# Two installable titles that keep separate saves. Unique IDs stay in the
# homebrew range (0xF8000-0xFFFFF), apart from the Smash 64 port (0xFF640/1)
# and far from any retail title such as Super Smash Bros. for Nintendo 3DS.
PROFILES={
    'fresh':dict(name='Smash Remix',process='SRemix',unique=0xF850F,product='CTR-P-SRMX',stem='smashremix'),
    'unlocked':dict(name='Smash Remix: All Unlocked',process='SRemixU',unique=0xFF64B,product='CTR-P-SRMU',stem='smashremix-unlocked'),
    'old3ds':dict(name='Smash Remix Old 3DS Test',process='SRemixO',unique=0xFF64D,product='CTR-P-SRMO',stem='smashremix-old3ds'),
    'cooptest':dict(name='Smash Remix Co-op Test',process='SRemixC',unique=0xFF64C,product='CTR-P-SRMC',stem='smashremix-coop'),
    'empty':dict(name='Smash Remix SD Test',process='SRemixE',unique=0xFF64E,product='CTR-P-SRME',stem='smashremix-empty'),
}
def port_version():
    """The port's version, written once in the shared source; a CIA stores it as major.minor.micro in one number."""
    import re
    from build import DECOMP
    text=(DECOMP.parent/'port/remix/remix_port_version.h').read_text()
    return re.search(r'REMIX_PORT_VERSION "(\d+)\.(\d+)\.(\d+)"',text).groups()
MAJOR,MINOR,MICRO=map(int,port_version())
TITLE_VERSION=MAJOR<<10|MINOR<<4|MICRO
MEMORY_MB=178
def title_id(profile):return 0x0004000000000000|(PROFILES[profile]['unique']<<8)

def run(*args):
    subprocess.run(list(map(str,args)),check=True,cwd=ROOT)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--variant',choices=['graphics','release','bench'],default='graphics');ap.add_argument('--profile',choices=list(PROFILES),default='fresh')
    ap.add_argument('--ask-rom',action='store_true',help='public release: carry rom.patch instead of the data, and build that on the console from the player\'s ROM');args=ap.parse_args()
    old=args.profile=='old3ds';profile=PROFILES[args.profile];built=args.variant+('-unlocked' if args.profile=='unlocked' else '')
    dst=OUT/'package'/(args.profile+('-ask' if args.ask_rom else ''));dst.mkdir(parents=True,exist_ok=True)
    romfs=OUT/'romfs'
    if args.profile=='empty':       # no data at all: everything is read from the SD card (src/rom_setup.c)
        romfs=OUT/'romfs-empty';romfs.mkdir(exist_ok=True)
        (romfs/'empty.txt').write_text('ROM and rom.patch: sdmc:/3ds/remix/\n')
        (romfs/'update.kind').write_text('empty\n')      # what the updater may install over this: src/update_3ds.c
        assert sorted(p.name for p in romfs.iterdir())==['empty.txt','update.kind']
    elif args.ask_rom:
        romfs=OUT/'romfs-ask';romfs.mkdir(exist_ok=True)
        ready=ROOT/'assets/rom.patch'   # from tools/unpack_rom_patch.py
        if ready.exists():shutil.copy2(ready,romfs/'rom.patch')
        else:run(sys.executable,ROOT/'tools/make_rom_patch.py',romfs/'rom.patch','--check')
        assert [p.name for p in romfs.iterdir()]==['rom.patch']
    shutil.copy2(OUT/built/('ssb64-'+built+'.elf'),dst/'ssb64-package.elf')
    from home_art import prepare
    prepare(dst,args.profile)
    audio=dst/'banner.wav'
    if not audio.exists():
        with wave.open(str(dst/'silent.wav'),'wb') as wav:
            wav.setparams((2,2,32000,0,'NONE','not compressed'));wav.writeframes(bytes(32000*4))
        audio=dst/'silent.wav'
    bt=tool('bannertool')
    makerom=tool('makerom')
    run(bt,'makesmdh','-s',profile['name'] if args.variant=='release' else 'Smash Remix development','-l',f'v{MAJOR}.{MINOR}.{MICRO} - '+('Test build for original Nintendo 3DS and 2DS' if old else 'Native New Nintendo 3DS port with stereoscopic 3D'),
        '-p','Decompilation and port contributors','-i',dst/'icon.png','-o',dst/'icon.smdh',
        '-r','regionfree','-f','visible,allow3d,recordusage' if old else 'visible,allow3d,new3ds,recordusage')
    run(bt,'makebanner','-i',dst/'banner.png','-a',audio,'-o',dst/'banner.bin')
    # Reuse the existing, console-tested homebrew capability profile, with a
    # distinct application identity and this title's private RomFS.
    rsf=(ROOT/'smash64.rsf').read_text()
    rsf=rsf.replace('Title: Smash64','Title: '+profile['process']).replace('ProductCode: CTR-P-SS64','ProductCode: '+profile['product']).replace('UniqueId: 0xFF640','UniqueId: '+hex(profile['unique']))
    assert 'UniqueId: '+hex(profile['unique']) in rsf
    if old:
        # The memory mode large retail games use on the original model.
        for a,b in [('SystemMode: 64MB','SystemMode: 80MB'),('SystemModeExt: 178MB','SystemModeExt: Legacy'),('CpuSpeed: 804MHz','CpuSpeed: 268MHz'),('EnableL2Cache: true','EnableL2Cache: false'),('CanAccessCore2: true','CanAccessCore2: false')]:
            assert rsf.count(a)==1,a;rsf=rsf.replace(a,b)
    rsf+='\nRomFs:\n  RootPath: "'+romfs.as_posix()+'"\n'
    (dst/'smash64.rsf').write_text(rsf)
    common=['-target','t','-exefslogo','-elf',dst/'ssb64-package.elf',
        '-rsf',dst/'smash64.rsf','-icon',dst/'icon.smdh','-banner',dst/'banner.bin']
    for fmt,suffix in [('cia','cia'),('ncch','cxi')]:
        run(makerom,'-f',fmt,*common,*(['-ver',str(TITLE_VERSION)] if fmt=='cia' else []),'-o',dst/(profile['stem']+'.'+suffix))
    report={'development_only':args.variant!='release','build_variant':args.variant,'profile':args.profile,'title_id':f'{title_id(args.profile):016x}','memory_mb':80 if old else MEMORY_MB,'validation_complete':False,'fully_playable':False,'files':{}}
    for path in dst.glob(profile['stem']+'.c*'):
        report['files'][path.name]={'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    (dst/'package.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
