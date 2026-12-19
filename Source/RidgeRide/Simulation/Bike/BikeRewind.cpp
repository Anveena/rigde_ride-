#include "BikeSimulation.h"

void FBikeSimulation::RecordStep()
{
    // Sample the last completed step, including world contacts, before new input.
    if (History.IsEmpty()) History.Reserve(HistoryCapacity);
    const FRewindFrame Frame{PreviousState, StepIndex - 1, LaunchPitch, TrickDirection, bCoastingFlight};
    if (HistoryHead == History.Num()) History.Add(Frame);
    else History[HistoryHead] = Frame;
    HistoryHead = (HistoryHead + 1) % HistoryCapacity;
    HistoryCount = FMath::Min(HistoryCount + 1, HistoryCapacity);
}

void FBikeSimulation::RewindStep()
{
    // Pop the abandoned path. At the oldest frame, hold until release.
    const int32 Steps = FMath::Min(HistoryCount, RewindRate);
    uint64 Offset = 1;
    if (Steps)
    {
        HistoryHead = (HistoryHead + HistoryCapacity - Steps) % HistoryCapacity;
        HistoryCount -= Steps;
        const FRewindFrame& Frame = History[HistoryHead];
        State = Frame.State;
        LaunchPitch = Frame.LaunchPitch;
        TrickDirection = Frame.TrickDirection;
        bCoastingFlight = Frame.bCoastingFlight;
        Offset = StepIndex - Frame.RecordedStep;
    }
    else
    {
        State = PreviousState;
    }

    // Input and the other seats keep their forward clock. Preserve local event
    // ages (especially takeoff and recovery) without emitting old events again.
    for (uint64* Stamp : {&State.TakeoffStep, &State.LandingStep, &State.PerfectStep, &State.CrashStep,
        &State.Impact.Step, &State.Recovery.PickupStep, &State.Recovery.MountedStep,
        &State.SwapStep, &State.HitStep, &State.ContactStep})
    {
        if (*Stamp) *Stamp += Offset;
    }

    // Keep live axes and held driving inputs, never replay discrete actions.
    Controls.bJumpHeld = Controls.bJumpReleased = Controls.bNextRig = Controls.bToss = false;
    Controls.Attack = Controls.Preview = Controls.Flick = Controls.Axis = 0;
    Controls.Combo = Controls.Ready = State.InputChord = 0;
    CancelStrike();
    State.bTossPressed = State.bHitConfirmed = false;
    State.FeedbackTime = 0.;
    State.Toss = {};
    State.AttackCooldown = FMath::Max(0., PreviousState.AttackCooldown - Step);
    if (PreviousState.Rig != State.Rig) PreviousState = State;
}
