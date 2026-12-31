#include "port_frame_profile.h"
int gPortFrameProfileEnabled = 0;
extern "C" void port_frame_profile_init(void) {}
extern "C" uint64_t port_frame_profile_now_ns(void) { return 0; }
extern "C" void port_frame_profile_add(PortProfileCategory, uint64_t) {}
extern "C" void port_frame_profile_take(char *buf, unsigned long size) { if (size) buf[0] = 0; }
