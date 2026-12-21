#pragma once

#include "BikeSimulation.h"

// Shared proxy landmarks, in the local space of BikeVisual.
struct FRiderPose
{
    FRiderPose(double Shift, double Charge, double Reaction, double Stand = 0., double Crank = 0.,
        EAirMove Move = EAirMove::Roll, double Style = 0., double InPhase = 0.);
    EAirMove Move;
    double Style, Phase;
    FVector Boot(int32 Side, double Crank) const;
    FVector Hip;
    FRotator Spine;
    FVector Up;
    FVector Shoulder(int32 Side) const;
    static FVector Grip(int32 Side) { return FVector(40, 30 * Side, 95); }
    FVector Hand(int32 Side, double Strike, double Toss = 0.) const;
    FVector Helmet() const { return Hip + Up * 60 + FVector(4, 0, 6); }
};

struct FRideCapsule
{
    FVector Start;
    FVector End;
    double Radius;
    bool bSolid = false;
    const TCHAR* Source = TEXT("post");
    int32 ObjectId = INDEX_NONE;
};

struct FRideBounds
{
    explicit FRideBounds(const FRideState& Bike);
    FRideCapsule Wheels;
    FRideCapsule Bar;
    FRideCapsule Body;
    FRideCapsule Reach(int32 Side) const;
    FVector Axle(int32 Side) const { return Frame.TransformPosition(FVector(Side * BikeContact::HalfBase,0,BikeContact::Radius)); }
    FVector Helmet() const { return Frame.TransformPosition(Pose.Helmet()); }
    FVector TossHand() const { return Frame.TransformPosition(Pose.Hand(1, 0, 1)); }

private:
    FRiderPose Pose;
    FTransform Frame;
};

// Optional committed-step audit. Within a round and step, emission order
// supplies a deterministic sequence independent of seat or storage order.
enum class ERideInteraction : uint8 { Contact, Strike, Lock, Release, Hit, Blocked, OutOfRange, Lost };
struct FRideInteraction
{
    ERideInteraction Kind;
    uint64 Actor;
    uint64 Target;
};

class FBikeInteractions
{
public:
    // Called once after all riders finish the same fixed step.
    static constexpr double TossRange = 1200.;
    static bool Order(TArrayView<FBikeSimulation*> Bikes);
    static void RetireTarget(FBikeSimulation& Owner,FRideIdentity Departed);
    static void Resolve(TArrayView<FBikeSimulation*> Bikes, TConstArrayView<FRideCapsule> Branches = {},
        TArray<FRideInteraction>* Events = nullptr);
    static bool InReach(const FRideState& Attacker, const FRideState& Target, int32 Side);

private:
    static void ResolveTosses(TArrayView<FBikeSimulation*> Bikes, TConstArrayView<FRideCapsule> Branches,
        TArray<FRideInteraction>* Events);
    static bool Separate(FBikeSimulation& A, FBikeSimulation& B);
};
