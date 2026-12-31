#ifndef UPDATE_3DS_H
#define UPDATE_3DS_H
#ifdef __cplusplus
extern "C" {
#endif
/* Looks for a new version before the game starts. TRUE when the program has to end because the new one is about to run. */
int updateRun(void);
int updateIsAutomatic(void);
void updateSetAutomatic(int on);
/* "Look for updates now": done at the next start, where there is room for it. */
int updateIsAsked(void);
void updateAsk(int on);
#ifdef __cplusplus
}
#endif
#endif
