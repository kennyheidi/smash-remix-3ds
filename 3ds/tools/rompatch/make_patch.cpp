// Builds rom.patch: how to rebuild the cooked data files from the player's own Smash Remix 2.0.1 ROM.
// Everything found in the ROM (as stored, or in one of its VPK0-compressed files) becomes a copy command;
// only the bytes that are not in the ROM are stored. The format is described in src/rom_patch.c.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
extern "C" {
#include "vpk0.h"
}
using Bytes = std::vector<uint8_t>;
static Bytes read(const std::string &p) {
    FILE *f = fopen(p.c_str(), "rb");
    if (!f) { fprintf(stderr, "cannot read %s\n", p.c_str()); exit(1); }
    fseek(f, 0, SEEK_END); Bytes b(ftell(f)); rewind(f);
    if (fread(b.data(), 1, b.size(), f) != b.size()) exit(1);
    fclose(f); return b;
}
static void put32(Bytes &b, uint32_t v) { for (int i = 0; i < 4; i++) b.push_back(v >> (8 * i)); }
static void putv(Bytes &b, uint32_t v) { while (v >= 128) { b.push_back(v | 128); v >>= 7; } b.push_back(v); }

static uint32_t crc32(const Bytes &b) {
    static uint32_t t[256];
    for (uint32_t i = 0; i < 256; i++) { uint32_t c = i; for (int k = 0; k < 8; k++) c = c >> 1 ^ (0xEDB88320u & -(c & 1)); t[i] = c; }
    uint32_t c = ~0u; for (uint8_t v : b) c = t[(c ^ v) & 255] ^ c >> 8;
    return ~c;
}

int main(int argc, char **argv) {   // rom packed.txt out.patch root pictures file...   (pictures: the recipe of the last file)
    Bytes rom = read(argv[1]), dict = rom;
    std::vector<uint32_t> at, size, base;
    if (FILE *f = fopen(argv[2], "r")) {
        unsigned a, s, n;
        while (fscanf(f, "%x %x %x", &a, &s, &n) == 3) { at.push_back(a); size.push_back(s); base.push_back(n); }
        fclose(f);
    }
    for (size_t i = 0; i < at.size(); i++) {
        uint32_t want = vpk0_decoded_size(&rom[at[i]], size[i]);
        Bytes out(want);
        if (!want || vpk0_decode(&rom[at[i]], size[i], out.data(), want) != want) { fprintf(stderr, "bad packed file %zu at %x\n", i, at[i]); return 1; }
        base[i] = dict.size();
        dict.insert(dict.end(), out.begin(), out.end());
    }
    const size_t turned = dict.size();   // then the ROM with the bytes of each word turned round
    dict.resize(turned + rom.size());
    for (size_t i = 0; i < rom.size(); i++) dict[turned + (i ^ 3)] = rom[i];
    const int W = 12, MIN = 16, BITS = 24;
    std::vector<uint32_t> head(1u << BITS, ~0u), chain(dict.size() / 4, ~0u);
    auto hash = [](const uint8_t *p) { uint64_t a; uint32_t b; memcpy(&a, p, 8); memcpy(&b, p + 8, 4);
        return uint32_t(((a * 0x9E3779B97F4A7C15ull) ^ (b * 0xC2B2AE3D27D4EB4Full)) >> (64 - BITS)); };
    for (size_t i = (dict.size() - W) / 4; i-- > 0;) { uint32_t h = hash(&dict[i * 4]); chain[i] = head[h]; head[h] = i; }

    Bytes ops, lits, names; size_t copied = 0, total = 0, count = 0;
    Bytes out; const char magic[] = "SRXPATC2"; out.insert(out.end(), magic, magic + 8);
    Bytes packed; for (size_t i = 0; i < at.size(); i++) { put32(packed, at[i]); put32(packed, size[i]); put32(packed, (i + 1 < at.size() ? base[i + 1] : turned) - base[i]); }
    for (int a = 6; a < argc; a++) {
        Bytes t = read(std::string(argv[4]) + "/" + argv[a]);
        uint32_t crc = crc32(t), len = strlen(argv[a]);
        bool drawn = a == argc - 1;
        size_t o0 = ops.size(), l0 = lits.size(), p = 0, lit = 0; uint32_t expect = 0, next = 0;
        auto flush = [&](size_t len, uint32_t src) { putv(ops, lit); lits.insert(lits.end(), t.begin() + p - lit, t.begin() + p); lit = 0;
            putv(ops, len); if (len) { uint32_t a = src >= turned ? 0x40000000u + uint32_t(src - turned) : src;
                int64_t d = int32_t(a - next); next = a + len; putv(ops, uint32_t(d) << 1 ^ uint32_t(d >> 63)); expect = src + len; copied += len; } count++; };
        while (!drawn && p < t.size()) {
            size_t best = 0; uint32_t src = 0;
            if (p + W <= t.size()) {
                auto look = [&](uint32_t s) { size_t n = 0, m = std::min(t.size() - p, (s < turned ? turned : dict.size()) - s); while (n < m && dict[s + n] == t[p + n]) n++; if (n > best) { best = n; src = s; } };
                if (expect + W < dict.size()) { look(expect); if (expect + lit < dict.size()) look(expect + lit); }
                if (best < 4096) { int tries = 0; for (uint32_t i = head[hash(&t[p])]; i != ~0u && tries < 256; i = chain[i], tries++) look(i * 4); }
            }
            if (best >= MIN) {
                while (lit && src && src != turned && dict[src - 1] == t[p - 1]) { src--; p--; lit--; best++; }
                flush(best, src); p += best;
            } else { p++; lit++; }
        }
        if (!drawn) flush(0, 0);
        total += t.size();
        names.push_back(len); names.insert(names.end(), argv[a], argv[a] + len);
        put32(names, t.size()); put32(names, crc); put32(names, ops.size() - o0); put32(names, lits.size() - l0);
        printf("%-34s %10zu  not in the ROM %9zu\n", argv[a], t.size(), lits.size() - l0);
    }
    Bytes pictures = read(argv[5]);
    put32(out, crc32(names)); put32(out, rom.size()); put32(out, crc32(rom)); put32(out, argc - 6); put32(out, at.size());
    put32(out, names.size()); put32(out, ops.size()); put32(out, lits.size()); put32(out, pictures.size());
    for (Bytes *b : {&packed, &names, &ops, &lits, &pictures}) out.insert(out.end(), b->begin(), b->end());
    FILE *f = fopen(argv[3], "wb"); fwrite(out.data(), 1, out.size(), f); fclose(f);
    printf("total %zu copied %zu ops %zu patch %zu\n", total, copied, count, out.size());
}
