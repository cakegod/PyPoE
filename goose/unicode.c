// ICU (Unicode License): full case folding, then optional canonical decomposition.
// Goose owns the output slice. Never truncate an unexpectedly large expansion.
#include <unicode/ustring.h>
#include <unicode/unorm2.h>
#include <unicode/uchar.h>

typedef struct { int32_t *data; int64_t len; } Points;

int64_t fold_point(int32_t cp, int32_t mode, Points out) {
    UChar src[2], folded[16], decomposed[64];
    int32_t n = 0;
    U16_APPEND_UNSAFE(src, n, cp);
    UErrorCode err = U_ZERO_ERROR;
    n = u_strFoldCase(folded, 16, src, n, U_FOLD_CASE_DEFAULT, &err);
    if (U_FAILURE(err)) return -1;
    const UChar *s = folded;
    if (mode) {
        const UNormalizer2 *nfd = unorm2_getNFDInstance(&err);
        if (U_FAILURE(err)) return -1;
        n = unorm2_normalize(nfd, folded, n, decomposed, 64, &err);
        if (U_FAILURE(err)) return -1;
        s = decomposed;
    }
    int64_t count = 0;
    for (int32_t i = 0; i < n;) {
        UChar32 c;
        U16_NEXT(s, i, n, c);
        if (mode && u_getCombiningClass(c)) continue;
        if (mode == 2 && !(U_GET_GC_MASK(c) & (U_GC_L_MASK | U_GC_N_MASK))) continue;
        if (count >= out.len) return -1;
        out.data[count++] = c;
    }
    return count;
}

// Python's local game labels permit two French nonbreaking spaces. Reject
// controls and invisible-only labels before adding disambiguating suffixes.
typedef struct { const uint8_t *data; int64_t len; } Utf8Label;
int32_t local_label(Utf8Label label) {
    const uint8_t *text = label.data;
    const int64_t size = label.len;
    if (size > INT32_MAX) return 0;
    int32_t visible = 0;
    for (int32_t offset = 0; offset < size;) {
        UChar32 c;
        U8_NEXT(text, offset, (int32_t)size, c);
        if (c < 0) return 0;
        if (c == ' ' || c == 0xa0 || c == 0x202f) continue;
        uint32_t mask = U_GET_GC_MASK(c);
        if (mask & (U_GC_C_MASK | U_GC_Z_MASK)) return 0;
        if (!(mask & U_GC_M_MASK)) visible = 1;
    }
    return visible;
}

int32_t valid_utf8_bytes(Utf8Label label) {
    if (label.len > INT32_MAX) return 0;
    for (int32_t i = 0; i < label.len;) {
        UChar32 c;
        U8_NEXT(label.data, i, (int32_t)label.len, c);
        if (c < 0) return 0;
    }
    return 1;
}
