#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/stat.h>

typedef struct { char *data; int64_t len; } Bytes;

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
