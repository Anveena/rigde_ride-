#pragma once
#include "Simulation/Common/RideState.h"
#include "Simulation/Common/RideTuning.h"
#include "InputCoreTypes.h"

class FBikeSimulation;

namespace RidePractice
{
    constexpr double BenchmarkCm = 60000.;
    constexpr double Gravity[] = {1., .5, 1.5};
    constexpr double Drag[] = {1., 0., 2.};

    struct FSetup
    {
        int32 Jump = INDEX_NONE;
        int32 Straight = 0;
        int32 GravityIndex = 0;
        int32 DragIndex = 0;
        int32 Level = 0;

        double StartX() const;
        double TimedLength() const;
        FRideTuning Tuning() const;
    };

    struct FMeasurements
    {
        uint64 ElapsedSteps = 0;
        double Peak = 0.;
        double Distance = 0.;
        double ToSixty = 0.;
        double Hundred = 0.;
        double Finish = 0.;
        double Air = 0.;
        double Height = 0.;
        bool Failed = false;
    };

    struct FRun : FMeasurements
    {
        void Record(const FBikeSimulation& Bike, bool Timed, double LengthCm=BenchmarkCm);

    private:
        TArray<FMeasurements> History;
        int32 Head = 0;
        int32 Count = 0;
    };

    struct FClip
    {
        TArray<FRideState> Frames;
        uint64 First = 0;
        int32 Contact = 0;
        double Peak = 0.;
        bool Failed = false;
    };
    // One recorder per seat. Playback only reads sampled poses.
    struct FReview
    {
        FClip Recording, Last;
        int32 Camera = 0;
        double Cursor = 0.;
        int32 Tail = 0;
        bool Playing = false, Paused = false;
        uint64 Skipped = 0;
        void Record(const FBikeSimulation& Sim);
        bool Key(const FKey& Key,bool Press);
        void Advance(double Dt);
        int32 Frame() const { return FMath::FloorToInt(Cursor); }
        const FRideState& At(int32 Offset=0) const
        {
            return Last.Frames[FMath::Min(Frame()+Offset,Last.Frames.Num()-1)];
        }
    };
}
