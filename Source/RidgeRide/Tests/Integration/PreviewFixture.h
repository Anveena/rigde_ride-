#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "Player/Input/RidgeViewport.h"
#include "UObject/UObjectGlobals.h"

// Legacy single-call fixtures inspect several different render targets before
// returning to the engine. Drive the real async loader only at those assertions.
// Timing, scrolling, cancellation and gameplay tests use normal viewport ticks.
struct FPreviewFixture
{
    static void Complete(URidgeViewport& View, int32 Seat)
    {
        const double End = FPlatformTime::Seconds() + 5.;
        while (!View.PreviewReady[Seat] && !View.PreviewFailed[Seat] && FPlatformTime::Seconds() < End)
        {
            View.PumpAssets();
            ProcessAsyncLoading(true, false, .002);
        }
    }
};
#endif
