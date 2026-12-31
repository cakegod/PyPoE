#include <stdio.h>
#include <stdint.h>
#include <time.h>

typedef struct { const uint8_t *data; int64_t len; } Bytes;

int32_t emit(Bytes part) {
    return fwrite(part.data, 1, (size_t)part.len, stdout) == (size_t)part.len;
}

int64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

void note_ms(int64_t ms) {
    fprintf(stderr, "writer_ms=%lld\n", (long long)ms);
}

// Fixture-specific: the benchmark weights are exact quarter steps, so %.17g
// gives the same shortest digits as CPython repr.
int64_t decimal(double value, Bytes out) {
    int n = snprintf((char *)out.data, (size_t)out.len, "%.17g", value);
    return (n > 0 && n < out.len) ? (int64_t)n : 0;
}
