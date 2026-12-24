// The optional ImageMagick 7 C ABI owns codec objects and memory. No shell,
// plugin subprocess, Python library, or generated filename reaches this API.
#include <stddef.h>
#include <stdint.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>

typedef struct { uint8_t *data; int64_t len; } Bytes;
typedef void Wand;
enum { CharPixel = 1 };
static void *lib;
static void (*genesis)(void), (*terminus)(void);
static Wand *(*new_wand)(void), *(*destroy)(Wand *);
static int (*set_fmt)(Wand *, const char *), (*set_output)(Wand *, const char *);
static int (*option)(Wand *, const char *, const char *), (*read_blob)(Wand *, const void *, size_t);
static size_t (*width)(Wand *), (*height)(Wand *);
static int (*pixels)(Wand *, ptrdiff_t, ptrdiff_t, size_t, size_t, const char *, int, void *);
static int (*constitute)(Wand *,size_t,size_t,const char *,int,const void *);
static unsigned char *(*blob)(Wand *,size_t *);
static void *(*release)(void *);

static pthread_once_t init = PTHREAD_ONCE_INIT;
static void load_codec(void) {
    const char *names[] = {"libMagickWand-7.Q16HDRI.so.10","libMagickWand-7.Q16HDRI.so",
        "libMagickWand-7.Q16.so.10","libMagickWand-7.Q16.so","libMagickWand-7.Q8.so.10","libMagickWand-7.Q8.so", NULL};
    for (int i=0; names[i] && !lib; i++) lib=dlopen(names[i],RTLD_NOW|RTLD_LOCAL);
    if (!lib) return;
#define LOAD(f,n) if (!(f=dlsym(lib,n))) { dlclose(lib); lib=NULL; return; }
    LOAD(genesis,"MagickWandGenesis"); LOAD(terminus,"MagickWandTerminus");
    LOAD(new_wand,"NewMagickWand"); LOAD(destroy,"DestroyMagickWand");
    LOAD(set_fmt,"MagickSetFormat"); LOAD(set_output,"MagickSetImageFormat");
    LOAD(option,"MagickSetOption"); LOAD(read_blob,"MagickReadImageBlob");
    LOAD(width,"MagickGetImageWidth"); LOAD(height,"MagickGetImageHeight");
    LOAD(pixels,"MagickExportImagePixels"); LOAD(constitute,"MagickConstituteImage");
    LOAD(blob,"MagickGetImageBlob"); LOAD(release,"MagickRelinquishMemory");
#undef LOAD
    genesis(); atexit(terminus);
}

static int codec(void) { pthread_once(&init,load_codec); return lib != NULL; }

// Returns -1 for a missing library, 0 for an invalid/unsupported texture.
int32_t unpack_texture(Bytes dds,int64_t w,int64_t h,Bytes out) {
    if (w<=0 || h<=0 || w>16384 || h>16384 || w*h*4!=out.len || dds.len<128) return 0;
    if (!codec()) return -1;
    Wand *m=new_wand();
    int ok=m && set_fmt(m,"DDS") && option(m,"dds:skip-mipmaps","true")
        && read_blob(m,dds.data,dds.len) && width(m)==(size_t)w && height(m)==(size_t)h
        && pixels(m,0,0,w,h,"RGBA",CharPixel,out.data);
    if (m) destroy(m);
    return ok;
}

int32_t save_texture_png(Bytes rgba,int64_t w,int64_t h,Bytes path) {
    if (w<=0 || h<=0 || w>16384 || h>16384 || w*h*4!=rgba.len || path.len<2 || path.data[path.len-1]) return 0;
    if (!codec()) return -1;
    Wand *m=new_wand(); size_t n=0;
    int ok=m && constitute(m,w,h,"RGBA",CharPixel,rgba.data) && set_output(m,"PNG32")
        && option(m,"png:exclude-chunks","all");
    unsigned char *encoded=ok ? blob(m,&n) : NULL;
    FILE *f=encoded && n ? fopen((const char *)path.data,"wbx") : NULL;
    ok=f && fwrite(encoded,1,n,f)==n;
    if (f && fclose(f)) ok=0;
    if (encoded) release(encoded);
    if (m) destroy(m);
    return ok;
}
