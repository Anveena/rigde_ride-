#pragma once

#include "CoreMinimal.h"

enum class ERideAction : uint8
{
    Steer, SteerLeft, SteerRight, Weight, WeightForward, WeightBack, Pedal, Brake,
    Sprint, Tuck, PadBottom, PadTop, PadLeft, PadRight, Jump, Drift, PadJump, PadThrow, PadBrake, PadPedal,
    AirLB, AirLT, AirRB, AirRT, AirY, AirX, AttackLeft, AttackRight, Toss, Reset, Clear, PreviewFall, PreviewHelmet, NextRig, SwitchStance, NextStation, Rewind, Suspend
};

struct FRideInputEvent
{
    double Time;
    ERideAction Action;
    float Value;
    double Capture = 0.; // wall seconds since the start of this ride
    uint64 Sequence = 0;
    uint64 ConsumedStep = 0; // replay fence, assigned on consumption for live input
    double ReleasedHold = -1.; // diagnostic only
};
