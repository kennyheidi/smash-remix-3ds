"""Link an explicitly labelled diagnostic 3DSX for engine bring-up in Azahar."""
from pathlib import Path
import subprocess
import sys
import shutil
import struct
import argparse
import os
from build import ROOT,UPSTREAM,ARM,SDK,BIN,OUT,ARCH,GCC_VERSION,tool,run,game_flags
from work_paths import WORKSPACE

def install_extras():
    """Put the added fighters, their voices and the added stage into the cooked data."""
    if (WORKSPACE / 'pichu-patch/extra_characters/Pichu').is_dir():
        from install_pichu import main as install_pichu
        install_pichu()
    from fix_piano_black import fix_piano_black
    fix_piano_black()
    from install_yzelda import main as install_yzelda
    install_yzelda()
    from install_robert import main as install_robert
    install_robert()
    from install_robert_moves import main as install_robert_moves
    install_robert_moves()
    from robert_costumes import main as install_robert_costumes
    install_robert_costumes()
    from robert_names import main as install_robert_names
    install_robert_names()
    from robert_emblem import main as install_robert_emblem
    install_robert_emblem()
    if (WORKSPACE / 'pichu-patch/extra_characters/Pichu').is_dir():
        from install_pichu_extras import main as install_pichu_extras
        install_pichu_extras()
    from install_cloud import main as install_cloud
    install_cloud()
    from install_tifa import main as install_tifa
    install_tifa()
    from install_gex import main as install_gex
    install_gex()
    from install_channel_stage import main as install_channel_stage
    install_channel_stage()
    from install_brian import main as install_brian
    install_brian()
    from install_shantae import main as install_shantae
    install_shantae()
    from install_ikea_stage import main as install_ikea_stage
    install_ikea_stage()
    from install_kmart_stage import main as install_kmart_stage
    install_kmart_stage()
    from fit_sizes import main as fit_sizes
    fit_sizes()
    # Robert's move restore rewrites the RAM image, so the EXTRA light-spark
    # graphics have to be appended again after that restore.
    from install_yzelda import append_extra_gfx, ROM
    ram_path = ROOT / 'assets' / 'remix' / 'ram_image.bin'
    ram_path.write_bytes(append_extra_gfx(ram_path.read_bytes(), ROM.read_bytes()))
    # Bottom-screen portraits are decoded from reloc.pak, so this has to run
    # after Pichu's, Young Zelda's, Robert's, and Cloud's portrait sprites are appended.
    from prepare_bottom_assets import main as prepare_bottom
    prepare_bottom()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--render',action='store_true');ap.add_argument('--release',action='store_true');ap.add_argument('--bench',action='store_true');ap.add_argument('--profile',choices=['fresh','unlocked','cooptest'],default='fresh');args=ap.parse_args()
    if args.bench:args.release=True
    if args.release:args.render=True
    from prepare_new3ds_prompts import main as prepare_prompts
    prepare_prompts()
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    variant='bench' if args.bench else 'release' if args.release else 'graphics' if args.render else 'bringup'
    if args.profile=='unlocked':variant+='-unlocked'
    profile=['-DSSB_PROFILE_UNLOCKED','-DSSB_DATA_DIR="sdmc:/3ds/smashremix-unlocked"'] if args.profile=='unlocked' else ['-DSSB_COOP_TEST','-DSSB_DATA_DIR="sdmc:/3ds/smashremix-coop"'] if args.profile=='cooptest' else []
    out=OUT/variant;out.mkdir(parents=True,exist_ok=True)
    objects=[]
    sources=[ROOT/'src/game_host.c',ROOT/'src/vanilla_policy.c',ROOT/'src/coroutine.c',ROOT/'src/platform_3ds.c',ROOT/'src/performance.c',ROOT/'src/save_layout_check.c',ROOT/'src/stereo_camera.c',ROOT/'src/remix_port_stubs.c',ROOT/'src/heaps_3ds.c',ROOT/'src/sample_stream.c']
    sources += [ROOT/'src/display_settings.c',ROOT/'src/io_worker.c']
    if args.bench:sources.append(ROOT/'src/bench_wraps.c')
    sources += [ROOT/'src/audio_pace.c',ROOT/'src/control_settings.c',ROOT/'src/control_input.c',ROOT/'src/control_game.c',ROOT/'src/robert_taunt.c',ROOT/'src/extra_fgm.c']
    sources += [ROOT/'src/bottom_game.c',ROOT/'src/bottom_draw.c',ROOT/'src/spinner.c',ROOT/'src/bottom_3ds.c',ROOT/'src/prompt_3ds.c',ROOT/'src/port_menu_input.c',ROOT/'src/wallpaper.c',ROOT/'src/native_data.c',ROOT/'src/rom_setup.c',ROOT/'src/update_3ds.c',ROOT/'src/rom_patch.c',ROOT/'src/vpk0.c']
    if args.render:
        from prepare_render import main as prepare
        prepare()
        run([tool('picasso'),'-o',out/'shader.shbin',ROOT/'renderer/shader.v.pica'])
        shader=(out/'shader.shbin').read_bytes()
        shader_c=out/'shader.c';shader_c.write_text('const unsigned char shader_shbin[] __attribute__((aligned(4)))={'+','.join(map(str,shader))+'};\nconst unsigned shader_shbin_size='+str(len(shader))+';\n')
        sources += [ROOT/'src/render_thread.c',ROOT/'src/render_bridge.c',ROOT/'src/render_device.c',ROOT/'renderer/gfx_pc.c',ROOT/'renderer/gfx_cc.c',ROOT/'renderer/gfx_citro3d.c',shader_c]
    else:sources.append(ROOT/'src/bringup_render.c')
    for src in sources:
        obj=out/(src.stem+'.o')
        if src.stem in ['game_host','vanilla_policy','render_bridge','gfx_pc','save_layout_check','stereo_camera','bottom_game','wallpaper','control_game']:
            flags=game_flags()
        else:
            flags=[*ARCH,'-std=gnu11','-O2','-g','-D__3DS__','-DSSB_BRINGUP',
                   '-ffunction-sections','-fdata-sections',
                   '-fshort-enums' if src.stem in ['platform_3ds','performance','render_device','gfx_citro3d','bottom_3ds','io_worker','heaps_3ds','port_menu_input','update_3ds'] else '-fno-short-enums',
                   '-I'+str(SDK/'libctru/include'),'-I'+str(UPSTREAM/'port'),
                   '-isystem',str(ARM/'arm-none-eabi/include')]
        if src.stem=='update_3ds':flags += ['-isystem',str(SDK/'portlibs/3ds/include')]
        flags += ['-I'+str(ROOT/'include'),'-I'+str(ROOT/'renderer')]
        if args.render:flags += ['-DTARGET_N3DS','-DSSB_GRAPHICS']
        if args.release:flags += ['-DSSB_RELEASE']
        if args.bench:flags += ['-DSSB_BENCH']
        flags += profile
        flags += os.environ.get('SSB_EXTRA_CFLAGS','').split()  # e.g. -DSSB_STAGE_PROFILE
        run([BIN/'clang.exe',*flags,'-c',src,'-o',obj]);objects.append(obj)
    asm=(UPSTREAM/'port/coroutine_armv7.S').read_text().replace('.fpu    vfpv3-d16','.fpu    vfp')
    (out/'coroutine_arm.S').write_text(asm)
    obj=out/'coroutine_arm.o'
    run([BIN/'clang.exe',*ARCH,'-c',out/'coroutine_arm.S','-o',obj]);objects.append(obj)
    libs=ARM/'arm-none-eabi/lib/armv6k/fpu'
    gcc=ARM/'lib/gcc/arm-none-eabi'/GCC_VERSION/'armv6k/fpu'
    script=(ARM/'arm-none-eabi/lib/3dsx.ld').read_text()
    script=script.replace('data   PT_LOAD FLAGS(6)','tls    PT_TLS FLAGS(4);\n\tdata   PT_LOAD FLAGS(6)')
    for start,end in [('\t.tdata :','\t.tbss :'),('\t.tbss :','\t/*')]:
        a=script.index(start);b=script.index(end,a+len(start))
        script=script[:a]+script[a:b].replace(': data',': data : tls')+script[b:]
    script=script.replace('.bss ALIGN(4)','.bss ALIGN(32)').replace('*(.data.*)','*(.data.*)\n\t\t*(.got .got.*)')
    script += '\nPROVIDE(__text_start = 0x00100000);\n'
    layout=out/'3dsx-lld.ld';layout.write_text(script)
    elf=out/('ssb64-'+variant+'.elf')
    cmd=[BIN/'ld.lld.exe','-T',layout,'--gc-sections','--emit-relocs','--error-limit=0',
         '-Map='+str(out/'ssb64-bringup.map'),libs/'3dsx_crt0.o',gcc/'crti.o',gcc/'crtbegin.o',
         *objects,'-L'+str(SDK/'libctru/lib'),'-L'+str(SDK/'portlibs/3ds/lib'),'-L'+str(libs),'-L'+str(gcc),
         '--start-group',OUT/'libssb64-game.a',OUT/'libssb64-support.a',
         '-lstdc++',*(['-lcitro3d'] if args.render else []),'-lcurl','-lmbedtls','-lmbedx509','-lmbedcrypto','-lz','-lctru','-lm','-lc','-lsysbase','-lgcc','--end-group',
         gcc/'crtend.o',gcc/'crtn.o','-o',elf]
    cmd+=['--wrap=abort','--wrap=threadCreate','--wrap=ftParamUpdatePlayerBattleStats','--wrap=lbCommonDrawSObjAttr']
    cmd+=['--wrap=ftCommonAttackLw4CheckInterruptSquat']
    if args.bench:cmd+=['--wrap=lbRelocGetForceExternHeapFile','--wrap=portRelocByteSwapBlob','--wrap=port_aobj_register_halfswapped_range','--wrap=port_aobj_event32_unhalfswap_stream','--wrap=port_aobj_unhalfswap_visit']
    if args.render:cmd+=['--wrap=portResetStructFixups','--wrap=portEvictStructFixupsInRange','--wrap=portTextureCacheDeleteRange']
    p=subprocess.run(list(map(str,cmd)),capture_output=True,text=True)
    (out/'link.log').write_text(p.stdout+p.stderr)
    if p.returncode:
        print((p.stdout+p.stderr)[:11000]);return 1
    # Data unpacked from a release's rom.patch already has everything the installers add.
    if not (ROOT/'assets/rom.patch').exists():install_extras()
    romfs=OUT/'romfs';romfs.mkdir(parents=True,exist_ok=True)
    for src in (ROOT/'assets').rglob('*'):
        if src.is_file() and src.suffix in ['.pak','.bin'] and 'pichu-backup' not in src.parts:
            dst=romfs/src.relative_to(ROOT/'assets');dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists() or dst.stat().st_mtime<src.stat().st_mtime:shutil.copy2(src,dst)
    smdh=out/'bringup.smdh'
    from home_art import prepare as prepare_home_art
    prepare_home_art(out,args.profile)
    short='Smash Remix: All Unlocked' if args.profile=='unlocked' else 'Smash Remix' if args.release else 'SSB64 development'
    long='Native New Nintendo 3DS port with stereoscopic 3D' if args.release else 'Engine and renderer validation build'
    run([tool('bannertool'),'makesmdh','-s',short,'-l',long,'-p','Decompilation and port contributors',
         '-i',out/'icon.png','-o',smdh,'-r','regionfree','-f','visible,allow3d,new3ds,recordusage'])
    run([tool('3dsxtool'),elf,out/('ssb64-'+variant+'.3dsx'),
         '--smdh='+str(smdh),'--romfs='+str(romfs)])
    print('Diagnostic binary:',elf)
    return 0

if __name__=='__main__':sys.exit(main())
