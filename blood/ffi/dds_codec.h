#ifndef PYPOE_DDS_CODEC_H
#define PYPOE_DDS_CODEC_H

#include <stddef.h>
#include <stdint.h>

/* Decode BC1/BC2/BC3/BC7 DDS payloads directly. Returns 1 on success. */
int pypoe_dds_bcdec(const uint8_t *dds, size_t len, int64_t w, int64_t h, uint8_t *out);

#endif
