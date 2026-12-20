#pragma once

#include "CoreMinimal.h"

// Shared wall-to-simulation mapping for input timestamps and fixed steps.
// The caller supplies wall time, so tests can drive the clock without a world.
class FRideClock
{
public:
    explicit FRideClock(double InStepSeconds) : StepSeconds(InStepSeconds) {}

    void Start(double Now)
    {
        bRunning = true;
        Origin = SimAnchor = WallAnchor = Now;
        Rate = 1.;
        Index = 0;
        PresentationAlpha = 0.;
    }

    bool Running() const { return bRunning; }
    double StartTime() const { return Origin; }
    double PlaybackRate() const { return Rate; }
    uint64 StepIndex() const { return Index; }
    double Blend() const { return PresentationAlpha; }

    double InputTime(double Now) const
    {
        if (SimAnchor == WallAnchor && Rate == 1.) return Now;
        return SimAnchor + (Now - WallAnchor) * Rate;
    }

    void TogglePause(double Now) { ChangeRate(Now, Rate == 0. ? 1. : 0.); }
    void ToggleSlowMotion(double Now) { ChangeRate(Now, Rate == .25 ? 1. : .25); }

    void SingleStep(double Now)
    {
        ChangeRate(Now, 0.);
        // A small positive bias prevents truncation just below the next tick.
        SimAnchor = Origin + (Index + 1.00001) * StepSeconds;
    }

    uint64 BeginFrame(double Now)
    {
        constexpr uint64 MaxStepsPerFrame = 120;
        const double Target = (InputTime(Now) - Origin) / StepSeconds;
        const uint64 Last = FMath::Min(static_cast<uint64>(FMath::Max(0., Target)), Index + MaxStepsPerFrame);
        PresentationAlpha = Rate == 0. ? 1. : FMath::Clamp(Target - Last, 0., 1.);
        return Last;
    }

    double AdvanceStep() { return Origin + ++Index * StepSeconds; }

private:
    friend class FRideSnapshot;
    void ChangeRate(double Now, double NewRate)
    {
        SimAnchor = InputTime(Now);
        WallAnchor = Now;
        Rate = NewRate;
    }

    bool bRunning = false;
    double StepSeconds;
    double Origin = 0.;
    double SimAnchor = 0.;
    double WallAnchor = 0.;
    double Rate = 1.;
    double PresentationAlpha = 0.;
    uint64 Index = 0;
};
