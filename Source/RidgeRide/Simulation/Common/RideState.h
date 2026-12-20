#pragma once

#include "RideSupport.h"
#include "Gameplay/Tricks/RideStyle.h"

enum class ETossPhase : uint8 { Idle, Locked, Flying, Hit, Blocked, OutOfRange, Lost };

struct FTossState
{
    ETossPhase Phase = ETossPhase::Idle;
    int32 Target = INDEX_NONE; // Transient zero-based HUD label. Never used to address a rider.
    uint64 TargetPlayer = 0;
    uint32 TargetGeneration = 0;
    uint32 TargetLife = 0;
    uint64 LockStep = 0;
    uint64 ReleaseStep = 0;
    uint64 EndStep = 0;
    int32 FlightSteps = 0;
    double Range = 0;
    double HandPose = 0;
    FVector Start = FVector::ZeroVector;
    FVector Location = FVector::ZeroVector;
    FVector Marker = FVector::ZeroVector;

    bool Active() const { return Phase == ETossPhase::Locked || Phase == ETossPhase::Flying; }
};

enum class EFallCause : uint8 { Landing, Contact, Helmet, Obstacle };
enum class ERecovery : uint8 { Riding, Falling, Rising, Running, Lifting, Mounting };

enum class EImpact : uint8 { None, Tap, Scrape, RearLift, Fall, Ejection };

struct FImpact
{
    EImpact Kind = EImpact::None;
    const TCHAR* Source = TEXT("solid");
    int32 ObjectId = INDEX_NONE;
    uint64 Step = 0;
    double NormalSpeed = 0.;
    double SlopeAngle = 0.;
    double Load = 0.;
    double Peak = 0.;
    double Compression = 0.;
    double Remaining = 0.;
    double Duration = 0.;
    double StartPitch = 0.;
    bool bPinned = false;
    FVector FrontAxle = FVector::ZeroVector;
    static double FrontLoad(double Closing, double SlopeRadians, double Shift)
    {
        return Closing * FMath::Clamp(1. - .8 * FMath::Sin(SlopeRadians) - .19 * Shift, .5, 1.6);
    }
    bool Pivoting() const { return Kind == EImpact::RearLift && Remaining > 0.; }
};

struct FRecovery
{
    ERecovery Phase = ERecovery::Riding;
    EFallCause Cause = EFallCause::Landing;
    FVector Rider = FVector::ZeroVector;
    FVector Origin = FVector::ZeroVector;
    FVector Slide = FVector::ZeroVector;
    FVector RiderSlide = FVector::ZeroVector;
    double Severity = 0.;
    bool bSteep = false;
    FVector Approach = FVector::ZeroVector;
    double Facing = 0;
    double Stride = 0;
    double Gait = 0;
    double Progress = 0;
    int32 Frames = 0;
    uint64 PickupStep = 0;
    uint64 MountedStep = 0;
};

// One fixed-step snapshot for all rigs. Positions in cm, velocities in cm/s, angles in degrees.
struct FRideState
{
    ERideRig Rig = ERideRig::Bike;
    int32 ParkStation = 0;
    ERideRig ReserveRig = ERideRig::Bike; // Bike means no snow equipment in the race loadout.
    bool bMixedCourse = false;
    bool bSnow = false;
    bool bGoofy = false;
    bool bTrickCompleted = false;
    uint64 SwapStep = 0;
    uint8 InputChord = 0;
    bool bExtended = false;
    bool bHolding = false;
    int32 HeldFrames = 0;
    int32 PendingScore = 0;
    int32 ComboCount = 0;
    int32 LastCombo = 0;
    int32 LastPoints = 0;
    int32 Meter = 0;
    int32 PreviousCode = -1;
    int32 Repeats = 0;
    double RejectTime = 0.;
    double CoastRate = .12;
    bool CanSwap() const
    {
        return (bMixedCourse || ReserveRig != ERideRig::Bike) && !IsDown() && SnowRecovery <= 0. && !InputChord && !TrickFrames && !bTrickCompleted;
    }
    bool SnowRig() const { return Rig != ERideRig::Bike; }
    int32 Current = 0;
    int32 TrickFrames = 0;
    double Style = 0.;
    double Turn = 0.;
    double Flip = 0.;
    double RewardTime = 0.;
    double LastRestore = 0.;
    double Stand = 0.;
    bool bDriving = false;
    double WheelAngle = 0.;
    double CrankAngle = 0.;
    double Cadence = 0.;
    double DrivenDistance = 0.;
    double SnowRecovery = 0.;
    double BoardHeight[2] = {};
    double MovePhase() const { return TrickFrames ? 1. + double(HeldFrames-TrickFrames)/Move().Steps : 0.; }
    bool bAlternateSignature = false;
    const RideStyle::FMove& Move() const
    {
        const auto& Base = RideStyle::List(Rig)[Current];
        if (!bAlternateSignature || Base.Code!=31) return Base;
        static const RideStyle::FMove Alternate[] = {
            {EAirMove::Hart,TEXT("Inverted Hart"),110,600,31},
            {EAirMove::Rocket,TEXT("Rocket Cork"),110,600,31},
            {EAirMove::Daffy,TEXT("Daffy Cork"),110,600,31}
        };
        return Alternate[int32(Rig)];
    }

    FVector Position = FVector::ZeroVector;
    double Yaw = 0.0;
    double TravelYaw = 0.0;
    double Speed = 0.0;
    double VerticalSpeed = 0.0;
    FRecovery Recovery;
    FImpact Impact;
    struct FObjectHit
    {
        int32 Body=INDEX_NONE;
        uint64 Step=0;
        FName Part;
        FVector Point=FVector::ZeroVector, Normal=FVector::ZeroVector;
        double Magnitude=0.;
    } WorldHit;
    bool IsDown() const { return Recovery.Phase != ERecovery::Riding; }
    double Grade = 0;
    double SpeedCap = 0;
    double Acceleration = 0;
    double Pitch = 0.0; // Relative to two-wheel support, or takeoff slope in flight
    double WeightShift = 0.0; // positive aft
    double Drag = 0.0;
    FRideSupport Support;
    uint64 TakeoffStep = 0;
    uint64 LandingStep = 0;
    uint64 CrashStep = 0;
    double Lean = 0.0;
    double Energy = 1.0;
    double JumpCharge = 0.0;
    double TrickTime = 0.0;
    double TrickPose = 0.0;
    double AttackWindup = 0.0;
    double AttackCooldown = 0.0;
    FTossState Toss;
    uint32 Life = 0;
    bool bTossPressed = false;
    double Stability = 100.0;
    double Strike = 0.0; // signed hand extension, -left / +right
    double FeedbackTime = 0.0;
    double ContactTime = 0.0;
    double Reaction = 0.0;
    FVector PushVelocity = FVector::ZeroVector;
    uint64 HitStep = 0;
    uint64 ContactStep = 0;
    int32 Hits = 0;
    int32 Contacts = 0;
    bool bHitConfirmed = false;
    int32 TrickScore = 0;
    int32 AttackSide = 0;
    int32 CombatTier = 0;
    bool bGrounded = true;
    bool bDrifting = false;
    bool bSprinting = false;
    bool bTucked = false;
    bool bAtGate = false;
    bool bHillHold = false;
    double FootPlant = 0.;
    double FlightGap = 0.;
    double LandingBoost = 0.;
    uint64 PerfectStep = 0;
    int32 TrailFeature = -1;
    int32 TrailHits = 0;
    double TrailContactTime = 0.;
};
