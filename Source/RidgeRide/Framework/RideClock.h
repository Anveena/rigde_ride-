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
        Waiting = false;
        WaitStart = WaitEnd = -1.;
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
        // Preserve delayed device timestamps from the last blocked interval.
        if (Waiting || (WaitStart >= 0. && Now >= WaitStart && Now <= WaitEnd)) return WaitLogical;
        if (SimAnchor == WallAnchor && Rate == 1.) return Now;
        return SimAnchor + (Now - WallAnchor) * Rate;
    }

    double NextStepTime() const { return Origin + (Index+1)*StepSeconds; }
    bool Blocked() const { return Waiting; }

    // One step was already due when the stall was detected. Keep that step
    // pending, freeze the view on the last commit and discard wall-time debt.
    // The separate initial barrier has no due step yet.
    void Block(double Now, bool Initial=false)
    {
        if (Waiting) return;
        Waiting=true;
        WaitStart=Now;
        WaitLogical=Initial ? Origin+Index*StepSeconds : NextStepTime();
        PresentationAlpha=1.;
    }

    void Resume(double Now)
    {
        if (!Waiting) return;
        Waiting=false;
        SimAnchor=WaitLogical;
        WaitEnd=WallAnchor=Now;
        PresentationAlpha=Rate==0. ? 1. : 0.;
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
        if (Waiting) return Index+1;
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

    bool Waiting=false;
    double WaitStart=-1., WaitEnd=-1., WaitLogical=0.;
    bool bRunning = false;
    double StepSeconds;
    double Origin = 0.;
    double SimAnchor = 0.;
    double WallAnchor = 0.;
    double Rate = 1.;
    double PresentationAlpha = 0.;
    uint64 Index = 0;
};
