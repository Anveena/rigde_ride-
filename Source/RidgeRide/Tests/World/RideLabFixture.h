#pragma once
// Independent expected measurements for the reference fixture.
#include "Launch/RidgeLaunch.h"

#include "Gameplay/Training/RidePractice.h"

class FBikeSimulation;
struct FRideTuning;
class UProceduralMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

namespace RideLab
{
    inline bool Active() { return FRidgeLaunch::Get().Scene==TEXT("RideLab") && RideSurface::Ready(); }
    constexpr double StartX = -1200.;
    constexpr double HalfWidth = 4800.;
    constexpr double EntryLip = 13000.;
    constexpr double EntryGrade = .28;
    constexpr bool SnowLane(double X) { return (X >= 800. && X < 10500.) || (X >= 15000. && X < 22000.); }
    constexpr double FirstJump = 30000.;
    constexpr double JumpSpacing = 16000.;
    constexpr double Lip = 5400.;
    constexpr int32 JumpCount = 3;
    constexpr double FirstStraight = FirstJump + JumpCount * JumpSpacing;
    constexpr double StraightSpacing = 80000.;
    constexpr double TimedLength = 60000.;
    constexpr double Grades[] = {0., -.10, -.25, -.45};
    constexpr double End = FirstStraight + UE_ARRAY_COUNT(Grades) * StraightSpacing;
    using RidePractice::Gravity;
    using RidePractice::Drag;

    struct FJumpReading
    {
        int32 Index;
        double MetresToLip;
    };
    inline FJumpReading ReadJump(double X)
    {
        int32 Index;
        const double Distance=RideSurface::Course().RampDistance(X,Index);
        return {Index,Distance};
    }

    using RidePractice::FSetup;
    using RidePractice::FRun;
    using RidePractice::FMeasurements;

}
