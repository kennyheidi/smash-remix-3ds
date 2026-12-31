"""Generate 3DS adaptations of BattleShip-remix's port/remix modules.

The desktop modules obtain blobs through libultraship's resource manager and
persist settings through the Ship GUI.  On the 3DS the same logic reads the
converted o2r blobs through nativeLoadBlob and uses an in-memory CVar shim.
"""
from build import ROOT, UPSTREAM

def write(name, text):
    path = ROOT/'generated'/name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        path.write_text(text, encoding='utf-8')

def adapt_ram_image():
    s = (UPSTREAM/'port/remix/remix_ram_image.cpp').read_text(encoding='utf-8')
    s = s.replace('#include <ship/Context.h>\n#include <ship/resource/ResourceManager.h>\n#include <ship/resource/type/Blob.h>\n',
                  '#include "native_assets.h"\n')
    old = '''std::shared_ptr<Ship::Blob> loadRamImageBlob()
{
    auto ctx = Ship::Context::GetInstance();
    if (!ctx) {
        return nullptr;
    }
    return std::dynamic_pointer_cast<Ship::Blob>(ctx->GetResourceManager()->LoadResource(kRamImagePath));
}'''
    new = '''std::shared_ptr<std::vector<uint8_t>> loadRamImageBlob()
{
    (void)kRamImagePath;
    return nativeLoadBlob("remix/ram_image");
}'''
    assert old in s
    s = s.replace(old, new)
    s = s.replace('const std::vector<uint8_t> &bytes = blob->Data;', 'const std::vector<uint8_t> &bytes = *blob;')
    write('remix_ram_image.cpp', s)

def adapt_roster():
    s = (UPSTREAM/'port/remix/remix_roster.cpp').read_text(encoding='utf-8')
    s = s.replace('#include <ship/Context.h>\n#include <ship/resource/ResourceManager.h>\n#include <ship/resource/type/Blob.h>\n',
                  '#include "native_assets.h"\n')
    old = '''std::shared_ptr<Ship::Blob> loadRemixBlob()
{
    auto ctx = Ship::Context::GetInstance();
    if (!ctx) {
        spdlog::warn("remix_roster: no Ship::Context; Remix fighters disabled");
        return nullptr;
    }
    auto resource = ctx->GetResourceManager()->LoadResource("__OTR__remix/fighters");
    auto blob = std::dynamic_pointer_cast<Ship::Blob>(resource);
    if (!blob) {
        spdlog::warn("remix_roster: resource 'remix/fighters' not found in the o2r; Remix fighters disabled");
    }
    return blob;
}'''
    new = '''std::shared_ptr<std::vector<uint8_t>> loadRemixBlob()
{
    auto blob = nativeLoadBlob("remix/fighters");
    if (!blob) {
        spdlog::warn("remix_roster: resource 'remix/fighters' not found in the o2r; Remix fighters disabled");
    }
    return blob;
}'''
    assert old in s
    s = s.replace(old, new)
    s = s.replace('blob->Data', '*blob')
    s += '''\n\nextern "C" int port_remix_roster_load(void)\n{\n    return remix_roster_load() ? 1 : 0;\n}\n'''
    write('remix_roster.cpp', s)

def adapt_cvar_save():
    s = (UPSTREAM/'port/remix/remix_cvar_save.cpp').read_text(encoding='utf-8')
    # Keep the header and function signature, replace the GUI flush with the shim store.
    a = s.index('namespace {')
    b = s.index('extern "C" void remix_cvar_set_saved')
    s = s[:a] + s[b:]
    s = s.replace('const bool changed = (CVarGet(name) == nullptr) || (CVarGetInteger(name, value) != value);',
                  'const bool changed = !CVarExists(name) || (CVarGetInteger(name, value) != value);')
    s = s.replace('#include <ship/Context.h>\n#include <ship/window/Window.h>\n#include <ship/window/gui/Gui.h>\n', '')
    s = s.replace('    if (changed) {\n        SaveNextFrame();\n    }\n', '    (void)changed;\n')
    write('remix_cvar_save.cpp', s)

def adapt_display_settings():
    s = (UPSTREAM/'port/remix/remix_display_settings.cpp').read_text(encoding='utf-8')
    a = s.index('#ifdef REGION_REMIX')
    b = s.index('#endif', a)
    s = s[:a] + '#ifdef REGION_REMIX\n\nextern "C" void remix_display_settings_sync(void) {}\n\n' + s[b:]
    write('remix_display_settings.cpp', s)

def adapt_training():
    s = (UPSTREAM/'port/remix/remix_training.cpp').read_text(encoding='utf-8')
    s = s.replace('#include <ship/Context.h>\n#include <ship/window/Window.h>\n#include <ship/window/gui/Gui.h>\n', '')
    a = s.index('namespace {\n\n/** The port menu')
    s = s[:a] + '''#include "native_bottom.h"

extern "C" void remix_training_open_menu(void) {
    nativeBottomMenuOpenTraining();
}

extern "C" int remix_training_is_menu_open(void) {
    return native_bottom_menu_open ? 1 : 0;
}
'''
    write('remix_training.cpp', s)

def adapt_command_hooks():
    s = (UPSTREAM/'port/remix/remix_command_hooks.cpp').read_text(encoding='utf-8')
    s = s.replace('#include "remix_command_hooks.h"\n', '')
    s = s.replace('void RegisterRemixCommandListeners()', 'extern "C" void RegisterRemixCommandListeners()')
    write('remix_command_hooks.cpp', s)

def prepare():
    adapt_command_hooks()
    adapt_ram_image()
    adapt_roster()
    adapt_cvar_save()
    adapt_display_settings()
    adapt_training()

if __name__ == '__main__':
    prepare()
