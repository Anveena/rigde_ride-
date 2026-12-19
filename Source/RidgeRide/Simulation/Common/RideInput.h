#pragma once

#include "CoreMinimal.h"

enum class ERideAction : uint8
{
    Steer, SteerLeft, SteerRight, Weight, WeightForward, WeightBack, Pedal, Brake,
    Sprint, Tuck, PadBottom, PadTop, PadLeft, PadRight, Jump, Drift, PadJump, PadThrow, PadBrake, PadPedal,
    AirLB, AirLT, AirRB, AirRT, AirY, AirX, AttackLeft, AttackRight, Toss, Reset, Clear, PreviewFall, PreviewHelmet, NextRig, SwitchStance, NextStation, Rewind
};

struct FRideInputEvent
{
    double Time;
    ERideAction Action;
    float Value;
};
