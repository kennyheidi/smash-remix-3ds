#pragma once
/* Each installable profile keeps its own save, settings and reports.
 * Smash Remix saves are larger than vanilla Smash 64 saves, so they live in
 * their own folder and leave an existing /3ds/ssb64 install alone. */
#ifndef SSB_DATA_DIR
#define SSB_DATA_DIR "sdmc:/3ds/smashremix"
#endif
extern int native_profile_unlocked;
