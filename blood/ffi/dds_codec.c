// Standalone BC1/BC2/BC3/BC7 DDS block decoder.
// Used for DX10 BC formats that Ubuntu's ImageMagick 6 DDS coder ignores.
#include "dds_codec.h"

#include <stdint.h>
#include <string.h>

#define BCDEC_IMPLEMENTATION
#include "bcdec.h"

static unsigned rd_u16(const uint8_t *p) { return (unsigned)p[0] | ((unsigned)p[1] << 8); }
static unsigned rd_u32(const uint8_t *p) {
    return (unsigned)p[0] | ((unsigned)p[1] << 8) | ((unsigned)p[2] << 16) | ((unsigned)p[3] << 24);
}
static int expand5(unsigned v) { return (int)((v << 3) | (v >> 2)); }
static int expand6(unsigned v) { return (int)((v << 2) | (v >> 4)); }

// Pillow-compatible BC1/BC2/BC3 decode: bit-replicated 565 expansion and
// floor integer interpolation, matching the .rgba oracle fixtures.
static void dds_color_tile(const uint8_t *src, int format, uint8_t *tile) {
    const uint8_t *cb = src + ((format == 1) ? 0 : 8);
    unsigned c0 = rd_u16(cb), c1 = rd_u16(cb + 2);
    unsigned idx = rd_u32(cb + 4);
    int col[4][4];
    col[0][0] = expand5((c0 >> 11) & 31); col[0][1] = expand6((c0 >> 5) & 63); col[0][2] = expand5(c0 & 31); col[0][3] = 255;
    col[1][0] = expand5((c1 >> 11) & 31); col[1][1] = expand6((c1 >> 5) & 63); col[1][2] = expand5(c1 & 31); col[1][3] = 255;
    if (c0 > c1 || format != 1) {
        for (int k = 0; k < 3; k++) {
            col[2][k] = (2 * col[0][k] + col[1][k]) / 3;
            col[3][k] = (col[0][k] + 2 * col[1][k]) / 3;
        }
        col[2][3] = 255; col[3][3] = 255;
    } else {
        for (int k = 0; k < 3; k++) col[2][k] = (col[0][k] + col[1][k]) / 2;
        col[2][3] = 255;
        col[3][0] = col[3][1] = col[3][2] = 0; col[3][3] = 0;
    }
    uint8_t alpha[16];
    for (int i = 0; i < 16; i++) alpha[i] = 255;
    if (format == 2) {
        for (int i = 0; i < 16; i++) {
            unsigned nib = (src[i >> 1] >> ((i & 1) ? 4 : 0)) & 15;
            alpha[i] = (uint8_t)(nib * 17);
        }
    } else if (format == 3) {
        int a0 = src[0], a1 = src[1];
        uint8_t al[8];
        al[0] = (uint8_t)a0; al[1] = (uint8_t)a1;
        if (a0 > a1) {
            for (int i = 0; i < 6; i++) al[2 + i] = (uint8_t)(((6 - i) * a0 + (i + 1) * a1) / 7);
        } else {
            for (int i = 0; i < 4; i++) al[2 + i] = (uint8_t)(((4 - i) * a0 + (i + 1) * a1) / 5);
            al[6] = 0; al[7] = 255;
        }
        uint64_t bits = 0;
        for (int i = 0; i < 6; i++) bits |= (uint64_t)src[2 + i] << (8 * i);
        for (int i = 0; i < 16; i++) alpha[i] = al[(bits >> (3 * i)) & 7];
    }
    for (int i = 0; i < 16; i++) {
        int c = (int)((idx >> (2 * i)) & 3);
        tile[i * 4 + 0] = (uint8_t)col[c][0];
        tile[i * 4 + 1] = (uint8_t)col[c][1];
        tile[i * 4 + 2] = (uint8_t)col[c][2];
        tile[i * 4 + 3] = (format == 1) ? (uint8_t)col[c][3] : alpha[i];
    }
}

int pypoe_dds_bcdec(const uint8_t *dds, size_t len, int64_t w, int64_t h, uint8_t *out) {
    if (len < 128 || memcmp(dds, "DDS ", 4) != 0 || w <= 0 || h <= 0) return 0;
    int format = 0;
    size_t data_at = 128;
    const uint8_t *fourcc = dds + 84;
    if (memcmp(fourcc, "DXT1", 4) == 0) format = 1;
    else if (memcmp(fourcc, "DXT3", 4) == 0) format = 2;
    else if (memcmp(fourcc, "DXT5", 4) == 0) format = 3;
    else if (memcmp(fourcc, "DX10", 4) == 0) {
        if (len < 148) return 0;
        unsigned typ = rd_u32(dds + 128);
        data_at = 148;
        if (typ == 71 || typ == 72) format = 1;
        else if (typ == 74 || typ == 75) format = 2;
        else if (typ == 77 || typ == 78) format = 3;
        else if (typ == 98 || typ == 99) format = 7;
        else return 0;
    } else return 0;
    size_t block = format == 1 ? 8 : 16;
    size_t bx = (size_t)((w + 3) / 4), by = (size_t)((h + 3) / 4);
    if (bx > (SIZE_MAX / by) || bx * by > (SIZE_MAX / block)) return 0;
    size_t need = bx * by * block;
    if (need > len - data_at) return 0;
    for (size_t y = 0; y < by; y++) {
        for (size_t x = 0; x < bx; x++) {
            const uint8_t *src = dds + data_at + (y * bx + x) * block;
            uint8_t tile[64];
            if (format <= 3) dds_color_tile(src, format, tile);
            else bcdec_bc7(src, tile, 16);
            for (size_t yy = 0; yy < 4; yy++) {
                size_t oy = y * 4 + yy;
                if (oy >= (size_t)h) continue;
                for (size_t xx = 0; xx < 4; xx++) {
                    size_t ox = x * 4 + xx;
                    if (ox >= (size_t)w) continue;
                    memcpy(out + (oy * (size_t)w + ox) * 4, tile + (yy * 4 + xx) * 4, 4);
                }
            }
        }
    }
    return 1;
}
