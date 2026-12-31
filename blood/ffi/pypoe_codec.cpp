// C ABI around pyooz's Kraken decoder and Brotli, matching Goose's codec.cpp.
#include <brotli/decode.h>
#include <cstddef>
#include <cstdint>

int Kraken_Decompress(const uint8_t *, size_t, uint8_t *, size_t);

extern "C" int32_t pypoe_decode_block(const uint8_t *src, size_t src_len,
                                      uint8_t *dst, size_t dst_len, int32_t brotli) {
    // Kraken may write 64 bytes past the decoded length (pyooz 0.0.8).
    if (dst_len <= 64 || src_len == 0) return 0;
    size_t size = dst_len - 64;
    if (brotli != 0) {
        return BrotliDecoderDecompress(src_len, src, &size, dst) == BROTLI_DECODER_RESULT_SUCCESS
            && size == dst_len - 64;
    }
    return Kraken_Decompress(src, src_len, dst, size) == static_cast<int>(size);
}
