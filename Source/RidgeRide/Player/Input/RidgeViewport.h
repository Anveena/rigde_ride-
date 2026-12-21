#pragma once

#include "Engine/GameViewportClient.h"
#include "RideSeats.h"
#include "Framework/WorldTravel.h"
#include "Framework/RideAssets.h"
#include "UI/Menu/RidgeFrontEnd.h"
#include "RidgeViewport.generated.h"

struct FRideInputEvent;
class ARidgeBike;
class FRidgeModelPreview;
class UTexture2D;
class UTextureRenderTarget2D;

UCLASS()
class URidgeViewport : public UGameViewportClient
{
    GENERATED_BODY()

public:
    virtual void Init(FWorldContext& WorldContext, UGameInstance* OwningGameInstance, bool bCreateNewAudioDevice) override;
    virtual void DetachViewportClient() override;
    virtual void LostFocus(FViewport* InViewport) override;
    virtual void Tick(float DeltaSeconds) override;
    virtual void Draw(FViewport* InViewport, FCanvas* SceneCanvas) override;
    virtual bool InputKey(const FInputKeyEventArgs& Args) override;
    virtual bool InputAxis(const FInputKeyEventArgs& Args) override;
    FString DescribeSeat(int32 Seat) const;
    void BeginFrontEnd();
    void BeginLab();
    void BeginRideInput(uint64 StartCycles) { Seats.BeginRide(StartCycles); }
    double InputTime(uint64 Timestamp = 0) const;
    void QuickStart();
    FRideTravel Travel;
    bool IsFrontEndActive() const { return FrontEnd.IsValid(); }
    ERidgeMenuPage GetMenuPage() const { return Page; }
    const FRidgeSelection& GetSelection(int32 Seat) const { return Selections[Seat]; }
    bool IsDualRide() const { return bDualRide; }
    bool ShowTrailGuide() const { return bShowTrailGuide; }
    bool IsSeatConnected(int32 Seat) const;
    bool CanStartRide() const;
    UTexture2D* GetPreviewTexture(int32 Seat, bool bRider) const;
    UObject* RideMesh(int32 Seat, const FRidgeItem& Item) const;
    int32 GetPreviewFrame(int32 Seat) const;
    UTextureRenderTarget2D* GetLivePreview(int32 Seat, bool bRider) const;
    float GetPreviewPitch(int32 Seat) const { return Orbits[Seat].Pitch; }
    float GetPreviewZoom(int32 Seat) const { return Orbits[Seat].Zoom; }
    void RotatePreview(int32 Seat, double YawDelta, double PitchDelta = 0.0);
    void ZoomPreview(int32 Seat, float Steps);

private:
    friend struct FRideInputFixture;
    friend class FRideTravel;
    friend class ARidgeGameMode;
#if WITH_DEV_AUTOMATION_TESTS
    friend class FWorldCycle;
    friend class FGearCycle;
    friend struct FGridVisibility;
    friend struct FPreviewFixture;
#endif
    void ResumeRide();
    friend class SRidgeFrontEnd;
    friend class SRidgeLoadout;
    static constexpr int32 SeatCount = FRideSeats::Count;

    struct FPreviewOrbit
    {
        double Yaw = 0.0;
        float Pitch = 3.f;
        float Zoom = 1.f;
        FVector2D Stick = FVector2D::ZeroVector;
        float ZoomAxis = 0.f;
        float FrameTime = 0.f;
        bool bDirty = true;
    };

    bool HandleDebugKey(const FInputKeyEventArgs& Args);
    bool HandleCameraKey(const FInputKeyEventArgs& Args);
    bool HandleLabKey(const FInputKeyEventArgs& Args);
    bool HandleReviewKey(const FInputKeyEventArgs& Args);
    bool HandlePracticeKey(const FInputKeyEventArgs& Args);
    bool HandleJoinKey(const FInputKeyEventArgs& Args);
    bool HandleRideKey(const FInputKeyEventArgs& Args);
    bool IsStaleInput(const FInputKeyEventArgs& Args) const;
    bool CanUseMouseCamera() const;
    void JoinPad(FInputDeviceId Device, uint64 Timestamp = 0);
    void ClaimKeyboard(uint64 Timestamp = 0);
    ARidgeBike* FindBike(int32 Seat) const;
    void Submit(int32 Seat, const FRideInputEvent& Event) const;
    void ClearInput(int32 Seat, uint64 Timestamp = 0) const;
    void OnDeviceConnection(EInputDeviceConnectionState State, FPlatformUserId User, FInputDeviceId Device);
    bool HandleMenuKey(const FInputKeyEventArgs& Args);
    void MenuSelect();
    void MenuBack();
    void ChoosePlayers(bool bDual);
    void ShowPage(ERidgeMenuPage NewPage);
    void MenuAdjust(int32 Seat, int32 Direction);
    void ToggleCards(int32 Seat);
    void AcceptCard(int32 Seat);
    void PumpAssets();
    void BeginAssets(uint64 Epoch, bool Partition);
    void PrimeTravelAssets(uint64 Epoch, int32 Players, bool Partition);
    void DropPreview(int32 Seat);
    UTexture2D* CardSheet(int32 Seat) const;
    void SelectRig(int32 Seat, ERideRig Rig);
    void AdvanceSelection(int32 Seat);
    void RetreatSelection(int32 Seat);
    void UpdatePreview(int32 Seat);
    void StartRide(bool Quick = false);
    void RefreshFrontEnd();
    void CloseFrontEnd();

    FRideSeats Seats;
    FDelegateHandle ConnectionHandle;
    TSharedPtr<SRidgeFrontEnd> FrontEnd;
    UPROPERTY(Transient)
    TObjectPtr<UTexture2D> PreviewTextures[4];

    int32 InitialDraws = 0;
    TSharedPtr<RideAssets::FPool> Assets;
    RideAssets::FTicket Tickets[SeatCount];
    bool PreviewFailed[SeatCount]{};
    bool PreviewReady[SeatCount]{};
    struct FApplied
    {
        const FRidgeItem* Item = nullptr;
        TWeakObjectPtr<UObject> Mesh;
    };
    FApplied Applied[SeatCount][2];
    FPreviewOrbit Orbits[SeatCount];
    TSharedPtr<FRidgeModelPreview> LivePreviews[SeatCount];
    ERidgeMenuPage Page = ERidgeMenuPage::Title;
    FRidgeSelection Selections[SeatCount];
    FText StartError;
    int32 FocusOption = 0;
    bool bDualRide = false;
    bool bShowTrailGuide = true;
};
