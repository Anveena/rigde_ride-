#pragma once

#include "CoreMinimal.h"
#include "BikeContact.h"
#include "Simulation/Common/RideInput.h"
#include "Simulation/Common/RideState.h"
#include "Simulation/Common/RideTuning.h"
#include "Simulation/Common/VolumeResistance.h"

namespace RideSurface { struct FSurface; }

// Opaque IDs assigned by the roster. Seat is a one-based input/display slot.
// The loadout instance and rig identify the active item. Replacing a participant
// requires a fresh generation, even when the player and seat are unchanged.
struct FRideIdentity
{
    uint64 Player = 0;
    uint64 Equipment = 0;
    uint32 Seat = 0;
    uint32 Generation = 0;
    bool IsValid() const { return Player && Equipment && Seat && Seat <= MAX_int32 && Generation; }
};

class FBikeSimulation
{
public:
    static constexpr double Step = 1.0 / 120.0;

    void SetIdentity(FRideIdentity Value) { Identity = Value; }
    const FRideIdentity& GetIdentity() const { return Identity; }
    void Start(double Time, const FVector& SpawnPosition, ERideRig Rig = ERideRig::Bike, bool Mixed = false,
        ERideRig ReserveRig = ERideRig::Bike, bool Stations = false);
    void Enqueue(FRideInputEvent Event);
    void ApplyStart(ERideRig Rig, TOptional<FVector> Position, TOptional<double> Yaw, double Speed, double Offset);
    bool WasJump() const { return !bCoastingFlight; }
    TArray<FRideInputEvent> ConsumedInputs;
    bool CaptureInput=false, ReplayInput=false;
    void AdvanceTo(double Time, const FRideTuning& Tuning);
    int32 TakeAttack();
    void SetRiderProfile(double Rate,bool Alternate)
    {
        State.CoastRate = CoastRate = FMath::Clamp(Rate, .05, .25);
        State.bAlternateSignature = bAlternateSignature = Alternate;
    }
    void SuspendInput(double Capture);
    // Queue only. The caller restores the corresponding simulation step separately.
    struct FInputCursor
    {
        TArray<FRideInputEvent> Pending;
        uint64 NextSequence = 1;
        bool Replay = false;
    };
    FInputCursor InputCursor() const { return {Events, NextSequence, ReplayInput}; }
    void RestoreInput(FInputCursor Cursor)
    {
        Events=MoveTemp(Cursor.Pending);
        NextSequence=Cursor.NextSequence;
        ReplayInput=Cursor.Replay;
        ConsumedInputs.Reset();
    }
    void ClearToss() { State.Toss = {}; }
    void SetPracticeLevel(int32 Level)
    {
        State.CombatTier = PreviousState.CombatTier = Level;
        State.Meter = PreviousState.Meter = Level * 150;
    }
    void SetCombatModifiers(double AttackPercent, double ResistancePercent);
    static constexpr double ReturnTime = .21;
    void SetStartGate(bool Enabled) { StartGate=Enabled; State.bAtGate=Enabled && State.bGrounded && State.Speed==0.; }
    void SetSpawnHeading(double Angle) { SpawnHeading=Angle; }
    FVector GetSpawnPosition() const { return Spawn; }
    const FRideState& GetState() const { return State; }
    const FRideState& GetPreviousState() const { return PreviousState; }
    double GetBlend() const { return Blend; }
    uint64 GetStepIndex() const { return StepIndex; }
    bool IsRewinding() const { return Controls.bRewind; }
    double RewindSecondsLeft() const { return HistoryCount * Step; }
    static constexpr int32 RewindRate = 2;
    static constexpr int32 HistoryCapacity = int32(8.0 / Step);

private:
    FVolumeResistance ResistanceQuery;
    bool StartGate=false;
    bool UseStations=false;
    friend class FBikeInteractions;
    friend class FRideSnapshot;
    friend struct FSnapshotCodec;
    FRideIdentity Identity;
    uint64 ContactGeneration = 0;
    uint64 ResolvedStep = 0;
    uint64 ConsumedCount = 0;
    friend class FMeshBankTest;
    bool CatchBank(const FRideTuning& Tuning);
    double Power = 1.0;
    double Resistance = 1.0;
    FRideTuning ContactTuning;
    void ImpactResponse(const FVector& Away, double NormalSpeed, bool bSolid, double LoadScale = 1., const TCHAR* Source = TEXT("rider"), int32 Id = INDEX_NONE);
    void AdvanceImpact();
    void ResolveWorldContact();
    void BeginFall(EFallCause Cause, double Deflect = 1.);
    void UpdateRecovery(const FRideTuning& Tuning);
    void MoveAfterContact(const FVector& Correction);
    void ReceiveHit(const FVector& Direction, int32 Tier, double Loss, EFallCause Cause = EFallCause::Contact);
    void CancelStrike();

    struct FControls
    {
        double Steer = 0.0;
        double Left = 0.0;
        double Right = 0.0;
        double Weight = 0.0;
        double Forward = 0.0;
        double Back = 0.0;
        double Pedal = 0.0;
        double Brake = 0.0;
        double HeldJumpTime = 0.0;
        double ReleasedJumpTime = 0.0;
        bool bJumpHeld = false;
        bool bJumpReleased = false;
        bool bSprint = false;
        bool bTuck = false;
        bool bDrift = false;
        uint8 Held = 0;
        uint8 Combo = 0;
        uint8 Ready = 0;
        int32 Flick = 0;
        int32 Axis = 0;
        uint64 Window = 0;
        bool bPadBrake = false;
        bool bPadPedal = false;
        bool bResetPressed = false;
        bool bRewind = false;
        bool bToss = false;
        int32 Preview = 0;
        bool bNextRig = false;
        int32 Attack = 0;

        double Steering() const { return FMath::Clamp(Steer + Right - Left, -1., 1.); }
        double Shift() const { return FMath::Clamp(Weight + Back - Forward, -1., 1.); }
    };

    void Consume(FRideInputEvent& Event);
    struct FRewindFrame
    {
        FRideState State;
        uint64 RecordedStep;
        double LaunchPitch;
        double TrickDirection;
        bool bCoastingFlight;
    };
    TArray<FRewindFrame> History;
    int32 HistoryHead = 0;
    int32 HistoryCount = 0;
    void RecordStep();
    void RewindStep();
    void SimulateStep(const FRideTuning& Tuning);

    // Transient decisions for one 120 Hz step, never part of the rewind history.
    struct FJumpRequest
    {
        bool Released;
        double Charge;
    };

    struct FWheelConstraint
    {
        bool Pivoting;
        bool Pinned;
        bool Blocked;
        bool CanDrive() const { return !Pivoting && !Blocked; }
    };

    void HandleResetAndSwap();
    bool WaitAtGate();
    void UpdateCourseState();
    bool UpdateFallAndRecovery(const FRideTuning& Tuning);
    FJumpRequest ConsumeJump(const FRideTuning& Tuning);
    void UpdateRiderPose(const FRideTuning& Tuning, double Steer);
    void UpdateStrike(bool bJump);

    FWheelConstraint WheelConstraint() const;
    void UpdateHeading(const FRideTuning& Tuning, FWheelConstraint Wheels, double Steer);
    double UpdatePedaling(const FRideTuning& Tuning, FWheelConstraint Wheels);
    void IntegrateGroundSpeed(const FRideTuning& Tuning, FWheelConstraint Wheels, double Pedal);
    void MoveWithinBounds(FWheelConstraint Wheels);
    void SettleWheels(bool Pinned);
    bool AdvanceToLanding(const FRideTuning& Tuning);
    bool ResolveLanding(const FRideTuning& Tuning, const RideSurface::FSurface& Surface, double Pitch);

    double CoastRate = .12;
    bool bAlternateSignature = false;
    void AirKey(uint8 Bit, bool Press);
    void AirDirection();
    bool BadLanding() const;
    void UpdateMove(double Steer);
    void FinishMove(bool Success);
    void SnowStep(const FRideTuning& Tuning);
    void ResetRig(ERideRig Rig);
    void SwapRig();
    void UpdateDrive(const FRideTuning& Tuning);

    uint32 Life = 0;
    bool StartFlight(const FRideTuning& Tuning, bool Jump, double Charge);
    void AdvanceFlight(const FRideTuning& Tuning, const RideSurface::FSurface& Surface);
    void ReleaseTail(const FRideTuning& Tuning, double Floor, double Tail, const RideSurface::FSurface& Surface);
    double LandingLimit(const FRideTuning& Tuning, double PitchError) const;
    bool bCoastingFlight = false;
    double LaunchPitch = 0.0;
    double SpawnHeading=0.;
    FVector Spawn = FVector::ZeroVector;
    FRideState State;
    FRideState PreviousState;
    FControls Controls;
    uint64 NextSequence = 1;
    TArray<FRideInputEvent> Events;
    double Origin = 0.0;
    double Blend = 0.0;
    uint64 StepIndex = 0;
    int32 ActiveAttack = 0;
    double TrickDirection = 1.0;

    // INDEX_NONE outside a tentative step. The event queue is read-only
    // until every seat and interaction has completed successfully.
    int32 StagedInputs=INDEX_NONE;

public:
    TOptional<FVector> PendingDestination() const;
    void RebindContacts(const FContactScene& Old,FContactScene& New,TMap<TPair<uint64,uint64>,int32>& Slots);
    void FreezeLiveInputs(double WallTime);

    // A step can overwrite at most one history slot. Keep this journal in
    // preallocated game-thread storage, never copy the eight-second ring.
    class FStepJournal
    {
    public:
        void Stage(FBikeSimulation& Bike);
        void Finish(FBikeSimulation& Bike,bool Commit);
    private:
        FRideState Current,Previous;
        FControls Input;
        FRewindFrame Overwritten;
        FRideTuning Tuning;
        int32 Head,Count,Size,Attack,Captured;
        uint64 Index,Resolved,Consumed,Sequence;
        uint32 LifeNumber;
        double Launch,Direction,Alpha;
        bool Coasting;
    };
};
