#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct { char *data; int64_t len; } Bytes;

// Paths are NUL-terminated copies made by the Goose caller.
int32_t destination_state(Bytes path, Bytes source) {
    struct stat dest, src;
    if (lstat(path.data, &dest)) return errno == ENOENT ? 0 : -1;
    if (source.len > 1 && !stat(source.data, &src) && !stat(path.data, &dest)
        && src.st_dev == dest.st_dev && src.st_ino == dest.st_ino) return 2;
    return 1;
}

int32_t stage_folder(Bytes path) { return mkdtemp(path.data) != NULL; }

// Publish only complete drafts. No check-then-rename fallback on unsupported filesystems.
int32_t publish_new(Bytes from, Bytes to) {
    if (!renameat2(AT_FDCWD, from.data, AT_FDCWD, to.data, RENAME_NOREPLACE)) return 0;
    return errno == EEXIST ? 1 : -1;
}

int64_t working_directory(Bytes out) {
    return getcwd(out.data, out.len) ? (int64_t)strlen(out.data) : -1;
}
