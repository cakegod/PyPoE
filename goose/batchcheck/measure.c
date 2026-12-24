// Goose has clocks and file APIs but no exec/wait4 or no-follow tree cleanup.
#define _GNU_SOURCE
#include <errno.h>
#include <ftw.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

typedef struct { char *data; int64_t len; } Bytes;
typedef struct { int64_t *data; int64_t len; } Numbers;

int32_t release_measure(Bytes packed, Numbers stats) {
    if (packed.len < 2 || packed.data[packed.len-1] || stats.len != 2) return -1;
    size_t count = 0;
    for (int64_t i = 0; i < packed.len; i++) count += packed.data[i] == 0;
    char **argv = calloc(count + 1, sizeof *argv);
    if (!argv) return -1;
    size_t i = 0;
    for (char *p = packed.data; p < packed.data + packed.len; p += strlen(p) + 1) argv[i++] = p;
    pid_t pid = fork();
    if (pid == 0) { execv(argv[0], argv); _exit(127); }
    free(argv);
    if (pid < 0) return -1;
    int status; struct rusage usage; pid_t reaped;
    do { reaped = wait4(pid, &status, 0, &usage); } while (reaped < 0 && errno == EINTR);
    if (reaped < 0) return -1;
    stats.data[0] = (usage.ru_utime.tv_sec + usage.ru_stime.tv_sec)*1000000LL
                  + usage.ru_utime.tv_usec + usage.ru_stime.tv_usec;
#ifdef __APPLE__
    stats.data[1] = usage.ru_maxrss / 1024;
#else
    stats.data[1] = usage.ru_maxrss;
#endif
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
static int clear_one(const char *p, const struct stat *s, int type, struct FTW *f) {
    (void)s; (void)f; return type == FTW_DP ? rmdir(p) : unlink(p);
}
int32_t release_clear_scratch(Bytes path) {
    // Called exclusively for the random directory created by this invocation.
    return nftw(path.data, clear_one, 16, FTW_DEPTH|FTW_PHYS|FTW_MOUNT) == 0;
}
