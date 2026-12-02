// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <vector>
#include "ErhaiScale.h"

int main()
{
    gopcompose::Tables tables;
    tables.init();
    // Independent per-channel reference catches channel bleed and rounding errors.
    for (unsigned f = 0; f <= 256; ++f) {
        const uint32_t a = 0xfe01ff35, b = 0x03ff027d;
        uint32_t expected = 0;
        for (unsigned shift = 0; shift < 32; shift += 8)
            expected |= ((((a >> shift) & 255) * (256-f) + ((b >> shift) & 255) * f + 128) / 256) << shift;
        assert(erhaiscale::blend(a, b, f) == expected);
    }
    // Every pixel-center lookup stays inside the source at all supported ratios.
    for (auto size : {1u, 2u, 1696u, 2400u, 3392u, 4096u, 6784u, 16384u})
        for (auto dest : {1u, 2u, 1696u, 2400u, 3392u})
            for (unsigned x = 0; x < dest; ++x) {
                const auto at = erhaiscale::sample(x, size, dest);
                assert(at.first < size && at.second < size && at.fraction < 256);
            }
    // Real panel dimensions; all four quadrants must reach the physical screen.
    // The larger HiDPI case previously cropped the bottom/right desktop.
    for (auto sourceSize : {std::pair<unsigned,unsigned>{6784,4800}, {1696,1200}, {4096,2898}}) {
        const unsigned w = sourceSize.first, h = sourceSize.second, stride = w * 4 + 64;
        std::vector<uint8_t> pixels(size_t(stride) * h, 0x92);
        const uint32_t colors[4] = {0xffff0000,0xff00ff00,0xff0000ff,0xffffffff};
        for (unsigned y = 0; y < h; ++y)
            for (unsigned x = 0; x < w; ++x)
                std::memcpy(pixels.data() + size_t(y)*stride + x*4, &colors[(y >= h/2)*2 + (x >= w/2)], 4);
        const gopcompose::RowSource src{pixels.data(),stride,w,h,gopcompose::kFormatBGRA};
        assert(erhaiscale::needed(src,3392,2400));
        std::vector<uint64_t> scratch(size_t(w)*2);
        std::vector<uint32_t> line(3392+2,0xdeadbeef);
        for (unsigned y : {0u,2399u}) {
            erhaiscale::row(line.data()+1,scratch.data(),y,0,3392,3392,2400,src,tables);
            assert(line.front() == 0xdeadbeef && line.back() == 0xdeadbeef);
            assert(line[1] == colors[(y != 0)*2]);
            assert(line[3392] == colors[(y != 0)*2+1]);
        }
        // A cursor-only update writes only its panel rectangle, at the same scale.
        std::fill(line.begin(),line.end(),0xdeadbeef);
        erhaiscale::row(line.data()+1,scratch.data(),2399,3300,3392,3392,2400,src,tables);
        assert(line[3300] == 0xdeadbeef && line[3301] == 0xffffffff && line[3393] == 0xdeadbeef);
    }
    // Format conversion must precede filtering (including RGhA's 8-byte pixels).
    for (uint32_t format : {gopcompose::kFormatB3A8,gopcompose::kFormatRGhA}) {
        uint64_t pixels[4] = {0x3c003c003c003c00ULL,0x3c003c003c003c00ULL,0x3c003c003c003c00ULL,0x3c003c003c003c00ULL};
        if (format == gopcompose::kFormatB3A8)
            std::memset(pixels,0,sizeof(pixels));
        gopcompose::RowSource src{reinterpret_cast<uint8_t*>(pixels),uint64_t(2*gopcompose::bytesPerPixel(format)),2,2,format};
        uint64_t scratch[4] = {};
        uint32_t line[3] = {}, expected;
        gopcompose::convertSpan(format,pixels,&expected,1,tables);
        erhaiscale::row(line,scratch,1,0,3,3,3,src,tables);
        for (auto pixel : line) assert(pixel == expected);
    }
    std::puts("PASS: fixed-panel HiDPI scaling, complete desktop corners, padded strides, formats and partial rows");
}
