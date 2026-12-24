#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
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

// Keep libcrypto off the startup path of commands that never hash data.
// Resolve the ABI selected by the build headers once, retaining the handle
// for the process lifetime. Never use a partially resolved API.
static struct {
    __typeof__(&EVP_MD_CTX_new) EVP_MD_CTX_new;
    __typeof__(&EVP_MD_CTX_free) EVP_MD_CTX_free;
    __typeof__(&EVP_sha256) EVP_sha256;
    __typeof__(&EVP_md5) EVP_md5;
    __typeof__(&EVP_DigestInit_ex) EVP_DigestInit_ex;
    __typeof__(&EVP_DigestUpdate) EVP_DigestUpdate;
    __typeof__(&EVP_DigestFinal_ex) EVP_DigestFinal_ex;
    __typeof__(&EVP_Digest) EVP_Digest;
    int ready;
} crypto;

#define STRINGIFY_(x) #x
#define STRINGIFY(x) STRINGIFY_(x)
static void load_crypto(void) {
    void *lib = dlopen("libcrypto.so." STRINGIFY(OPENSSL_VERSION_MAJOR), RTLD_NOW | RTLD_LOCAL);
    if (!lib) return;
#define LOAD(name) if (!(crypto.name = dlsym(lib, #name))) return
    LOAD(EVP_MD_CTX_new);
    LOAD(EVP_MD_CTX_free);
    LOAD(EVP_sha256);
    crypto.EVP_md5=dlsym(lib, "EVP_md5"); /* Optional non-security legacy file checksum. */
    LOAD(EVP_DigestInit_ex);
    LOAD(EVP_DigestUpdate);
    LOAD(EVP_DigestFinal_ex);
    LOAD(EVP_Digest);
#undef LOAD
    crypto.ready = 1;
}

static int crypto_ready(void) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    return pthread_once(&once, load_crypto) == 0 && crypto.ready;
}

// Digest the actual loose bundle index without holding a second copy in memory.
int32_t file_sha256(Bytes path, Bytes out, int64_t expected) {
    struct stat status;
    if (stat(path.data, &status) || !S_ISREG(status.st_mode)
        || (expected >= 0 && status.st_size != expected)) return 0;
    if (out.len != 32 || !crypto_ready()) return 0;
    FILE *file = fopen(path.data, "rb");
    if (!file) return 0;
    EVP_MD_CTX *ctx = crypto.EVP_MD_CTX_new();
    int ok = ctx && crypto.EVP_DigestInit_ex(ctx, crypto.EVP_sha256(), NULL);
    unsigned char buffer[64 * 1024];
    size_t count;
    while (ok && (count = fread(buffer, 1, sizeof buffer, file)) != 0) {
        ok = crypto.EVP_DigestUpdate(ctx, buffer, count);
    }
    if (ferror(file)) ok = 0;
    if (fclose(file)) ok = 0;
    unsigned int length = 0;
    ok = ok && crypto.EVP_DigestFinal_ex(ctx, (unsigned char *)out.data, &length) && length == 32;
    crypto.EVP_MD_CTX_free(ctx);
    return ok;
}

static int32_t content_digest(Bytes bytes, Bytes out, const EVP_MD *algorithm, unsigned size) {
    unsigned length = 0;
    return algorithm && out.len == size && crypto.EVP_Digest(bytes.data, bytes.len, (unsigned char *)out.data,
                                      &length, algorithm, NULL) && length == size;
}

int32_t content_sha256(Bytes bytes, Bytes out) {
    return crypto_ready() && content_digest(bytes, out, crypto.EVP_sha256(), 32);
}

int32_t content_md5(Bytes bytes, Bytes out) {
    return crypto_ready() && crypto.EVP_md5 && content_digest(bytes, out, crypto.EVP_md5(), 16);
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

#include <sys/file.h>
// The CLI owns this cache directory lock for one build transaction.
int32_t cache_lock(Bytes path) {
    int fd = open(path.data, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -1;
    if (!flock(fd, LOCK_EX | LOCK_NB)) return fd;
    close(fd);
    return -1;
}

// Do not follow links in an existing build while publishing a repair.
int32_t cache_directory(Bytes path) {
    struct stat s;
    if (mkdir(path.data, 0755) && errno != EEXIST) return 0;
    return !lstat(path.data, &s) && S_ISDIR(s.st_mode);
}

int32_t batch_write(int32_t fd, Bytes body);
int32_t batch_create(Bytes path, Bytes body) {
    int fd = open(path.data, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0666);
    if (fd < 0) return 0;
    int ok = batch_write(fd, body);
    return close(fd) == 0 && ok;
}

// A batch job may call an existing projector that exits on bad source data.
// Fork the single-threaded CLI, not an external interpreter. Only final counters
// cross the pipe; page frames are written directly to the shared output files.
#include <signal.h>
#include <sys/wait.h>
#include <sys/prctl.h>

static int batch_pipe[2];
static sigset_t batch_signals, batch_old_mask;
int32_t batch_spawn(void) {
    if (pipe2(batch_pipe, O_CLOEXEC)) return -1;
    pid_t parent = getpid();
    sigemptyset(&batch_signals);
    sigaddset(&batch_signals,SIGINT); sigaddset(&batch_signals,SIGTERM);
    sigaddset(&batch_signals,SIGHUP); sigaddset(&batch_signals,SIGCHLD);
    if (fflush(NULL) || sigprocmask(SIG_BLOCK,&batch_signals,&batch_old_mask)) {
        close(batch_pipe[0]); close(batch_pipe[1]); return -1;
    }
    pid_t pid = fork();
    if (pid == 0 && (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent)) _exit(1);
    if (pid != 0) close(batch_pipe[1]);
    if (pid <= 0) { close(batch_pipe[0]); sigprocmask(SIG_SETMASK,&batch_old_mask,NULL); }
    return pid;
}
int32_t batch_write(int32_t fd, Bytes body) {
    int64_t done = 0;
    while (done < body.len) {
        ssize_t n = write(fd, body.data + done, body.len - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return 0;
        done += n;
    }
    return 1;
}
typedef struct { int64_t *data; int64_t len; } Counts;
void batch_done(Counts v) {
    _exit(batch_write(batch_pipe[1], (Bytes){(char *)v.data,v.len * sizeof *v.data}) ? 0 : 1);
}
int32_t batch_wait(int32_t pid, Counts values) {
    int status = 0, interrupted = 0; pid_t p;
    // Signals were blocked before fork. Reap only here, so a cancellation
    // cannot hit a reused PID, even if the child never ran its first instruction.
    for (;;) {
        p = waitpid(pid, &status, WNOHANG);
        if (p < 0 && errno == EINTR) continue;
        if (p != 0) break;
        int sig = sigwaitinfo(&batch_signals,NULL);
        if (sig == SIGCHLD || (sig < 0 && errno == EINTR)) continue;
        interrupted = sig > 0 ? sig : SIGTERM;
        kill(pid,SIGKILL);
        do { p = waitpid(pid,&status,0); } while (p < 0 && errno == EINTR);
        break;
    }
    sigprocmask(SIG_SETMASK,&batch_old_mask,NULL);
    if (interrupted) { close(batch_pipe[0]); raise(interrupted); return -interrupted; }
    ssize_t n;
    do { n = read(batch_pipe[0], values.data, values.len * sizeof *values.data); } while (n < 0 && errno == EINTR);
    close(batch_pipe[0]);
    if (p < 0) return -1;
    if (WIFSIGNALED(status) && (WTERMSIG(status) == SIGINT || WTERMSIG(status) == SIGTERM)) return -WTERMSIG(status);
    return WIFEXITED(status) && WEXITSTATUS(status) == 0 && n == (ssize_t)(values.len * sizeof *values.data);
}
int32_t batch_open(Bytes path) {
    return open(path.data, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0666);
}
int64_t batch_position(int32_t fd) { return lseek(fd, 0, SEEK_CUR); }
int32_t batch_rewind(int32_t fd, int64_t size) {
    return ftruncate(fd,size) == 0 && lseek(fd,size,SEEK_SET) == size;
}
int32_t batch_close(int32_t fd) { return close(fd) == 0; }
