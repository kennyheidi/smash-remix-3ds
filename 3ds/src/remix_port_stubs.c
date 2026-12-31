/* Platform glue for desktop port helpers referenced by the Remix game code. */
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdarg.h>
#include <3ds.h>

extern void port_log(const char *fmt, ...);

double port_log_uptime_ms(void) {
    static uint64_t start;
    uint64_t now = svcGetSystemTick();
    if (!start) start = now;
    return (double)(now - start) * 1000.0 / (double)SYSCLOCK_ARM11;
}

int port_trace_enabled(void) { return 0; }

void port_trace(const char *fmt, ...) {
    (void)fmt;
}

void port_exit_process(int code) {
    port_log("port_exit_process(%d)\n", code);
    exit(code);
}

void port_input_script_tick(void) {}

int port_input_script_override(int port, unsigned short *button, signed char *stick_x, signed char *stick_y) {
    (void)port; (void)button; (void)stick_x; (void)stick_y;
    return 0;
}

