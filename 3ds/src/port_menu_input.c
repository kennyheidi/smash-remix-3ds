/* 3DS software keyboard bridge used to edit custom player tag names. */
#include <3ds.h>
#include <string.h>

int nativePortMenuTextInput(char *out, unsigned capacity, const char *initial) {
    if (!out || capacity < 2) return 0;
    out[0] = 0;
    SwkbdState swkbd;
    char buffer[64] = { 0 };
    swkbdInit(&swkbd, SWKBD_TYPE_WESTERN, 2, 15);
    swkbdSetHintText(&swkbd, "Player tag");
    swkbdSetInitialText(&swkbd, initial ? initial : "");
    swkbdSetButton(&swkbd, SWKBD_BUTTON_LEFT, "Cancel", false);
    swkbdSetButton(&swkbd, SWKBD_BUTTON_RIGHT, "OK", true);
    const SwkbdButton button = swkbdInputText(&swkbd, buffer, sizeof(buffer));
    if (button != SWKBD_BUTTON_RIGHT) return 0;
    strncpy(out, buffer, capacity - 1);
    out[capacity - 1] = 0;
    return 1;
}
