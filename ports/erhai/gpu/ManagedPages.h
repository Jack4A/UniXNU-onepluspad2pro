// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>

// A granted RAM span may cross reserved holes or lie below the main XNU window.
// Membership comes from the kernel, never from the endpoints of a broad range.
template<class Contains>
inline bool ErhaiGpuPagesManaged(uint64_t physical, uint64_t bytes, Contains contains)
{
    if (!bytes || ((physical | bytes) & 4095) || physical > UINT64_MAX - bytes) return false;
    for (uint64_t offset = 0; offset < bytes; offset += 4096)
        if (!contains(physical + offset)) return false;
    return true;
}
