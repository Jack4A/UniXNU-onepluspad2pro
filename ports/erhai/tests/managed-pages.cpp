// SPDX-License-Identifier: MIT
#include "ManagedPages.h"
#include <assert.h>
#include <stdio.h>

int main()
{
    constexpr uint64_t low = 0xa3e90000, high = 0x8c0000000;
    auto managed = [](uint64_t page) {
        return (page >= low && page < low + 0x4000) ||
               (page >= high && page < high + 0x3000) ||
               (page >= high + 0x4000 && page < high + 0x8000);
    };
    assert(ErhaiGpuPagesManaged(low, 0x4000, managed));
    assert(ErhaiGpuPagesManaged(high, 0x3000, managed));
    // Both endpoints are valid, but the middle includes a reserved page.
    assert(managed(high + 0x2000) && managed(high + 0x4000));
    assert(!ErhaiGpuPagesManaged(high + 0x2000, 0x3000, managed));
    assert(!ErhaiGpuPagesManaged(0xfc800000, 0x1000, managed)); // reserved framebuffer
    assert(!ErhaiGpuPagesManaged(high + 1, 0x1000, managed));
    assert(!ErhaiGpuPagesManaged(high, 0x1001, managed));
    assert(!ErhaiGpuPagesManaged(high, 0, managed));
    assert(!ErhaiGpuPagesManaged(UINT64_MAX - 4095, 4096, managed));
    puts("PASS: managed low/high RAM, reserved middle hole, framebuffer and malformed spans");
}
