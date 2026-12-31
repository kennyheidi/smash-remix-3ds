#pragma once
#include <stdint.h>

/* Compact C-callable view of BattleShip's port menu for the 3DS bottom
 * touch screen. Pages and rows mirror the Remix and 3DS-relevant sections of
 * BattleShip-remix's PortMenu; values read and write the same registries and
 * CVars the desktop menu uses. */
#define PORT_MENU_TEXT_MAX 80

enum PortMenuRowKind {
    PORT_MENU_ROW_TEXT = 0,
    PORT_MENU_ROW_BOOL = 1,
    PORT_MENU_ROW_COMBO = 2,
    PORT_MENU_ROW_SLIDER = 3,
    PORT_MENU_ROW_BUTTON = 4,
    PORT_MENU_ROW_INPUT = 5,
    PORT_MENU_ROW_HEADER = 6,
};

typedef struct PortMenuRowInfo {
    char title[PORT_MENU_TEXT_MAX];
    char value[PORT_MENU_TEXT_MAX];
    int kind;
    int min;
    int max;
    int current;
} PortMenuRowInfo;

#ifdef __cplusplus
extern "C" {
#endif

/* Number of pages; 0 until the Remix toggle registry has been built. */
int portMenuPageCount(void);
const char *portMenuPageName(int page);
int portMenuRowCount(int page);
int portMenuRowInfo(int page, int row, PortMenuRowInfo *info);
/* Step an adjustable row. delta is +1 (right/tap) or -1 (left);
 * +2 or -2 moves a slider by a single unit. */
void portMenuRowAdjust(int page, int row, int delta);
/* Run a button/input row. Returns 1 when the menu should close afterwards. */
int portMenuRowActivate(int page, int row);
/* Restore any audio preview made while the menu was open. */
void portMenuClose(void);
/* Description of a row, or "" when it has none. Valid until the next call. */
const char *portMenuRowTip(int page, int row);
/* Index of the Training page, or -1. */
int portMenuTrainingPage(void);
/* Remix options persist in remix-options.cfg on the SD card. */
void portMenuLoadOptions(const char *dir);
void portMenuSaveOptions(void);

#ifdef __cplusplus
}
#endif
