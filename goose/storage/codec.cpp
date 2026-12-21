#include <brotli/decode.h>
#include <cstdint>
#include <cstddef>

struct Bytes { uint8_t *data; int64_t len; };
int Kraken_Decompress(const uint8_t *, size_t, uint8_t *, size_t);

extern "C" int32_t decode_block(Bytes src, Bytes dst, int32_t brotli) {
    // Kraken may write 64 bytes past the decoded length (pyooz 0.0.8).
    if (dst.len <= 64 || !src.len) return 0;
    size_t size = dst.len - 64;
    if (brotli) {
        return BrotliDecoderDecompress(src.len, src.data, &size, dst.data) == BROTLI_DECODER_RESULT_SUCCESS
            && size == static_cast<size_t>(dst.len - 64);
    }
    return Kraken_Decompress(src.data, src.len, dst.data, size) == static_cast<int>(size);
}
