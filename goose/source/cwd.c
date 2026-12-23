#include <stdint.h>
#include <unistd.h>

int64_t source_cwd(char *out, int64_t len) {
    return getcwd(out, (size_t)len) ? (int64_t)__builtin_strlen(out) : -1;
}
