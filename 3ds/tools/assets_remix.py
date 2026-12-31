"""Convert the Torch-extracted Smash Remix o2r into the 3DS asset layout.

The o2r is built locally from the user's own Smash Remix 2.0.1 ROM by BattleShip's
Torch.  Relocation resources carry the original big-endian payload; blobs are
wrapped in LUS's 64-byte resource header plus a little-endian u32 size.
"""
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path
from build import ROOT, CONFIG
from work_paths import WORKSPACE

O2R = Path(CONFIG.get('remix_o2r', str(WORKSPACE / 'remix-o2r/BattleShip.o2r')))
COUNT = 5455
HEADER = 64


def read_blob(z, name):
    raw = z.read(name)
    if len(raw) < HEADER + 4:
        raise ValueError(f'{name}: truncated blob')
    size = struct.unpack_from('<I', raw, HEADER)[0]
    data = raw[HEADER + 4:]
    if len(data) != size:
        raise ValueError(f'{name}: blob length {len(data)} != {size}')
    return data


def main():
    if not O2R.is_file():
        raise SystemExit(f'Missing {O2R}; run Torch against the Remix ROM first')
    out = ROOT / 'assets'
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(O2R) as z:
        names = z.namelist()
        reloc_names = [n for n in names if n.startswith('reloc_')]
        by_id = {}
        blobs = []
        for i, name in enumerate(sorted(reloc_names)):
            if i % 500 == 0:
                print(f'Packing reloc {i}/{len(reloc_names)}', flush=True)
            raw = z.read(name)
            body = raw[HEADER:]
            fid, intern, extern, num_ext = struct.unpack_from('<IHHI', body, 0)
            exids = struct.unpack_from(f'<{num_ext}H', body, 12) if num_ext else ()
            data_size = struct.unpack_from('<I', body, 12 + 2 * num_ext)[0]
            data = body[16 + 2 * num_ext:16 + 2 * num_ext + data_size]
            if len(data) != data_size:
                raise ValueError(f'{name}: truncated payload')
            if not 0 <= fid < COUNT or fid in by_id:
                raise ValueError(f'{name}: invalid/duplicate file id {fid}')
            payload = data + struct.pack(f'<{num_ext}H', *exids)
            by_id[fid] = (payload, name, len(data), intern, extern, list(exids))
            blobs.append(dict(name=name, size=len(data), file_id=fid,
                              sha256=hashlib.sha256(data).hexdigest()))
        missing = [i for i in range(COUNT) if i not in by_id]
        if missing:
            raise ValueError(f'Missing reloc ids: {missing[:10]}')
        # Payloads are stored in file-id order; compute matching offsets.
        offset = 16 + COUNT * 20
        entry_parts = []
        payload_parts = []
        for i in range(COUNT):
            payload, name, size, intern, extern, exids = by_id[i]
            entry_parts.append(struct.pack('<IIIHHI', offset, size, len(exids), intern, extern, 0))
            payload_parts.append(payload)
            offset += len(payload)
        entries = b''.join(entry_parts)
        payloads = b''.join(payload_parts)
        # Validate external dependency ids and target bounds like assets.py.
        sizes = [0] * COUNT
        for i in range(COUNT):
            sizes[i] = by_id[i][2]
        for i in range(COUNT):
            _, name, _, intern, extern, exids = by_id[i]
            for dep in exids:
                if dep >= COUNT:
                    raise ValueError(f'{name}: invalid dependency {dep}')
            if intern != 0xffff and intern * 4 + 4 > sizes[i]:
                raise ValueError(f'{name}: intern chain offset outside data')
            if extern != 0xffff and extern * 4 + 4 > sizes[i]:
                raise ValueError(f'{name}: extern chain offset outside data')
        pack = b'SSB3DPAK' + struct.pack('<II', 1, COUNT) + entries + payloads
        (out / 'reloc.pak').write_bytes(pack)
        (out / 'reloc.manifest.json').write_text(json.dumps(
            {'summary': dict(o2r=str(O2R), o2r_sha256=hashlib.sha256(O2R.read_bytes()).hexdigest(),
                             pack_sha256=hashlib.sha256(pack).hexdigest(), files=COUNT,
                             pack_bytes=len(pack)), 'entries': blobs}, indent=2))
        print('Wrote reloc.pak', len(pack), 'bytes,', COUNT, 'files', flush=True)

        blob_manifest = []
        for name in names:
            if name.startswith('audio/') or name.startswith('particles/') or name.startswith('remix/'):
                data = read_blob(z, name)
                path = out / (name + '.bin')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                blob_manifest.append(dict(name=name, size=len(data),
                                          sha256=hashlib.sha256(data).hexdigest()))
                print('Wrote blob', name, len(data), flush=True)
        (out / 'blobs.json').write_text(json.dumps(blob_manifest, indent=2))

    # The 3DS loader indexes dependencies separately so sizing calls never read payloads.
    from prepare_reloc_index import main as prepare_index
    prepare_index()

    if not (out / 'initial-save.bin').exists():
        (out / 'initial-save.bin').write_bytes(bytes(262144))


if __name__ == '__main__':
    main()
