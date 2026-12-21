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
