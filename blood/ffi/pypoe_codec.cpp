// C ABI around pyooz's Kraken decoder and Brotli.
#include <brotli/decode.h>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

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

// Process-wide cache of data/headers.bin, loaded on first use.
namespace {
std::string g_headers;
bool g_headers_loaded = false;

uint32_t header_u32(const uint8_t *p) {
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8)
        | (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
}

bool load_headers() {
    if (g_headers_loaded) return !g_headers.empty();
    g_headers_loaded = true;
    const char *paths[] = {"data/headers.bin", "blood/data/headers.bin"};
    for (const char *path : paths) {
        FILE *f = std::fopen(path, "rb");
        if (!f) continue;
        std::fseek(f, 0, SEEK_END);
        long n = std::ftell(f);
        std::fseek(f, 0, SEEK_SET);
        if (n > 0) {
            g_headers.resize(static_cast<size_t>(n));
            if (std::fread(&g_headers[0], 1, static_cast<size_t>(n), f) != static_cast<size_t>(n)) {
                g_headers.clear();
            }
        }
        std::fclose(f);
        if (!g_headers.empty()) return true;
    }
    return false;
}
} // namespace

// Return the byte size of header+NUL+virtual, or -1 on bad metadata. Copies
// into out when it fits; callers pass an empty slice first to get the size.
extern "C" int64_t pypoe_headers_read(int64_t header, uint8_t *out, size_t cap) {
    if (header < 8 || !load_headers()) return -1;
    const std::string &blob = g_headers;
    if (blob.size() < 8 || std::memcmp(blob.data(), "HPH1", 4) != 0) return -1;
    uint32_t count = header_u32(reinterpret_cast<const uint8_t *>(blob.data()) + 4);
    if (count > 65536 || (header - 8) % 16 != 0) return -1;
    size_t index = static_cast<size_t>((header - 8) / 16);
    if (index >= count) return -1;
    size_t arena = 8 + 16 * static_cast<size_t>(count);
    if (arena > blob.size()) return -1;
    const uint8_t *entry = reinterpret_cast<const uint8_t *>(blob.data()) + static_cast<size_t>(header);
    uint32_t h_off = header_u32(entry);
    uint32_t h_len = header_u32(entry + 4);
    uint32_t v_off = header_u32(entry + 8);
    uint32_t v_len = header_u32(entry + 12);
    size_t avail = blob.size() - arena;
    if (h_len == 0 || v_len == 0 || h_off > avail || h_len > avail - h_off
        || v_off > avail || v_len > avail - v_off) return -1;
    size_t total = static_cast<size_t>(h_len) + 1 + static_cast<size_t>(v_len);
    if (out != nullptr && cap >= total) {
        std::memcpy(out, blob.data() + arena + h_off, h_len);
        out[h_len] = 0;
        std::memcpy(out + h_len + 1, blob.data() + arena + v_off, v_len);
    }
    return static_cast<int64_t>(total);
}
