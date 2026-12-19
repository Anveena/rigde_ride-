#pragma once

#include "GameFramework/HUD.h"
#include "RidgeHUD.generated.h"

struct FRidgeHUDFrame;

UCLASS()
class ARidgeHUD : public AHUD
{
    GENERATED_BODY()

public:
    virtual void DrawHUD() override;

    // Leave the centre of each split seat clear for the rear tyre at close zoom.
    static float SplitLabWidth(float SeatWidth)
    {
        return FMath::Clamp(SeatWidth * .5f - 48.f, 32.f, 560.f);
    }

private:
    void DrawRidePanels(const FRidgeHUDFrame& View);
    void DrawPanelLine(const FRidgeHUDFrame& View, const FString& Text, FLinearColor Ink, float Y);
    void DrawSpeed(const FRidgeHUDFrame& View);
    void DrawStamina(const FRidgeHUDFrame& View);
    void DrawTrickStatus(const FRidgeHUDFrame& View);
    void DrawTelemetry(const FRidgeHUDFrame& View);
    void DrawFeedback(const FRidgeHUDFrame& View);
    void DrawTargetStatus(const FRidgeHUDFrame& View);
    void DrawRideEffects(const FRidgeHUDFrame& View);
    void DrawRoute(const FRidgeHUDFrame& View);
    void DrawTiming(const FRidgeHUDFrame& View);
    void DrawReview(const FRidgeHUDFrame& View);
    void DrawRecovery(const FRidgeHUDFrame& View);
    void DrawPracticeHints(const FRidgeHUDFrame& View);
    void DrawControls(const FRidgeHUDFrame& View);
    void DrawDiagnostics(const class ARidgeBike& Bike, const class ARidgeGameMode& Mode, int32 Seat);
    void DrawTrailGuide(const class ARidgeBike& Bike, const FLinearColor& Accent);
    void DrawGearBurst(FVector2D Anchor, double Phase);
};
