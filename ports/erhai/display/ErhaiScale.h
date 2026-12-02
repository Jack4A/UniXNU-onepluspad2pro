// SPDX-License-Identifier: BSD-2-Clause-Patent
// Fixed-panel scaling for WindowServer's larger/smaller HiDPI desktop surfaces.
// Native-sized frames keep the upstream flip/copy path. No floating point in XNU.
#pragma once
#include "GopCompose.h"

namespace erhaiscale {
struct Sample { uint32_t first, second, fraction; };
inline Sample sample(uint32_t at, uint32_t source, uint32_t destination)
{
    if (!source || !destination) return {0, 0, 0};
    const int64_t position = int64_t((uint64_t(at) * 2 + 1) * source * 256 / (uint64_t(destination) * 2)) - 128;
    if (position <= 0) return {0, 0, 0};
    if (uint64_t(position) >= uint64_t(source - 1) * 256) return {source - 1, source - 1, 0};
    return {uint32_t(position / 256), uint32_t(position / 256 + 1), uint32_t(position % 256)};
}
inline uint32_t blend(uint32_t a, uint32_t b, uint32_t fraction)
{
    const uint32_t inverse = 256 - fraction;
    const uint32_t rb = (((a & 0x00ff00ff) * inverse + (b & 0x00ff00ff) * fraction + 0x00800080) >> 8) & 0x00ff00ff;
    const uint32_t ag = ((((a >> 8) & 0x00ff00ff) * inverse + ((b >> 8) & 0x00ff00ff) * fraction + 0x00800080) & 0xff00ff00);
    return rb | ag;
}
inline bool needed(const gopcompose::RowSource &source, uint32_t width, uint32_t height)
{
    return source.width != width || source.height != height;
}
// Scratch has two complete source rows (eight bytes per source pixel per row).
// Copy from the mapped backing in contiguous runs, then sample the private rows.
inline void row(uint32_t *line, void *scratch, uint32_t y, uint32_t x0, uint32_t x1,
                uint32_t width, uint32_t height, const gopcompose::RowSource &source,
                const gopcompose::Tables &tables)
{
    if (!source.bytes || !source.width || !source.height || !width || !height || y >= height ||
        x0 >= x1 || x1 > width || !gopcompose::baseFormat(source.format)) return;
    const Sample sy = sample(y, source.height, height);
    const unsigned pixelBytes = gopcompose::bytesPerPixel(source.format);
    uint8_t *raw = static_cast<uint8_t *>(scratch);
    uint32_t *rows[2] = {reinterpret_cast<uint32_t *>(raw), reinterpret_cast<uint32_t *>(raw + uint64_t(source.width) * 8)};
    const uint32_t ys[2] = {sy.first, sy.second};
    for (unsigned i = 0; i < 2; ++i) {
        memcpy(rows[i], source.bytes + uint64_t(ys[i]) * source.rowBytes, size_t(source.width) * pixelBytes);
        gopcompose::convertSpan(source.format, rows[i], rows[i], source.width, tables);
    }
    for (uint32_t x = x0; x < x1; ++x) {
        const Sample sx = sample(x, source.width, width);
        line[x] = blend(blend(rows[0][sx.first], rows[0][sx.second], sx.fraction),
                        blend(rows[1][sx.first], rows[1][sx.second], sx.fraction), sy.fraction);
    }
}
} // namespace erhaiscale
