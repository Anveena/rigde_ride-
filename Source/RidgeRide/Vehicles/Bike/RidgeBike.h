#pragma once

#include "Simulation/Bike/BikeSimulation.h"
#include "Player/Camera/RideCamera.h"
#include "Gameplay/Training/RidePractice.h"
#include "GameFramework/Pawn.h"
#include "RidgeBike.generated.h"

class UMaterialInterface;
class UCameraComponent;
class USceneComponent;
class UStaticMeshComponent;

struct FRideStart
{
    ERideRig Rig = ERideRig::Bike;
    bool UseStations = false;
    bool Mixed = false;
    bool UseLoadout = true;
};

UCLASS()
class ARidgeBike : public APawn
{
    GENERATED_BODY()

public:
    ARidgeBike();
    virtual void Tick(float DeltaSeconds) override;
    void SubmitInput(FRideInputEvent Event);
    void SetLookAxis(bool bHorizontal, float Value);
    void RotateLook(double Yaw, double Pitch);
    void CenterLook();
    void ZoomLook(double Steps);
    void HoldLook(bool Held) { bHoldLook = Held; LookIdle = 0.; }
    const RideCamera::FTrailView& GetTrailView() const { return TrailView; }
    double GetLookDistance() const { return LookDistance; }
    FVector2D GetLookOffset() const { return LookOffset; }
    void AdvanceSimulation(double Time,bool DeferReview=false);
    void RestartSimulation(double Time, const FRideStart& Options);
    void SetLoadoutNames(FString Rider, FString Bike, FString Snow, ERideRig SnowRig);
    const FString& GetSelectedRiderName() const { return SelectedRiderName; }
    const FString& GetActiveEquipmentName() const { return GetBikeState().SnowRig() ? SelectedSnowName : SelectedBikeName; }
    const FString& GetSelectedBikeName() const { return SelectedBikeName; }
    void SetCombatModifiers(double Power, double Resistance) { Simulation.SetCombatModifiers(Power, Resistance); }
    RidePractice::FReview Review;
    RidePractice::FRun LabRun;
    void ConfigureLab(const RidePractice::FSetup& Setup) { Tuning = Setup.Tuning(); LabRun = {}; }
    uint64 DisplayStep() const { return Review.Playing ? Review.Last.First+Review.Frame() : Simulation.GetStepIndex(); }
    double AirTime() const
    {
        const auto& S = GetBikeState();
        return S.bGrounded ? 0. : (DisplayStep() - S.TakeoffStep + 1) * FBikeSimulation::Step;
    }
    double SwapAge() const
    {
        const uint64 Start = GetBikeState().SwapStep;
        return Start ? (DisplayStep()-Start)*FBikeSimulation::Step : 1.;
    }
    FBikeSimulation& GetSimulation() { return Simulation; }
    const FBikeSimulation& GetSimulation() const { return Simulation; }
    const FRideState& GetBikeState() const { return Review.Playing ? Review.At() : Simulation.GetState(); }

protected:
    virtual void BeginPlay() override;

private:
    bool bReview = false;
    bool bLabCamera = false;
    void UpdateLook(double DeltaSeconds);
    void FollowTerrain(const FVector& Position, double DeltaSeconds, double YawBias, double BikePitch = 0., double Flip = 0.);
    void PlaceCamera(FVector Focus, FVector Eye, FRotator View);
    void PlaceLeg(int32 Side, const FVector& Socket, const FVector& Foot, const FVector& Pole, FQuat Rotation);
    void AnimateRecovery(const FRideState& From, const FRideState& To, double Blend);
    void AnimateSnow(const FRideState& From, const FRideState& To, double Blend, double DeltaSeconds);
    void AnimateDrive(double Wheel, double Crank);
#if WITH_EDITOR
    void FitStudyKit();
    TArray<TWeakObjectPtr<UStaticMeshComponent>> StudyDrive;
#endif
    void SetRiderColor(const FLinearColor& Color);

    UPROPERTY()
    TObjectPtr<USceneComponent> BikeVisual;

    UPROPERTY()
    TObjectPtr<UCameraComponent> Camera;

    UPROPERTY()
    TObjectPtr<UMaterialInterface> ShapeMaterial;

    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> JerseyParts;

    UPROPERTY()
    TObjectPtr<UStaticMeshComponent> Hips;
    UPROPERTY()
    TObjectPtr<UStaticMeshComponent> Torso;
    UPROPERTY()
    TObjectPtr<UStaticMeshComponent> Helmet;

    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> ArmParts;

    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> FootParts;

    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> BottleParts;

    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> BikeParts;
    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> Pedals;
    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> Drive;
    UPROPERTY()
    TArray<TObjectPtr<UStaticMeshComponent>> SnowParts;
    bool bShowingRecovery = false;
    FBikeSimulation Simulation;
    FRideTuning Tuning;
    FVector2D LookInput = FVector2D::ZeroVector;
    FVector2D LookOffset = FVector2D::ZeroVector;
    RideCamera::FTrailView TrailView;
    double TrailYaw = 0.;
    bool bHoldLook = false;
    double LookIdle = 0.0;
    double LookDistance = 550.;
    double DesiredDistance = 550.;
    double SlopePitch = -11.;
    bool bSnapSlope = true;
    double AirViewPitch = 0.;
    FString SelectedRiderName;
    FString SelectedBikeName;
    FString SelectedSnowName;
    ERideRig SelectedSnowRig = ERideRig::Bike;
};
