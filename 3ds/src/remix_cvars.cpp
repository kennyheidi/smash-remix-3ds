#include <libultraship/bridge/consolevariablebridge.h>
#include <string>
#include <unordered_map>

namespace {
std::unordered_map<std::string, int32_t> sInts;
std::unordered_map<std::string, float> sFloats;
std::unordered_map<std::string, std::string> sStrings;
}

extern "C" {
int32_t CVarGetInteger(const char* name, int32_t defaultValue) {
    if (!name) return defaultValue;
    auto it = sInts.find(name);
    return it == sInts.end() ? defaultValue : it->second;
}
float CVarGetFloat(const char* name, float defaultValue) {
    if (!name) return defaultValue;
    auto it = sFloats.find(name);
    return it == sFloats.end() ? defaultValue : it->second;
}
const char* CVarGetString(const char* name, const char* defaultValue) {
    if (!name) return defaultValue;
    auto it = sStrings.find(name);
    return it == sStrings.end() ? defaultValue : it->second.c_str();
}
void CVarSetInteger(const char* name, int32_t value) {
    if (name) sInts[name] = value;
}
void CVarSetFloat(const char* name, float value) {
    if (name) sFloats[name] = value;
}
void CVarSetString(const char* name, const char* value) {
    if (name) sStrings[name] = value ? value : "";
}
void CVarClear(const char* name) {
    if (!name) return;
    sInts.erase(name);
    sFloats.erase(name);
    sStrings.erase(name);
}
bool CVarExists(const char* name) {
    if (!name) return false;
    return sInts.count(name) || sFloats.count(name) || sStrings.count(name);
}
}

/* The 3DS port keeps the Remix options in a text file beside the game save. */
#include "port_menu_bridge.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
extern "C" {
int nativeIoSubmit(void (*write)(const void*), const void* data, size_t bytes, unsigned key);
void port_log(const char*, ...);
extern uint32_t native_perf_error;
extern volatile int native_app_closing;
}
namespace {
std::string sPath, sTemp, sBackup;
std::string sSaved;

std::string Serialize() {
    std::vector<std::string> lines;
    char number[40];
    for (auto& e : sInts) lines.push_back("i " + e.first + "=" + std::to_string(e.second) + "\n");
    for (auto& e : sFloats) {
        std::snprintf(number, sizeof(number), "%.6f", (double)e.second);
        lines.push_back("f " + e.first + "=" + number + "\n");
    }
    for (auto& e : sStrings) {
        std::string value = e.second;
        for (char& c : value) if (c == '\n' || c == '\r') c = ' ';
        lines.push_back("s " + e.first + "=" + value + "\n");
    }
    std::sort(lines.begin(), lines.end());
    std::string out;
    for (auto& line : lines) out += line;
    return out;
}

void WriteOptions(const void* data) {
    if (native_app_closing) return;
    const char* text = static_cast<const char*>(data);
    size_t length = std::strlen(text);
    FILE* f = std::fopen(sTemp.c_str(), "wb");
    bool ok = f && std::fwrite(text, 1, length, f) == length;
    if (f && std::fclose(f)) ok = false;
    if (ok) {
        /* FAT rename does not replace an existing file. */
        std::remove(sBackup.c_str());
        bool hadPrevious = std::rename(sPath.c_str(), sBackup.c_str()) == 0;
        ok = std::rename(sTemp.c_str(), sPath.c_str()) == 0;
        if (!ok && hadPrevious) std::rename(sBackup.c_str(), sPath.c_str());
    }
    if (!ok) __atomic_fetch_add(&native_perf_error, 1, __ATOMIC_RELAXED);
}
}

extern "C" void portMenuLoadOptions(const char* dir) {
    std::string base = std::string(dir) + "/remix-options";
    sPath = base + ".cfg"; sTemp = base + ".tmp"; sBackup = base + ".bak";
    FILE* f = std::fopen(sPath.c_str(), "rb");
    if (!f) f = std::fopen(sBackup.c_str(), "rb");
    int count = 0;
    if (f) {
        char line[512];
        while (std::fgets(line, sizeof(line), f)) {
            line[std::strcspn(line, "\r\n")] = 0;
            if (!line[0] || line[1] != ' ') continue;
            char* eq = std::strchr(line + 2, '=');
            if (!eq) continue;
            *eq = 0;
            const char* name = line + 2;
            const char* value = eq + 1;
            if (line[0] == 'i') sInts[name] = (int32_t)std::strtol(value, nullptr, 10);
            else if (line[0] == 'f') sFloats[name] = std::strtof(value, nullptr);
            else if (line[0] == 's') sStrings[name] = value;
            else continue;
            count++;
        }
        std::fclose(f);
    }
    sSaved = Serialize();
    port_log("OPTIONS loaded %d\n", count);
}

extern "C" void portMenuSaveOptions(void) {
    if (sPath.empty() || native_app_closing) return;
    std::string now = Serialize();
    if (now == sSaved) return;
    if (nativeIoSubmit(WriteOptions, now.c_str(), now.size() + 1, 5) == 0) {
        sSaved = std::move(now);
        port_log("OPTIONS saved\n");
    } else {
        __atomic_fetch_add(&native_perf_error, 1, __ATOMIC_RELAXED);
    }
}
