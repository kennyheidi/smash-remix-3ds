/* C bridge exposing BattleShip-remix's port menu data to the 3DS bottom UI. */
#include "port_menu_bridge.h"

#include "remix/remix_toggles.h"
#include "remix/remix_toggle_actions.h"
#include "remix/remix_toggle_tips.h"
#include "remix/remix_player_panel.h"
#include "remix/remix_training.h"
#include "remix/remix_modes.h"
#include "remix/remix_cvar_save.h"
#include "remix/remix_symbols.h"
#include "remix/remix_port_version.h"
#include "remix/remix_whats_new.h"
#include "update_3ds.h"
#include "enhancements/enhancements.h"
extern "C" {
#include "native_controls.h"
#include "native_bottom.h"
#include "native_spinner.h"
#include "native_display.h"
}

#include <libultraship/bridge/consolevariablebridge.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

extern "C" {
void scRemixScreensOpen(int32_t screen, int32_t galleryPage);
int32_t gmRemixMatchResetRequest(void);
int32_t gmRemixMatchKoAllRequest(void);
int nativePortMenuTextInput(char *out, unsigned capacity, const char *initial);
}

namespace {

enum Action {
    ACT_NONE,
    ACT_TOGGLE,
    ACT_TOGGLE_ALL,
    ACT_LOAD_SUB_PROFILE,
    ACT_LOAD_PROFILE,
    ACT_OTHER_SCREEN,
    ACT_GALLERY_PAGE,
    ACT_PANEL,
    ACT_PANEL_RESET,
    ACT_PANEL_TAG,
    ACT_SMASHKETBALL,
    ACT_TAGTEAM,
    ACT_TRAINING,
    ACT_TRAINING_RESET,
    ACT_AUDIO,
    ACT_TAP_JUMP,
    ACT_CSTICK,
    ACT_WIDESCREEN,
    ACT_CLASSIC_COOP,
    ACT_COOP_FF,
    ACT_P1_CPU,
    ACT_KEEP_SCORES,
    ACT_MATCH_RESET,
    ACT_KO_ALL,
    ACT_UPDATE_AUTO,
    ACT_UPDATE_NOW,
    ACT_WHATS_NEW,
    ACT_SPINNER,
    ACT_SPINNER_RESET,
};

struct RowDef {
    uint8_t kind;
    uint8_t action;
    uint32_t a;
    int32_t b;
    std::string title;
};

struct PageDef {
    std::string name;
    std::vector<RowDef> rows;
};

std::vector<PageDef> sPages;
bool sBuilt;
int sTrainingPage = -1;
int sWhatsNew;      /* 0: the newest version */

const char *const kProfileNames[REMIX_TOGGLE_PROFILE_COUNT] = {
    "Community", "Tournament", "Netplay", "Japanese",
};

const char *const kGalleryPageNames[40] = {
    "Mario", "DK", "Link", "Samus", "Yoshi", "Kirby", "Fox", "Pikachu",
    "Luigi", "Captain Falcon", "Ness", "Jigglypuff", "Ganondorf", "Young Link",
    "Dr. Mario", "Falco", "Wario", "Bowser", "Wolf", "Conker", "Mewtwo", "Marth",
    "Sonic", "Sheik", "Marina", "Dedede", "Goemon", "Banjo", "Crash", "Peach",
    "Dark Samus", "Lucas", "Slippy & Peppy", "Roy", "Dr. Luigi", "Lanky Kong",
    "Dragon King", "Ebisumaru", "Mad Piano", "Remix",
};

const char *const kAudioCVars[4] = {
    "gSettings.Audio.MasterVolume",
    "gSettings.Audio.MusicVolume",
    "gSettings.Audio.SFXVolume",
    "gSettings.Audio.VoiceVolume",
};

const char *const kAudioNames[4] = {
    "Master Volume", "Music Volume", "Sound Volume", "Voice Volume",
};

void AddHeader(PageDef &page, const std::string &title) {
    page.rows.push_back({ PORT_MENU_ROW_HEADER, ACT_NONE, 0, 0, title });
}

void AddText(PageDef &page, const std::string &title) {
    page.rows.push_back({ PORT_MENU_ROW_TEXT, ACT_NONE, 0, 0, title });
}

void AddButton(PageDef &page, const std::string &title, Action action, uint32_t a = 0, int32_t b = 0) {
    page.rows.push_back({ PORT_MENU_ROW_BUTTON, static_cast<uint8_t>(action), a, b, title });
}

void AddInput(PageDef &page, const std::string &title, Action action, uint32_t a = 0, int32_t b = 0) {
    page.rows.push_back({ PORT_MENU_ROW_INPUT, static_cast<uint8_t>(action), a, b, title });
}

void AddAdjustable(PageDef &page, int kind, const std::string &title, Action action, uint32_t a = 0, int32_t b = 0) {
    page.rows.push_back({ static_cast<uint8_t>(kind), static_cast<uint8_t>(action), a, b, title });
}

/** The About page, with what the chosen version brought. */
void FillAbout(PageDef &page) {
    page.rows.clear();
    page.name = "About";
    AddHeader(page, "Smash Remix for Nintendo 3DS");
    AddText(page, "Port version " REMIX_PORT_VERSION);
    AddHeader(page, "What's New");
    AddAdjustable(page, PORT_MENU_ROW_COMBO, "Version", ACT_WHATS_NEW);
    AddText(page, kRemixWhatsNew[sWhatsNew].date);
    for (const char *line : kRemixWhatsNew[sWhatsNew].lines) {
        if (line == nullptr) break;
        AddText(page, line);
    }
    AddHeader(page, "About This Port");
    AddText(page, "Smash Remix 2.0.1 native C port");
    AddText(page, "Bottom-screen menu for Nintendo 3DS");
    AddText(page, "Based on BattleShip by the Smash 64 decomp");
    AddText(page, "Uses your own Smash Remix 2.0.1 ROM");
    AddText(page, "Credits and AI disclaimer: 2 pages back");
    AddHeader(page, "Menu Controls");
    AddText(page, "SELECT or B: close this menu");
    AddText(page, "D-pad up/down: choose a row");
    AddText(page, "D-pad left/right, A: change a row");
    AddText(page, "Hold X: move in finer steps");
    AddText(page, "L / R: switch pages");
    AddText(page, "Tap rows or drag the list");
}

bool IsProfileLoaderRow(const remix_toggles::Toggle &toggle) {
    return toggle.hasAction && (toggle.title == "Load Profile:");
}

bool IsToggleWithoutPortEffect(const remix_toggles::Toggle &toggle) {
    return (toggle.entryAddr == REMIX_SYM_Toggles__entry_widescreen) ||
           (toggle.entryAddr == REMIX_SYM_Toggles__entry_stereo_fix) ||
           /* The 3DS renderer has no MSAA, and FPS is always on the bottom screen. */
           (toggle.entryAddr == REMIX_SYM_Toggles__entry_disable_aa) ||
           (toggle.entryAddr == REMIX_SYM_Toggles__entry_fps);
}

std::string ToggleAllLabel(const remix_toggles::ToggleAllRow &row) {
    std::string title = row.title;
    if (!title.empty() && (title.back() == ':')) {
        title.pop_back();
    }
    return (title == "Toggle") ? "Toggle all" : title + ": toggle all";
}

const char *ProfileKind(remix_toggles::Group group) {
    return (group == remix_toggles::Music) ? "music" : "stage";
}

const remix_panel::Option *FindPanelOption(int option) {
    for (const auto &item : remix_panel::All()) {
        if (static_cast<int>(item.id) == option) {
            return &item;
        }
    }
    return nullptr;
}

const remix_training::Option *FindTrainingOption(int option) {
    for (const auto &item : remix_training::All()) {
        if (static_cast<int>(item.id) == option) {
            return &item;
        }
    }
    return nullptr;
}

void BuildPages() {
    sPages.clear();

    const auto &toggles = remix_toggles::All();
    if (toggles.empty()) {
        return;
    }

    /* Remix toggle groups: same order and filtering as PortMenu::AddMenuRemix. */
    for (int group = 0; group < remix_toggles::GroupCount; group++) {
        PageDef page;
        page.name = remix_toggles::GroupName(static_cast<remix_toggles::Group>(group));

        if (group == remix_toggles::Remix) {
            AddHeader(page, "Profiles");
            for (int profile = 0; profile < REMIX_TOGGLE_PROFILE_COUNT; profile++) {
                AddButton(page, std::string("Load ") + kProfileNames[profile] + " profile",
                          ACT_LOAD_PROFILE, static_cast<uint32_t>(profile));
            }
        }
        AddHeader(page, page.name);

        for (const auto &toggle : toggles) {
            if ((toggle.group != static_cast<remix_toggles::Group>(group)) || IsToggleWithoutPortEffect(toggle)) {
                continue;
            }
            for (const auto &row : remix_toggles::ToggleAllRows()) {
                if (!row.followers.empty() && (row.followers.front() == toggle.entryAddr)) {
                    AddButton(page, ToggleAllLabel(row), ACT_TOGGLE_ALL, row.titleAddr);
                }
            }
            if (IsProfileLoaderRow(toggle)) {
                for (size_t i = 0; i < toggle.strings.size(); i++) {
                    const int profile = toggle.min + static_cast<int>(i);
                    AddButton(page, "Load " + toggle.strings[i] + " " +
                                       ProfileKind(static_cast<remix_toggles::Group>(group)) + " profile",
                              ACT_LOAD_SUB_PROFILE, toggle.entryAddr, profile);
                }
                continue;
            }
            const int kind = toggle.isBool ? PORT_MENU_ROW_BOOL
                                           : (!toggle.strings.empty() ? PORT_MENU_ROW_COMBO : PORT_MENU_ROW_SLIDER);
            AddAdjustable(page, kind, toggle.title, ACT_TOGGLE, toggle.entryAddr);
        }
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Other Screens";
        AddHeader(page, "Other Screens");
        AddText(page, "Leaves current screen for the chosen one.");
        AddText(page, "Use from a menu, not in the middle of a match.");
        AddButton(page, "Debug", ACT_OTHER_SCREEN, 0);
        AddButton(page, "View Intro", ACT_OTHER_SCREEN, 1);
        AddButton(page, "View How to Play", ACT_OTHER_SCREEN, 2);
        AddButton(page, "View Credits", ACT_OTHER_SCREEN, 3);
        AddHeader(page, "Gallery");
        AddAdjustable(page, PORT_MENU_ROW_COMBO, "First picture", ACT_GALLERY_PAGE, 0);
        AddButton(page, "View Gallery", ACT_OTHER_SCREEN, 4);
        sPages.push_back(std::move(page));
    }

    for (int port = 0; port < REMIX_PANEL_PORTS; port++) {
        PageDef page;
        page.name = "Player Panel P" + std::to_string(port + 1);
        AddHeader(page, page.name);
        AddButton(page, "Reset every port to the defaults", ACT_PANEL_RESET);
        for (const auto &option : remix_panel::All()) {
            const int kind = !option.strings.empty() ? PORT_MENU_ROW_COMBO : PORT_MENU_ROW_SLIDER;
            AddAdjustable(page, kind, option.title, ACT_PANEL,
                          static_cast<uint32_t>(option.id), port);
        }
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Player Tags";
        AddHeader(page, "Player Tags");
        AddText(page, "Names of the 20 custom player tags.");
        AddText(page, "Tap a tag to edit its name.");
        for (int tag = 1; tag <= REMIX_PANEL_TAG_COUNT; tag++) {
            AddInput(page, "Tag " + std::to_string(tag), ACT_PANEL_TAG, static_cast<uint32_t>(tag));
        }
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Modes";
        AddHeader(page, "Smashketball");
        AddAdjustable(page, PORT_MENU_ROW_COMBO, "Smashketball type", ACT_SMASHKETBALL);
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Tag Team";
        AddHeader(page, "Tag Team queue");
        const auto cvars = remix_modes_tagteam_cvars();
        for (size_t i = 0; i < cvars.size(); i++) {
            const int port = static_cast<int>(i) / (REMIX_MODES_TAGTEAM_SLOTS - 1);
            const int slot = static_cast<int>(i) % (REMIX_MODES_TAGTEAM_SLOTS - 1) + 1;
            AddAdjustable(page, PORT_MENU_ROW_COMBO,
                          "P" + std::to_string(port + 1) + " fighter " + std::to_string(slot + 1),
                          ACT_TAGTEAM, static_cast<uint32_t>(port), slot);
        }
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Training";
        AddHeader(page, "Training custom menu");
        AddButton(page, "Reset the Training options", ACT_TRAINING_RESET);
        for (const auto &option : remix_training::All()) {
            const int kind = !option.strings.empty() ? PORT_MENU_ROW_COMBO : PORT_MENU_ROW_SLIDER;
            AddAdjustable(page, kind, option.title, ACT_TRAINING, static_cast<uint32_t>(option.id));
        }
        sTrainingPage = static_cast<int>(sPages.size());
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "3DS Settings";
        AddHeader(page, "Match");
        AddButton(page, "Reset the match", ACT_MATCH_RESET);
        AddButton(page, "Cheat: KO everyone", ACT_KO_ALL);
        AddHeader(page, "Controls");
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Tap Jump", ACT_TAP_JUMP);
        AddAdjustable(page, PORT_MENU_ROW_COMBO, "C-Stick", ACT_CSTICK);
        AddHeader(page, "Display");
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Widescreen View", ACT_WIDESCREEN);
        AddHeader(page, "1P Game");
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "1P Game Co-op", ACT_CLASSIC_COOP);
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Co-op Friendly Fire", ACT_COOP_FF);
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "P1 is CPU", ACT_P1_CPU);
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Keep High Scores On", ACT_KEEP_SCORES);
        AddHeader(page, "Updates");
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Look for updates", ACT_UPDATE_AUTO);
        AddAdjustable(page, PORT_MENU_ROW_BOOL, "Look at next start", ACT_UPDATE_NOW);
        AddText(page, "Options are saved to the SD card.");
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Audio";
        AddHeader(page, "Volume Levels");
        for (int i = 0; i < 4; i++) {
            AddAdjustable(page, PORT_MENU_ROW_SLIDER, kAudioNames[i], ACT_AUDIO, static_cast<uint32_t>(i));
        }
        AddText(page, "Volume changes apply immediately.");
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Credits and AI";
        const auto section = [&page](const char *title, std::initializer_list<const char *> lines) {
            AddHeader(page, title);
            for (const char *line : lines) AddText(page, line);
        };
        section("AI disclaimer", {
            "Much of this port and its extra content was",
            "made with the help of AI, Claude by Anthropic.",
            "That means code, moves and animations.",
            "Expect mistakes. The people below made the",
            "work it is built on. They did not make or",
            "approve this version.",
        });
        section("Free fan project", {
            "Not made, licensed or endorsed by Nintendo,",
            "HAL Laboratory or any other company or team",
            "named here. Never for sale.",
        });
        section("Super Smash Bros.", { "HAL Laboratory, Nintendo" });
        section("Smash Remix", { "The Smash Remix team: JSsixtyfour, FraySSB,", "jtl3d, jordanbarkley, pring-les and others" });
        section("Smash Remix +EXTRA", { "joaorb64 and contributors.", "Young Zelda and Cloud come from here." });
        section("Decompilation", { "VetriTheRetri and ssb-decomp-re contributors" });
        section("PC port and Remix port", { "BattleShip: JRickey and contributors", "BattleShip Remix: lucasliet and contributors" });
        section("Nintendo 3DS port", {
            "2gifts: smash64-3ds, the base of this port",
            "SM64 3DS graphics: Emill, MaikelChan, mkst",
            "devkitPro, libctru, citro3d, Azahar emulator",
            "libultraship, Torch: Harbour Masters, Kenix3",
        });
        section("Brian", { "Fighter: adv1100", "Quest 64: Imagineer" });
        section("Shantae", { "Made from a fan's Melee mod and a fan's", "N64-style model. No names in their files.", "Shantae: WayForward" });
        section("Pichu", { "Fan-made Smash Remix character pack" });
        section("Tifa and Cloud", { "Final Fantasy VII, voices, models: Square Enix" });
        section("Gex and Channel Surfing", { "Gex 3: Crystal Dynamics" });
        section("IKEA stage", { "Photo: Kgbo, Wikimedia Commons, CC BY-SA 4.0", "IKEA: Inter IKEA Systems. Not involved here" });
        section("KMART stage", { "Photo: Quintin Soloviev, Wikimedia", "Commons, CC BY 4.0", "Kmart is its owner's. Not involved here" });
        section("Gilbert", { "Idea, voice and skins: Gilbert himself", "Minecraft-style figure: Mojang" });
        section("Direction and testing", {
            "Lead prompter/Ideas Person: Izzi/KennyHeidi",
            "Tester/Redditor: Justinbug",
            "Funder of project: LinkTheQuagMaster",
        });
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        page.name = "Fidget Spinner";
        AddHeader(page, "Fidget Spinner");
        AddButton(page, "Open the spinner", ACT_SPINNER);
        AddText(page, "Flick it with the stylus or a finger.");
        AddText(page, "Flick again to make it faster.");
        AddText(page, "Hold still on it to brake.");
        AddText(page, "BACK on the touch screen puts it away.");
        AddButton(page, "Reset the spin count", ACT_SPINNER_RESET);
        sPages.push_back(std::move(page));
    }

    {
        PageDef page;
        FillAbout(page);
        sPages.push_back(std::move(page));
    }

    sBuilt = true;
}

void EnsureBuilt() {
    if (!sBuilt) {
        BuildPages();
    }
}

int IntClamp(int value, int lo, int hi) {
    return std::max(lo, std::min(hi, value));
}

int Wrap(int value, int lo, int hi) {
    if (hi < lo) return lo;
    const int span = hi - lo + 1;
    int v = (value - lo) % span;
    if (v < 0) v += span;
    return lo + v;
}

int SliderStep(int min, int max, int delta) {
    if (delta > 1 || delta < -1) return 1;
    const int span = max - min;
    if (span <= 0) return 1;
    return std::max(1, (span + 39) / 40);
}

int TagTeamMaxChoice() {
    const auto fighters = remix_modes_tagteam_fighters();
    int max_choice = 0;
    for (const auto &entry : fighters) {
        max_choice = std::max(max_choice, entry.first);
    }
    return max_choice;
}

const char *TagTeamChoiceName(int choice) {
    const auto fighters = remix_modes_tagteam_fighters();
    const auto it = fighters.find(choice);
    return (it != fighters.end()) ? it->second : "Random";
}

void CopyText(char *dst, const char *src) {
    if (!dst) return;
    if (!src) src = "";
    std::strncpy(dst, src, PORT_MENU_TEXT_MAX - 1);
    dst[PORT_MENU_TEXT_MAX - 1] = 0;
}

void CopyText(char *dst, const std::string &src) {
    CopyText(dst, src.c_str());
}

void FillAudio(int index, PortMenuRowInfo *info) {
    if (index < 0 || index >= 4) index = 0;
    float value = CVarGetFloat(kAudioCVars[index], 1.0f);
    int percent = static_cast<int>(value * 100.0f + (value >= 0.0f ? 0.5f : -0.5f));
    percent = IntClamp(percent, 0, 100);
    info->min = 0;
    info->max = 100;
    info->current = percent;
    std::snprintf(info->value, sizeof(info->value), "%d%%", percent);
}

void FillRow(int page, int row, PortMenuRowInfo *info) {
    const RowDef &def = sPages[page].rows[row];
    std::memset(info, 0, sizeof(*info));
    info->kind = def.kind;
    CopyText(info->title, def.title);

    switch (def.action) {
        case ACT_TOGGLE: {
            const remix_toggles::Toggle *toggle = remix_toggles::Find(def.a);
            if (!toggle) break;
            const int value = remix_toggle_get(def.a);
            info->min = toggle->min;
            info->max = toggle->max;
            info->current = value;
            if (toggle->isBool) {
                info->min = 0;
                info->max = 1;
                CopyText(info->value, value ? "On" : "Off");
            } else if (!toggle->strings.empty()) {
                const int index = value - toggle->min;
                if (index >= 0 && index < static_cast<int>(toggle->strings.size())) {
                    CopyText(info->value, toggle->strings[index]);
                } else {
                    std::snprintf(info->value, sizeof(info->value), "%d", value);
                }
            } else {
                std::snprintf(info->value, sizeof(info->value), "%d", value);
            }
            break;
        }
        case ACT_GALLERY_PAGE: {
            const int value = IntClamp(CVarGetInteger("gRemix.GalleryPage", 0), 0, 39);
            info->min = 0;
            info->max = 39;
            info->current = value;
            CopyText(info->value, kGalleryPageNames[value]);
            break;
        }
        case ACT_PANEL: {
            const int option = static_cast<int>(def.a);
            const int port = def.b;
            const remix_panel::Option *entry = FindPanelOption(option);
            if (!entry) break;
            const int value = remix_panel_get(option, port);
            info->min = entry->min;
            info->max = entry->max;
            info->current = value;
            const char *name = remix_panel_value_name(option, value);
            if (name) CopyText(info->value, name);
            else std::snprintf(info->value, sizeof(info->value), "%d", value);
            break;
        }
        case ACT_PANEL_TAG: {
            const char *name = remix_panel_tag_name(static_cast<int>(def.a));
            CopyText(info->value, (name && *name) ? name : "empty");
            break;
        }
        case ACT_SMASHKETBALL: {
            const int value = remix_modes_smashketball_type();
            info->min = 0;
            info->max = 1;
            info->current = value;
            CopyText(info->value, value ? "Soccer" : "Basketball");
            break;
        }
        case ACT_TAGTEAM: {
            const auto cvars = remix_modes_tagteam_cvars();
            const size_t index = static_cast<size_t>(def.a) * (REMIX_MODES_TAGTEAM_SLOTS - 1) +
                                 static_cast<size_t>(def.b - 1);
            const int max_choice = TagTeamMaxChoice();
            const int value = Wrap(CVarGetInteger(index < cvars.size() ? cvars[index].c_str() : "", 0), 0, max_choice);
            info->min = 0;
            info->max = max_choice;
            info->current = value;
            CopyText(info->value, TagTeamChoiceName(value));
            break;
        }
        case ACT_TRAINING: {
            const int option = static_cast<int>(def.a);
            const remix_training::Option *entry = FindTrainingOption(option);
            if (!entry) break;
            const int value = remix_training_get(option);
            info->min = entry->min;
            info->max = entry->max;
            info->current = value;
            if (!entry->strings.empty()) {
                const int index = value - entry->min;
                if (index >= 0 && index < static_cast<int>(entry->strings.size())) {
                    CopyText(info->value, entry->strings[index]);
                } else {
                    std::snprintf(info->value, sizeof(info->value), "%d", value);
                }
            } else {
                std::snprintf(info->value, sizeof(info->value), "%d", value);
            }
            break;
        }
        case ACT_AUDIO:
            FillAudio(static_cast<int>(def.a), info);
            break;
        case ACT_TAP_JUMP:
            info->min = 0;
            info->max = 1;
            info->current = native_tap_jump_disabled ? 0 : 1;
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        case ACT_CSTICK:
            info->min = 0;
            info->max = CSTICK_MODE_COUNT - 1;
            info->current = static_cast<int>(native_cstick_mode);
            CopyText(info->value, native_cstick_mode == CSTICK_MODE_JUMP ? "Jump"
                                  : native_cstick_mode == CSTICK_MODE_TILT ? "Tilt" : "Smash");
            break;
        case ACT_WIDESCREEN:
            info->min = 0;
            info->max = 1;
            info->current = native_widescreen ? 1 : 0;
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        case ACT_CLASSIC_COOP:
            info->min = 0;
            info->max = 1;
            info->current = CVarGetInteger(ssb64::enhancements::ClassicCoopCVarName(),
                                           ssb64::enhancements::ClassicCoopDefault() ? 1 : 0);
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        case ACT_COOP_FF:
            info->min = 0;
            info->max = 1;
            info->current = CVarGetInteger(ssb64::enhancements::ClassicCoopFriendlyFireCVarName(), 0);
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        case ACT_UPDATE_AUTO:
        case ACT_UPDATE_NOW:
            info->min = 0;
            info->max = 1;
            info->current = (def.action == ACT_UPDATE_AUTO) ? updateIsAutomatic() : updateIsAsked();
            CopyText(info->value, (def.action == ACT_UPDATE_AUTO) ? (info->current ? "Daily" : "Off") : (info->current ? "Yes" : "No"));
            break;
        case ACT_WHATS_NEW:
            info->min = 0;
            info->max = REMIX_WHATS_NEW_COUNT - 1;
            info->current = sWhatsNew;
            CopyText(info->value, kRemixWhatsNew[sWhatsNew].version);
            break;
        case ACT_KEEP_SCORES:
            info->min = 0;
            info->max = 1;
            info->current = CVarGetInteger(ssb64::enhancements::KeepHighScoresCVarName(), 0);
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        case ACT_P1_CPU:
            info->min = 0;
            info->max = 1;
            info->current = CVarGetInteger(ssb64::enhancements::P1IsCpuCVarName(), 0);
            CopyText(info->value, info->current ? "On" : "Off");
            break;
        default:
            break;
    }
}

void AdjustRow(int page, int row, int raw) {
    const int delta = raw > 0 ? 1 : -1;
    const RowDef &def = sPages[page].rows[row];
    switch (def.action) {
        case ACT_TOGGLE: {
            PortMenuRowInfo info;
            FillRow(page, row, &info);
            const remix_toggles::Toggle *toggle = remix_toggles::Find(def.a);
            if (!toggle) return;
            int value;
            if (toggle->isBool) {
                value = info.current ? 0 : 1;
            } else if (!toggle->strings.empty()) {
                value = Wrap(info.current + delta, info.min, info.max);
            } else {
                value = IntClamp(info.current + delta * SliderStep(info.min, info.max, raw), info.min, info.max);
            }
            remix_toggle_set(def.a, value);
            remix_toggle_action_apply(def.a);
            break;
        }
        case ACT_GALLERY_PAGE: {
            const int value = IntClamp(CVarGetInteger("gRemix.GalleryPage", 0), 0, 39);
            remix_cvar_set_saved("gRemix.GalleryPage", Wrap(value + delta, 0, 39));
            break;
        }
        case ACT_PANEL: {
            const int option = static_cast<int>(def.a);
            const int port = def.b;
            const remix_panel::Option *entry = FindPanelOption(option);
            if (!entry) return;
            const int value = remix_panel_get(option, port);
            int next;
            if (!entry->strings.empty()) next = Wrap(value + delta, entry->min, entry->max);
            else next = IntClamp(value + delta * SliderStep(entry->min, entry->max, raw), entry->min, entry->max);
            remix_panel_set(option, port, next);
            break;
        }
        case ACT_SMASHKETBALL:
            remix_modes_smashketball_set_type(remix_modes_smashketball_type() ? 0 : 1);
            break;
        case ACT_TAGTEAM: {
            const auto cvars = remix_modes_tagteam_cvars();
            const size_t index = static_cast<size_t>(def.a) * (REMIX_MODES_TAGTEAM_SLOTS - 1) +
                                 static_cast<size_t>(def.b - 1);
            if (index >= cvars.size()) return;
            const int max_choice = TagTeamMaxChoice();
            const int value = Wrap(CVarGetInteger(cvars[index].c_str(), 0), 0, max_choice);
            remix_cvar_set_saved(cvars[index].c_str(), Wrap(value + delta, 0, max_choice));
            break;
        }
        case ACT_TRAINING: {
            const int option = static_cast<int>(def.a);
            const remix_training::Option *entry = FindTrainingOption(option);
            if (!entry) return;
            const int value = remix_training_get(option);
            int next;
            if (!entry->strings.empty()) next = Wrap(value + delta, entry->min, entry->max);
            else next = IntClamp(value + delta * SliderStep(entry->min, entry->max, raw), entry->min, entry->max);
            remix_training_set(option, next);
            break;
        }
        case ACT_AUDIO: {
            const int index = static_cast<int>(def.a);
            if (index < 0 || index >= 4) return;
            float value = CVarGetFloat(kAudioCVars[index], 1.0f);
            int percent = static_cast<int>(value * 100.0f + 0.5f);
            percent = IntClamp(percent + delta * ((raw > 1 || raw < -1) ? 1 : 5), 0, 100);
            CVarSetFloat(kAudioCVars[index], static_cast<float>(percent) / 100.0f);
            break;
        }
        case ACT_TAP_JUMP:
            nativeControlsToggle(CONTROLS_TAP_JUMP);
            break;
        case ACT_CSTICK:
            nativeControlsToggle(delta < 0 ? CONTROLS_CSTICK_PREV : CONTROLS_CSTICK_NEXT);
            break;
        case ACT_WIDESCREEN:
            nativeDisplayToggle();
            break;
        case ACT_CLASSIC_COOP: {
            PortMenuRowInfo info;
            FillRow(page, row, &info);
            remix_cvar_set_saved(ssb64::enhancements::ClassicCoopCVarName(), info.current ? 0 : 1);
            port_classic_coop_latch();
            break;
        }
        case ACT_COOP_FF: {
            PortMenuRowInfo info;
            FillRow(page, row, &info);
            remix_cvar_set_saved(ssb64::enhancements::ClassicCoopFriendlyFireCVarName(), info.current ? 0 : 1);
            break;
        }
        case ACT_UPDATE_AUTO:
            updateSetAutomatic(!updateIsAutomatic());
            break;
        case ACT_UPDATE_NOW:
            updateAsk(!updateIsAsked());
            break;
        case ACT_WHATS_NEW:
            sWhatsNew = Wrap(sWhatsNew + delta, 0, REMIX_WHATS_NEW_COUNT - 1);
            FillAbout(sPages[page]);
            break;
        case ACT_KEEP_SCORES: {
            PortMenuRowInfo info;
            FillRow(page, row, &info);
            remix_cvar_set_saved(ssb64::enhancements::KeepHighScoresCVarName(), info.current ? 0 : 1);
            break;
        }
        case ACT_P1_CPU: {
            PortMenuRowInfo info;
            FillRow(page, row, &info);
            remix_cvar_set_saved(ssb64::enhancements::P1IsCpuCVarName(), info.current ? 0 : 1);
            break;
        }
        default:
            break;
    }
}

} // namespace

extern "C" int portMenuPageCount(void) {
    EnsureBuilt();
    return static_cast<int>(sPages.size());
}

extern "C" const char *portMenuPageName(int page) {
    EnsureBuilt();
    if (page < 0 || page >= static_cast<int>(sPages.size())) {
        return "";
    }
    return sPages[page].name.c_str();
}

extern "C" int portMenuRowCount(int page) {
    EnsureBuilt();
    if (page < 0 || page >= static_cast<int>(sPages.size())) {
        return 0;
    }
    return static_cast<int>(sPages[page].rows.size());
}

extern "C" int portMenuRowInfo(int page, int row, PortMenuRowInfo *info) {
    EnsureBuilt();
    if (!info || page < 0 || page >= static_cast<int>(sPages.size()) ||
        row < 0 || row >= static_cast<int>(sPages[page].rows.size())) {
        return 0;
    }
    FillRow(page, row, info);
    return 1;
}

extern "C" void portMenuRowAdjust(int page, int row, int delta) {
    EnsureBuilt();
    if (!delta || page < 0 || page >= static_cast<int>(sPages.size()) ||
        row < 0 || row >= static_cast<int>(sPages[page].rows.size())) {
        return;
    }
    AdjustRow(page, row, delta);
}

extern "C" int portMenuRowActivate(int page, int row) {
    EnsureBuilt();
    if (page < 0 || page >= static_cast<int>(sPages.size()) ||
        row < 0 || row >= static_cast<int>(sPages[page].rows.size())) {
        return 0;
    }
    const RowDef &def = sPages[page].rows[row];
    switch (def.action) {
        case ACT_TOGGLE_ALL:
            remix_toggle_action_toggle_all(def.a);
            return 0;
        case ACT_LOAD_SUB_PROFILE:
            remix_toggle_action_load_sub_profile(def.a, def.b);
            return 0;
        case ACT_LOAD_PROFILE:
            remix_toggles_load_profile(static_cast<int>(def.a));
            return 0;
        case ACT_OTHER_SCREEN:
            scRemixScreensOpen(static_cast<int32_t>(def.a),
                               (def.a == 4) ? IntClamp(CVarGetInteger("gRemix.GalleryPage", 0), 0, 39) : 0);
            return 1;
        case ACT_MATCH_RESET:
            return gmRemixMatchResetRequest() ? 1 : 0;
        case ACT_KO_ALL:
            return gmRemixMatchKoAllRequest() ? 1 : 0;
        case ACT_SPINNER:
            nativeBottomSpinnerOpen();
            return 1;
        case ACT_SPINNER_RESET:
            nativeSpinnerReset();
            return 0;
        case ACT_PANEL_RESET:
            remix_panel_reset();
            return 0;
        case ACT_PANEL_TAG: {
            const int tag = static_cast<int>(def.a);
            char initial[PORT_MENU_TEXT_MAX] = { 0 };
            const char *current_tag = remix_panel_tag_name(tag);
            if (current_tag) std::strncpy(initial, current_tag, sizeof(initial) - 1);
            char edited[PORT_MENU_TEXT_MAX] = { 0 };
            if (nativePortMenuTextInput(edited, sizeof(edited), initial)) {
                CVarSetString(remix_panel::TagNameCVarName(tag).c_str(), edited);
            }
            return 0;
        }
        case ACT_TRAINING_RESET:
            remix_training_reset();
            return 0;
        case ACT_TAP_JUMP:
            nativeControlsToggle(CONTROLS_TAP_JUMP);
            return 0;
        case ACT_CSTICK:
            nativeControlsToggle(CONTROLS_CSTICK_NEXT);
            return 0;
        case ACT_WIDESCREEN:
            nativeDisplayToggle();
            return 0;
        default:
            return 0;
    }
}

extern "C" void portMenuClose(void) {
    remix_toggle_action_menu_closed();
    portMenuSaveOptions();
}

extern "C" int portMenuTrainingPage(void) {
    EnsureBuilt();
    return sTrainingPage;
}

extern "C" const char *portMenuRowTip(int page, int row) {
    static std::string tip;
    EnsureBuilt();
    tip.clear();
    if (page < 0 || page >= static_cast<int>(sPages.size()) ||
        row < 0 || row >= static_cast<int>(sPages[page].rows.size())) {
        return tip.c_str();
    }
    const RowDef &def = sPages[page].rows[row];
    switch (def.action) {
        case ACT_TOGGLE:
            if (const remix_toggles::Toggle *toggle = remix_toggles::Find(def.a)) {
                if (const char *text = remix_toggle_tip(*toggle)) tip = text;
            }
            break;
        case ACT_LOAD_PROFILE: tip = "Sets every Remix setting to this profile's defaults."; break;
        case ACT_LOAD_SUB_PROFILE: tip = "Sets the toggles below to the defaults of this profile."; break;
        case ACT_TOGGLE_ALL: tip = "Sets every toggle below to the opposite of the first one."; break;
        case ACT_OTHER_SCREEN: {
            static const char *const tips[] = {
                "Opens the debug menu.", "Plays the opening movie.", "Plays the How to Play demonstration.",
                "Rolls the credits for player 1.", "Opens the Gallery. B leaves it for the Options screen.",
            };
            if (def.a < 5) tip = tips[def.a];
            break;
        }
        case ACT_GALLERY_PAGE: tip = "Picture the Gallery opens on."; break;
        case ACT_PANEL_RESET: tip = "Sets the Remix CSS panel options of the four ports to their defaults."; break;
        case ACT_PANEL_TAG: tip = "A port shows its name when its Player Tag option is set to that tag."; break;
        case ACT_SMASHKETBALL: tip = "Basketball plays on the Smashketball stage, Soccer on the Soccer stage."; break;
        case ACT_TRAINING_RESET: tip = "Sets the Remix Training options to their defaults."; break;
        case ACT_CLASSIC_COOP:
            tip = "1P Game opens VS character select so a second player or a CPU ally can join the run.";
            break;
        case ACT_COOP_FF:
            tip = "Lets the two 1P Game Co-op players hit each other. Applies from the next stage.";
            break;
        case ACT_MATCH_RESET: tip = "Starts the running match or stage again, for when it got stuck."; break;
        case ACT_KO_ALL: tip = "Every fighter on screen loses one stock at once, in any mode. The run sets no high score then."; break;
        case ACT_UPDATE_AUTO: tip = "Asks this project's page once a day, before the game starts and only with Wi-Fi. Nothing installs by itself."; break;
        case ACT_UPDATE_NOW: tip = "Closes nothing now: the next start of the game looks for a new version."; break;
        case ACT_SPINNER: tip = "Opens the spinner. The match goes on and the buttons still play it."; break;
        case ACT_SPINNER_RESET: tip = "Sets every spin count and the fastest speed back to 0."; break;
        case ACT_WHATS_NEW: tip = "Left and right: the changes of the other versions. Up and down: move the text."; break;
        case ACT_KEEP_SCORES: tip = "1P records are saved even with options that show High Scores Disabled."; break;
        case ACT_P1_CPU:
            tip = "Player 1 starts as a CPU in VS, Classic, Training, and Bonus.";
            break;
        default: break;
    }
    for (char &c : tip) if (c == '\n' || c == '\r') c = ' ';
    return tip.c_str();
}
