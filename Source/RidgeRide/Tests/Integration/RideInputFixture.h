#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "CoreMinimal.h"

class URidgeViewport;

struct FRideInputFixture
{
    static bool Enabled();
    static void Start(URidgeViewport* View, uint64 StartCycles);
    static void Late(uint64 CompletedSteps);
};
#endif
