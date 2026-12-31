"""Generate narrow adaptations of the pinned asset bridges to local ROM reads."""
from pathlib import Path
import re
from build import ROOT, UPSTREAM

def write(name, text):
    path=ROOT/'generated'/name
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists() or path.read_text(encoding='utf-8')!=text:
        path.write_text(text,encoding='utf-8')

def bridges():
    for name in ['lbreloc_bridge','audio_bridge','particle_bank_bridge']:
        s=(UPSTREAM/'port/bridge'/f'{name}.cpp').read_text(encoding='utf-8')
        s=re.sub(r'^#include <ship/[^\n]+\n','',s,flags=re.M)
        s='#include "native_assets.h"\n#include "native_data.h"\n'+s
        if name=='lbreloc_bridge':
            a=s.index('static std::shared_ptr<RelocFile> portLoadRelocResource(')
            b=s.index('// All game-facing functions have C linkage',a)
            s=s[:a]+'''static std::shared_ptr<RelocFile> portLoadRelocResource(u32 file_id)
{
    if (file_id >= RELOC_FILE_COUNT || gRelocFileTable[file_id] == NULL) return nullptr;
    return nativeLoadReloc(file_id);
}

'''+s[b:]
            a=s.index('static bool portReadRelocFileSizeInfoUncached(')
            b=s.index('/* Stage files share dependencies',a)
            s=s[:a]+'''static bool portReadRelocFileSizeInfoUncached(u32 file_id, RelocFileSizeInfo *info)
{
    if (file_id >= RELOC_FILE_COUNT || gRelocFileTable[file_id] == NULL) return false;
    NativeRelocInfo nfo = nativeRelocInfo(file_id);
    info->data_size = nfo.size;
    info->extern_ids.assign(nfo.deps, nfo.deps + nfo.count);
    return true;
}

'''+s[b:]
        elif name=='audio_bridge':
            s=s.replace('std::shared_ptr<Ship::IResource> resource;',
                        'std::shared_ptr<std::vector<uint8_t>> resource;\n    std::shared_ptr<void> storage;')
            # 3DS has ~80 MB of heap; keep the large TBL/music blobs across
            # audio restarts and release the 16 MB CTL blobs right after
            # parsing instead of holding all 72 MB plus duplicates.
            s=s.replace('''static bool loadBlob(const char* name, AudioBlob& out) {
    auto data = nativeLoadBlob(name);''','''static bool loadBlob(const char* name, AudioBlob& out) {
    if (out.resource && out.data) return true;
    auto data = nativeLoadBlob(name);''')
            old_load='''    bool ok = true;
    ok = ok && loadBlob("audio/B1_sounds1_ctl", sounds1_ctl);
    ok = ok && loadBlob("audio/B1_sounds1_tbl", sounds1_tbl);
    ok = ok && loadBlob("audio/B1_sounds2_ctl", sounds2_ctl);
    ok = ok && loadBlob("audio/B1_sounds2_tbl", sounds2_tbl);
    ok = ok && loadBlob("audio/S1_music_sbk",   music_sbk);
'''
            a_load=s.index('static bool loadBlob(')
            s=s[:a_load]+'''static bool loadSamples(const char* name, AudioBlob& out) {
    if (out.storage && out.data) return true;
    NativeStorage samples = nativeLoadStorage(name);
    out.data = samples.data; out.size = samples.size; out.storage = samples.owner;
    return out.data != nullptr;
}

'''+s[a_load:]
            new_load='''    bool ok = true;
    /* The larger bank first, so it gets any spare linear memory. */
    ok = ok && loadSamples("audio/B1_sounds2_tbl", sounds2_tbl);
    ok = ok && loadSamples("audio/B1_sounds1_tbl", sounds1_tbl);
'''
            assert old_load in s
            s=s.replace(old_load,new_load)
            old_bank='''    {
        BankParser parser(sounds1_ctl.data, sounds1_ctl.size, tbl1, &sSYAudioHeap);'''
            new_bank='''    {
        if (!loadBlob("audio/B1_sounds1_ctl", sounds1_ctl)) return;
        BankParser parser(sounds1_ctl.data, sounds1_ctl.size, tbl1, &sSYAudioHeap);'''
            assert old_bank in s
            s=s.replace(old_bank,new_bank)
            old_end='''        sSYAudioSequenceBank2 = bf->bankArray[0];
        spdlog::info("audio_bridge: parsed sounds1_ctl → sSYAudioSequenceBank2 (music): {} instruments, rate={}",
                     sSYAudioSequenceBank2->instCount, sSYAudioSequenceBank2->sampleRate);
    }
    {
        BankParser parser(sounds2_ctl.data, sounds2_ctl.size, tbl2, &sSYAudioHeap);'''
            new_end='''        sSYAudioSequenceBank2 = bf->bankArray[0];
        spdlog::info("audio_bridge: parsed sounds1_ctl → sSYAudioSequenceBank2 (music): {} instruments, rate={}",
                     sSYAudioSequenceBank2->instCount, sSYAudioSequenceBank2->sampleRate);
        sounds1_ctl = AudioBlob{};
    }
    {
        if (!loadBlob("audio/B1_sounds2_ctl", sounds2_ctl)) return;
        BankParser parser(sounds2_ctl.data, sounds2_ctl.size, tbl2, &sSYAudioHeap);'''
            assert old_end in s
            s=s.replace(old_end,new_end)
            old_parse='''// N64 binary: 2(rev) + 2(cnt) + cnt * (4(offset) + 4(len))
// offset is relative to start of SBK data
static ALSeqFile* parseSeqFile(const u8* sbk, size_t sbkSize, ALHeap* heap) {
    s16 seqCount = readBE16s(sbk + 2);
    size_t allocSize = sizeof(ALSeqFile) + (seqCount > 1 ? (seqCount - 1) * sizeof(ALSeqData) : 0);
    auto* sf = (ALSeqFile*)alHeapAlloc(heap, 1, (s32)allocSize);
    sf->revision = readBE16s(sbk + 0);
    sf->seqCount = seqCount;

    // Point sequences straight into the SBK blob: it outlives the audio session
    // (music_sbk is file-scope) and Remix's 14.7 MB bank does not fit the heap.
    u8* sbkCopy = const_cast<u8*>(sbk);

    for (s16 i = 0; i < seqCount; i++) {
        u32 off = readBE32(sbk + 4 + i * 8);
        s32 len = readBE32s(sbk + 4 + i * 8 + 4);
        sf->seqArray[i].offset = sbkCopy + off; // Point into heap copy
        sf->seqArray[i].len    = len;
    }
    return sf;
}'''
            new_parse='''// 3DS: keep only the sequence table on the audio heap and stream each
// sequence from ROMFS when the game starts a track.  Holding the 14.7 MB
// music_sbk blob permanently costs too much of the 3DS application heap.
static FILE* sMusicSeqFile;
static s32 sMusicSeqCount;
static u32 sMusicSeqOffsets[512];
static s32 sMusicSeqLengths[512];

extern "C" int portAudioReadMusicSequence(unsigned int id, void *dst, size_t size) {
    if (id >= (unsigned int)sMusicSeqCount) return 0;
    /* The game rounds odd lengths up to an even byte count; pad that byte. */
    size_t length = (size_t)sMusicSeqLengths[id];
    if (size > length + (length & 1)) return 0;
    size_t count = size < length ? size : length;
    if (!sMusicSeqFile) sMusicSeqFile = nativeOpenData("audio/S1_music_sbk.bin");
    if (!sMusicSeqFile) return 0;
    if (fseek(sMusicSeqFile, (long)sMusicSeqOffsets[id], SEEK_SET) != 0) return 0;
    if (fread(dst, 1, count, sMusicSeqFile) != count) return 0;
    if (size > count) ((u8*)dst)[count] = 0;
    return 1;
}

static ALSeqFile* parseSeqFile(const u8* sbk, size_t sbkSize, ALHeap* heap) {
    (void)sbk; (void)sbkSize;
    FILE* f = nativeOpenData("audio/S1_music_sbk.bin");
    if (!f) return nullptr;
    u8 hdr[4];
    if (fread(hdr, 1, 4, f) != 4) { fclose(f); return nullptr; }
    s16 seqCount = readBE16s(hdr + 2);
    if (seqCount < 0 || seqCount > 512) { fclose(f); return nullptr; }
    size_t allocSize = sizeof(ALSeqFile) + (seqCount > 1 ? (seqCount - 1) * sizeof(ALSeqData) : 0);
    auto* sf = (ALSeqFile*)alHeapAlloc(heap, 1, (s32)allocSize);
    if (!sf) { fclose(f); return nullptr; }
    sf->revision = readBE16s(hdr + 0);
    sf->seqCount = seqCount;
    sMusicSeqCount = seqCount;
    for (s16 i = 0; i < seqCount; i++) {
        u8 ent[8];
        if (fread(ent, 1, 8, f) != 8) { fclose(f); return nullptr; }
        u32 off = readBE32(ent);
        s32 len = readBE32s(ent + 4);
        sMusicSeqOffsets[i] = off;
        sMusicSeqLengths[i] = len;
        sf->seqArray[i].offset = (u8 *)(uintptr_t)off;
        sf->seqArray[i].len = len;
    }
    fclose(f);
    if (!sMusicSeqFile) sMusicSeqFile = nativeOpenData("audio/S1_music_sbk.bin");
    return sf;
}'''
            assert old_parse in s
            s=s.replace(old_parse,new_parse)
            s=s.replace('#include <cstring>\n#include <unordered_map>', '#include <cstring>\n#include <cstdio>\n#include <unordered_map>')
            old_end2='''        sSYAudioSequenceBank1 = bf->bankArray[0];
        spdlog::info("audio_bridge: parsed sounds2_ctl → sSYAudioSequenceBank1 (SFX): {} instruments, rate={}",
                     sSYAudioSequenceBank1->instCount, sSYAudioSequenceBank1->sampleRate);
    }

    // Parse sequence file
    sSYAudioSeqFile = parseSeqFile(music_sbk.data, music_sbk.size, &sSYAudioHeap);'''
            new_end2='''        sSYAudioSequenceBank1 = bf->bankArray[0];
        spdlog::info("audio_bridge: parsed sounds2_ctl → sSYAudioSequenceBank1 (SFX): {} instruments, rate={}",
                     sSYAudioSequenceBank1->instCount, sSYAudioSequenceBank1->sampleRate);
        sounds2_ctl = AudioBlob{};
    }

    // Parse sequence file (table only; sequence bytes stream from ROMFS)
    sSYAudioSeqFile = parseSeqFile(nullptr, 0, &sSYAudioHeap);
    if (!sSYAudioSeqFile) return;'''
            assert old_end2 in s
            s=s.replace(old_end2,new_end2)
            a=s.index('    auto ctx = Ship::Context::GetInstance();',s.index('static bool loadBlob('))
            b=s.index('    spdlog::info(',a)
            s=s[:a]+'''    if (out.resource && out.data) return true;
    auto data = nativeLoadBlob(name);
    if (!data) return false;
    out.data = data->data();
    out.size = data->size();
    out.resource = data;
'''+s[b:]
        else:
            a=s.index('    auto ctx = Ship::Context::GetInstance();',s.index('static const std::vector<uint8_t> *ensurePristine('))
            b=s.index('    if (is_script_bank)',a)
            s=s[:a]+'''    auto blob = nativeLoadBlob(archive_path);
    if (!blob) return nullptr;
    std::vector<uint8_t> data(*blob);
'''+s[b:]
        write(name+'.cpp',s)

    byteswap()

def byteswap():
    s=(UPSTREAM/'port/bridge/lbreloc_byteswap.cpp').read_text(encoding='utf-8')
    write('lbreloc_byteswap.cpp',s)

if __name__=='__main__':
    bridges()
