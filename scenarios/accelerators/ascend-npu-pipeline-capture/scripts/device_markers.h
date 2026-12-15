#pragma once
#include "kernel_operator.h"

// One record per physical lane and per kernel invocation. Match this layout on host.
namespace npu_pipeline_capture {
constexpr uint32_t kVectorRows = 48;
constexpr uint32_t kCubeRows = 24;
constexpr uint32_t kSlotsPerRow = 128;
constexpr uint32_t kDurationSlotsPerRow = 160;  // moe-t0-duration.json uses slot 153.

template <uint32_t SlotsPerRow = kSlotsPerRow>
__aicore__ inline void Mark(uint64_t address, uint32_t slot) {
    if (address == 0 || slot >= SlotsPerRow) return;
    uint32_t row = AscendC::GetBlockIdx();
    if ASCEND_IS_AIC {
        if (row >= kCubeRows) return;
        row += kVectorRows;
    } else {
        if (row >= kVectorRows) return;
    }
    reinterpret_cast<__gm__ volatile uint64_t*>(address)[row * SlotsPerRow + slot] =
        AscendC::GetSystemCycle();
}

// Call when this lane has written its last diagnostic marker.
__aicore__ inline void Flush(uint64_t address) {
    if (address == 0) return;
    AscendC::GlobalTensor<uint64_t> view;
    view.SetGlobalBuffer(reinterpret_cast<__gm__ uint64_t*>(address));
    AscendC::DataCacheCleanAndInvalid<uint64_t, AscendC::CacheLine::ENTIRE_DATA_CACHE,
        AscendC::DcciDst::CACHELINE_OUT>(view);
}
}
