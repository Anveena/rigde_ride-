#pragma once

#include "GameFramework/GameModeBase.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Gameplay/Training/RidePractice.h"
#include "Debug/RideTrace.h"
#include "RideClock.h"
#include "RideGrid.h"
#include "Gameplay/Training/PracticeLayout.h"
#include "RidgeGameMode.generated.h"

class UMaterialInstanceDynamic;
class UMaterialInterface;
class UStaticMesh;
class ARidgeBike;

UCLASS()
class ARidgeGameMode : public AGameModeBase
{
    GENERATED_BODY()

public:
    ARidgeGameMode();
    virtual void InitGame(const FString& MapName,const FString& Options,FString& ErrorMessage) override;
    virtual void StartPlay() override;
    virtual void Tick(float DeltaSeconds) override;
    virtual void RestartPlayer(AController* NewPlayer) override;
    void BeginRidePrototype();
    bool BeginGrid(uint64 Round,TConstArrayView<FRideEntrant> Entries);
    bool LeaveGrid(uint64 Round,FRideIdentity Id);
    bool HasInputSource(int32 Seat) const;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    void SaveTraces(const TCHAR* Reason);
    const FRideTrace* Trace(int32 Seat) const { return Traces.IsValidIndex(Seat) ? &Traces[Seat] : nullptr; }
    void DebugClock(const FKey& Key);
    double InputTime(double RealTime) const { return Clock.InputTime(RealTime); }
    double DebugRate() const { return Clock.PlaybackRate(); }
    bool ShowDebug = false;
    int32 DebugPage = 0;
    int32 ContactView=0, InspectionIndex=INDEX_NONE;
    void InspectObjects(const FKey& Key);
    TArray<TWeakObjectPtr<AActor>> ObjectActors;
    void LabKey(const FKey& Key);
    const RidePractice::FSetup& GetLab() const { return Lab; }
    void CycleContactPractice(bool bRange = false);
    void CycleRecoveryPractice();
    void CycleImpactPractice();
    void CycleStylePractice();
    void CuePracticePartner(double Time);
    RidePractice::ELayout GetPracticeMode() const { return PracticeMode; }
    double GetPresentationAlpha() const { return Clock.Blend(); }
    bool IsThreatened(const ARidgeBike* Target) const;
#if WITH_DEV_AUTOMATION_TESTS
    friend class FWorldCycle;
    friend class FGridRun;
    TSharedPtr<class FGridRun> GridTest;
    friend class FStreamCycle;
    friend class FStreamMatrix;
    friend class FStreamDualLive;
    friend class FStreamView;
    friend class FStreamDemand;
    FBox InjectSecondSeatMiss{ForceInit};
    TSharedPtr<struct FTravelSample> TravelSample;
    bool bMeasureRideSteps = false;
    uint64 MeasuredCycles = 0;
    uint64 MeasuredSteps = 0;
#endif

private:
    UPROPERTY()
    TObjectPtr<UMaterialInstanceDynamic> TrainingLaneMaterial;
    TArray<FRideTrace> Traces;
    TArray<TWeakObjectPtr<ARidgeBike>> TraceOwners;
    TSharedPtr<struct FRideGrid> Grid;
    void CloseGrid();
    void BeginRide();
    void PrimeGrid();
    void StartGridRider(ARidgeBike& Rider);
    void UpdateGridDisplay();
    bool QueueGridInput();
    RidePractice::ELayout PracticeMode = RidePractice::ELayout::Free;
    RidePractice::FSetup Lab;
    TArray<TWeakObjectPtr<ARidgeBike>> Partners;
    TArray<TWeakObjectPtr<AActor>> PracticeTree;
    bool bInspecting=false;
    int32 FirstPracticeBranch = INDEX_NONE;
    TArray<FRideCapsule> Branches;
    // Reuse capacity across frames. AdvanceRiders rebuilds the contents every step.
    TArray<FRideCapsule> Nearby;
    void SetPractice(RidePractice::ELayout Layout);
    bool BuildScene(UWorld& World);
    void AddPracticeTree(const FVector& Base);

    UPROPERTY()
    TObjectPtr<UStaticMesh> BlockMesh;

    UPROPERTY()
    TObjectPtr<UMaterialInterface> BlockMaterial;

    TArray<TWeakObjectPtr<ARidgeBike>> Riders;
    // Local guest roles and practice opponents have disjoint roster keys.
    uint32 GuestGeneration[2]={};
    uint32 PracticeGeneration=0;
    uint64 RideStartCycles=0;
    FRideClock Clock{FBikeSimulation::Step};
    void CyclePractice(RidePractice::EGroup Group);
    void ClearPracticeActors();
    void SpawnPracticePartners(int32 Count);
    void PlacePracticeRiders(const RidePractice::FLayout& Drill);
    TSharedPtr<class FRideStreaming> Streaming;
    TArray<FBikeSimulation::FStepJournal> Journals;
    TArray<FVector> InitialPositions,InitialVelocities;
    void StartReadyRide();
    bool AdvanceRiders(TArrayView<FBikeSimulation*> Bikes);
};
