#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <unistd.h>

typedef struct { char *data; int64_t len; } Bytes;

void dat_close(int32_t fd) { close(fd); }

#include <sys/file.h>
// The CLI owns this cache directory lock for one build transaction.
int32_t cache_lock(Bytes path) {
    int fd = open(path.data, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -1;
    if (!flock(fd, LOCK_EX | LOCK_NB)) return fd;
    close(fd);
    return -1;
}
