#pragma once

#include "CoreMinimal.h"
#include "UObject/StrongObjectPtr.h"

struct FRidgeItem;
class FPreviewScene;
class UAnimSequence;
class USceneCaptureComponent2D;
class USkeletalMeshComponent;
class UStaticMeshComponent;
class UTextureRenderTarget2D;

class FRidgeModelPreview
{
public:
    FRidgeModelPreview();
    ~FRidgeModelPreview();

    bool SetModel(const FString& ModelId, bool bRider);
    bool MatchesLoadout(const FString& RiderId, const FString& EquipmentId, bool bSplit) const;
    bool SetLoadout(const FString& RiderId, const FString& EquipmentId, bool bSplit = false);
    void Render(float Yaw, float Pitch, float Zoom, float DeltaSeconds);
    UTextureRenderTarget2D* GetTexture() const;
    bool NeedsFrame() const { return Idle.IsValid() || PendingCaptures > 0; }
    bool IsWaitingForMesh() const { return bWaitingForMesh; }

private:
    bool CreateScene(const FRidgeItem& Item, bool bRoom);
    TUniquePtr<FPreviewScene> Scene;
    USceneCaptureComponent2D* Capture = nullptr;
    USkeletalMeshComponent* Skeletal = nullptr;
    UStaticMeshComponent* Static = nullptr;
    bool BuildRoom(const FRidgeItem& Item);
    bool bCheckedProxy = false;
    int32 PendingCaptures = 0;
    bool bWaitingForMesh = false;
    TStrongObjectPtr<UAnimSequence> Idle;
    TStrongObjectPtr<UAnimSequence> IdleAccent;
    FVector Target = FVector::ZeroVector;
    FVector FramingOffset = FVector::ZeroVector;
    float BaseYaw = 0.f;
    float Distance = 0.f;
    float AnimationTime = 0.f;
    float TimeToAccent = 0.f;
    bool bPlayingAccent = false;
    FString CurrentModel;
};
