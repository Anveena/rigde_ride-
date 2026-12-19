#pragma once

#include "CoreMinimal.h"

class ARidgeBike;
class ARidgeGameMode;
struct FRideState;
namespace RidePractice { struct FLayout; }

// Stack-only view for one seat and one frame. No persistent HUD state is
// shared across split-screen players. Widths are relative to that seat.
struct FRidgeHUDFrame
{
    const ARidgeBike* Bike;
    const FRideState& State;
    const ARidgeGameMode* Mode;
    int32 Seat;
    int32 Players;
    FString Device;
    bool Pad;
    bool ShowGuide;
    bool SplitLab;
    float Width;
    float PanelWidth;
    double ViewYaw;
    int32 DebugLevel;
    FLinearColor Color;
    FLinearColor Accent{.98f, .72f, .21f};

    const RidePractice::FLayout& Drill() const;
    FString Posture() const;
};
