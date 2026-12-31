// Real DDS decode and PNG encode through ImageMagick's MagickWand C ABI.
// Loads ImageMagick 7 names first, then the Ubuntu ImageMagick 6 runtime.
// BC1/BC2/BC3/BC7 blocks use the standalone DDS decoder in dds_codec.c;
// other DDS layouts go through MagickWand.
#include <dlfcn.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "dds_codec.h"

typedef void Wand;
enum { CharPixel = 1 };
static void *lib;
static void (*genesis)(void), (*terminus)(void);
static Wand *(*new_wand)(void), *(*destroy)(Wand *);
static int (*set_fmt)(Wand *, const char *), (*set_output)(Wand *, const char *);
static int (*option)(Wand *, const char *, const char *), (*read_blob)(Wand *, const void *, size_t);
static size_t (*width)(Wand *), (*height)(Wand *);
static int (*pixels)(Wand *, ptrdiff_t, ptrdiff_t, size_t, size_t, const char *, int, void *);
static int (*constitute)(Wand *, size_t, size_t, const char *, int, const void *);
static unsigned char *(*blob)(Wand *, size_t *);
static void *(*release)(void *);

static pthread_once_t init = PTHREAD_ONCE_INIT;
static void load_codec(void) {
    const char *names[] = {
        "libMagickWand-7.Q16HDRI.so.10", "libMagickWand-7.Q16HDRI.so",
        "libMagickWand-7.Q16.so.10", "libMagickWand-7.Q16.so",
        "libMagickWand-7.Q8.so.10", "libMagickWand-7.Q8.so",
        "libMagickWand-6.Q16HDRI.so.7", "libMagickWand-6.Q16HDRI.so",
        "libMagickWand-6.Q16.so.7", "libMagickWand-6.Q16.so.6", "libMagickWand-6.Q16.so",
        "libMagickWand-6.Q8.so.7", "libMagickWand-6.Q8.so",
        NULL
    };
    for (int i = 0; names[i] && !lib; i++) lib = dlopen(names[i], RTLD_NOW | RTLD_LOCAL);
    if (!lib) return;
#define LOAD(f, n) if (!(f = dlsym(lib, n))) { dlclose(lib); lib = NULL; return; }
    LOAD(genesis, "MagickWandGenesis"); LOAD(terminus, "MagickWandTerminus");
    LOAD(new_wand, "NewMagickWand"); LOAD(destroy, "DestroyMagickWand");
    LOAD(set_fmt, "MagickSetFormat"); LOAD(set_output, "MagickSetImageFormat");
    LOAD(option, "MagickSetOption"); LOAD(read_blob, "MagickReadImageBlob");
    LOAD(width, "MagickGetImageWidth"); LOAD(height, "MagickGetImageHeight");
    LOAD(pixels, "MagickExportImagePixels"); LOAD(constitute, "MagickConstituteImage");
    LOAD(blob, "MagickGetImageBlob"); LOAD(release, "MagickRelinquishMemory");
#undef LOAD
    genesis();
    atexit(terminus);
}

static int codec(void) { pthread_once(&init, load_codec); return lib != NULL; }

// Returns -1 for a missing library, 0 for an invalid/unsupported texture.
int32_t pypoe_unpack_texture(const uint8_t *dds, size_t dds_len,
                             int64_t w, int64_t h,
                             uint8_t *out, size_t out_len) {
    if (w <= 0 || h <= 0 || w > 16384 || h > 16384 ||
        (uint64_t)w * (uint64_t)h * 4u != out_len || dds_len < 128) return 0;
    if (pypoe_dds_bcdec(dds, dds_len, w, h, out)) return 1;
    if (!codec()) return -1;
    Wand *m = new_wand();
    int ok = m && set_fmt(m, "DDS") && option(m, "dds:skip-mipmaps", "true")
        && read_blob(m, dds, dds_len) && width(m) == (size_t)w && height(m) == (size_t)h
        && pixels(m, 0, 0, (size_t)w, (size_t)h, "RGBA", CharPixel, out);
    if (m) destroy(m);
    return ok ? 1 : 0;
}

int32_t pypoe_save_texture_png(const uint8_t *rgba, size_t rgba_len,
                               int64_t w, int64_t h,
                               const char *path, size_t path_len) {
    if (w <= 0 || h <= 0 || w > 16384 || h > 16384 ||
        (uint64_t)w * (uint64_t)h * 4u != rgba_len ||
        path_len < 2 || path[path_len - 1] != 0) return 0;
    if (!codec()) return -1;
    Wand *m = new_wand();
    size_t n = 0;
    int ok = m && constitute(m, (size_t)w, (size_t)h, "RGBA", CharPixel, rgba)
        && set_output(m, "PNG32") && option(m, "png:exclude-chunks", "all");
    unsigned char *encoded = ok ? blob(m, &n) : NULL;
    FILE *f = encoded && n ? fopen(path, "wbx") : NULL;
    ok = f && fwrite(encoded, 1, n, f) == n;
    if (f && fclose(f)) ok = 0;
    if (encoded) release(encoded);
    if (m) destroy(m);
    return ok ? 1 : 0;
}
