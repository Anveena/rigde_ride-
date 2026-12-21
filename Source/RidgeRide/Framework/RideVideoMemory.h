#pragma once
#include "CoreMinimal.h"
uint64 RideVideoMemory(uint64& Budget);

struct FRideMemoryBudget
{
    int64 Cpu = 0, Gpu = 0;
    static FRideMemoryBudget Measure(uint64& Usage, uint64& Budget);
    // Partition worlds reserve the full per-generation envelope for terrain first.
    // Selected display roots may use only the remaining process headroom.
    static FRideMemoryBudget GearShare(uint64 Usage, uint64 Budget);
    void Debit(FRideMemoryBudget Cost) { Cpu -= Cost.Cpu; Gpu -= Cost.Gpu; }
    void Credit(FRideMemoryBudget Cost) { Cpu += Cost.Cpu; Gpu += Cost.Gpu; }
};
