#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "CoreMinimal.h"

class FBikeSimulation;
class FRideClock;
struct FRideInteraction;

// Isolated diagnostic. Only the G13 interruption exercise opts into disk IO.
struct FSnapshotProbe
{
    static void Prime(TArray<FVector>& Positions,TArray<FVector>& Velocities);
    static void Start(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock, uint64 StartCycles);
    static void RegionPublished();
    static TArray<FRideInteraction>* BeginStep();
    static void Step(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock);
};
#endif
