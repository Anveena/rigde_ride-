#pragma once
#if WITH_DEV_AUTOMATION_TESTS

#include "Framework/RideGrid.h"

namespace ridge::course { class Driver; }

// Controlled stimuli only. Read before the corresponding fixed step and enqueue
// once on the normal input path. Times are seconds from race start. No cursor
// advances when inspecting a step or retrying a blocked world query.
class FRaceDriver final : public IRideInputSource
{
public:
    bool Open(const ridge::course::Driver& Data);
    // Valid until the next Open. Empty means no commands, false means stale/invalid.
    bool At(uint64 Race,FRideIdentity Id,uint64 Step,TConstArrayView<FRideInputEvent>& Out) const override;

private:
    struct FTrack
    {
        FRideIdentity Id;
        TArray<FRideInputEvent> Events;
    };
    uint64 RaceId=0;
    TMap<uint64,FTrack> Players;
};

#endif
