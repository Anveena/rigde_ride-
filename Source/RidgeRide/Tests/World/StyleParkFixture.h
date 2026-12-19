#pragma once
// Independent expected measurements for the reference fixture.
#include "Launch/RidgeLaunch.h"
#include "Gameplay/Training/RidePractice.h"
#include "InputCoreTypes.h"

namespace StylePark
{
    inline bool Active() { return FRidgeLaunch::Get().Scene==TEXT("StylePark") && RideSurface::Ready(); }
    inline constexpr double Lips[] = {4900.,12600.,21350.};
    inline constexpr double Starts[] = {0.,7700.,16450.};
    inline constexpr double Finish = 30000.;
    inline bool Snow(const FVector& Position) { return Position.Y>0.; }

    using RidePractice::FClip;
    using RidePractice::FReview;
}
