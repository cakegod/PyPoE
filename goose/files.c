#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <openssl/evp.h>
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

// Resolve existing profile symlinks before the atomic replacement.
int64_t profile_target(Bytes path, Bytes out) {
    char *resolved = realpath(path.data, NULL);
    if (!resolved) {
        struct stat st;
        return errno == ENOENT && lstat(path.data, &st) && errno == ENOENT ? 0 : -1;
    }
    int64_t n = strlen(resolved);
    if (n <= out.len) memcpy(out.data, resolved, n);
    free(resolved);
    return n <= out.len ? n : -1;
}

// Digest the actual loose bundle index without holding a second copy in memory.
int32_t file_sha256(Bytes path, Bytes out, int64_t expected) {
    struct stat status;
    if (stat(path.data, &status) || !S_ISREG(status.st_mode)
        || (expected >= 0 && status.st_size != expected)) return 0;
    if (out.len != 32) return 0;
    FILE *file = fopen(path.data, "rb");
    if (!file) return 0;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    int ok = ctx && EVP_DigestInit_ex(ctx, EVP_sha256(), NULL);
    unsigned char buffer[64 * 1024];
    size_t count;
    while (ok && (count = fread(buffer, 1, sizeof buffer, file)) != 0) {
        ok = EVP_DigestUpdate(ctx, buffer, count);
    }
    if (ferror(file)) ok = 0;
    if (fclose(file)) ok = 0;
    unsigned int length = 0;
    ok = ok && EVP_DigestFinal_ex(ctx, (unsigned char *)out.data, &length) && length == 32;
    EVP_MD_CTX_free(ctx);
    return ok;
}

// Hash the exact UTF-8 document before it is indented in an outer report.
int32_t content_sha256(Bytes bytes, Bytes out) {
    unsigned int length = 0;
    return out.len == 32 && EVP_Digest(bytes.data, bytes.len, (unsigned char *)out.data,
                                      &length, EVP_sha256(), NULL) && length == 32;
}

// Keep one descriptor across all DAT windows. A replaced pathname cannot mix
// two files in one export, and truncation becomes a short read, not SIGBUS.
int32_t dat_open(Bytes path) {
    return open(path.data, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
}

int64_t dat_size(int32_t fd) {
    struct stat s;
    return fstat(fd, &s) || !S_ISREG(s.st_mode) ? -1 : s.st_size;
}

int32_t dat_read(int32_t fd, int64_t at, Bytes out) {
    int64_t done = 0;
    while (done < out.len) {
        ssize_t n = pread(fd, out.data + done, out.len - done, at + done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return 0;
        done += n;
    }
    return 1;
}

void dat_close(int32_t fd) { close(fd); }
