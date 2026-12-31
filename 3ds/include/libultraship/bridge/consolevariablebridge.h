#pragma once
// Minimal in-memory console-variable shim for the New 3DS port.
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int32_t CVarGetInteger(const char* name, int32_t defaultValue);
float CVarGetFloat(const char* name, float defaultValue);
const char* CVarGetString(const char* name, const char* defaultValue);
void CVarSetInteger(const char* name, int32_t value);
void CVarSetFloat(const char* name, float value);
void CVarSetString(const char* name, const char* value);
void CVarClear(const char* name);
bool CVarExists(const char* name);
#ifdef __cplusplus
}
#endif
