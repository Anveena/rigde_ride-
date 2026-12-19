#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"
#include "Vehicles/Bike/BikeMount.h"

#include "Simulation/Bike/BikeInteractions.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "HAL/IConsoleManager.h"

namespace
{
    double Ease(double A, double B, double T) { return FMath::SmoothStep(A,B,T); }

    void Segment(UStaticMeshComponent* Part, const FVector& A, const FVector& B)
    {
        const FVector Axis = B - A;
        Part->SetWorldLocationAndRotation((A + B) * .5, FQuat::FindBetweenNormals(FVector::UpVector, Axis.GetSafeNormal()));
        FVector Scale = Part->GetRelativeScale3D();
        Scale.Z = FMath::Max(.01, Axis.Size() * .01);
        Part->SetRelativeScale3D(Scale);
    }

    FVector Joint(const FVector& Start, const FVector& End, const FVector& Pole, double Length)
    {
        const FVector Delta = End - Start;
        const FVector Bend = FVector::VectorPlaneProject(Pole, Delta.GetSafeNormal()).GetSafeNormal();
        return (Start + End) * .5 + Bend * FMath::Sqrt(FMath::Max(0., Length * Length - .25 * Delta.SizeSquared()));
    }

    FVector ClearGround(FVector P, double Height)
    {
        P.Z = FMath::Max(P.Z, RideSurface::Sample(P.X,P.Y).Height + Height);
        return P;
    }
}

void ARidgeBike::PlaceLeg(int32 Side, const FVector& Socket, const FVector& Foot, const FVector& Pole, FQuat Rotation)
{
    const int32 I = Side < 0 ? 0 : 3;
    const FVector Knee = Joint(Socket, Foot, Pole,43);
    Segment(FootParts[I], Socket, Knee);
    Segment(FootParts[I+1], Knee, Foot);
    FootParts[I+2]->SetWorldLocationAndRotation(Foot, Rotation);
}

void ARidgeBike::AnimateRecovery(const FRideState& From, const FRideState& To, double Blend)
{
    const auto& R = To.Recovery;
    const auto& Before = From.Recovery;
    const bool Same = Before.Phase == R.Phase;
    const double T = Same ? FMath::Lerp(Before.Progress, R.Progress, Blend) : R.Progress;
    const double Fall = R.Phase == ERecovery::Falling ? T : 1.;
    const double Rise = R.Phase == ERecovery::Rising ? T : (R.Phase == ERecovery::Falling ? 0. : 1.);
    const double Lift = R.Phase == ERecovery::Lifting ? T : (R.Phase == ERecovery::Mounting ? 1. : 0.);
    const double Mount = R.Phase == ERecovery::Mounting ? T : 0.;
    const double Separated = Ease(0.,.42,Fall) * (1. - Ease(.55,1.,Mount));
    const double Prone = Ease(.22,.84,Fall) * (1. - Ease(.08,.95,Rise));
    const double Brace = Ease(.04,.35,Fall) * (1. - Ease(.15,.85,Rise));
    const double Bend = Ease(.13,.46,Lift) * (1. - Ease(.46,.95,Lift));
    const double Grab = Ease(.28,.46,Lift);
    const bool Head = R.Cause == EFallCause::Helmet;
    const bool Obstacle = R.Cause == EFallCause::Obstacle;
    const double Rub = Head ? Ease(.05,.52,Rise) * (1. - Ease(.04,.6,Mount)) : 0.;
    const double Gait = FMath::Lerp(Before.Gait, R.Gait, Blend);
    const double Cycle = FMath::Lerp(Before.Stride, R.Stride, Blend);
    const double Swing = FMath::Sin(Cycle) * Gait;
    const FVector Base = From.IsDown() ? FMath::Lerp(Before.Rider, R.Rider, Blend) : R.Rider;
    const double Facing = Same ? FMath::Lerp(Before.Facing, R.Facing, Blend) : R.Facing;
    const FRotator Heading(0, Facing, 0);
    const auto Axis = [&](FVector V) { return Heading.RotateVector(V); };
    const FTransform Frame = BikeVisual->GetComponentTransform();
    const FRiderPose Riding(0,0,0);
    const double Bounce = FMath::Sin(UE_DOUBLE_PI * Fall);
    const double StepOver = FMath::Sin(UE_DOUBLE_PI * Mount);
    const double Vault = (Obstacle || R.Severity > 0.) ? Bounce * (1. + 1.6 * R.Severity) : 0.;
    const double Tumble = R.Severity * Ease(.05,.64,Fall) * (1. - Ease(.64,.98,Fall));
    const double HipZ = 85 - 66 * Prone - 45 * Bend + 3 * FMath::Abs(Swing) + 5 * StepOver + 35 * Vault;
    const FVector OffHip = Base + Axis(FVector(-6 * Bend,0,HipZ));
    const auto MountPose = BikeMount::Pose(Frame,R.Approach,Facing,Mount);
    const FVector Hip = Mount > 0 ? MountPose.Hip : FMath::Lerp(Frame.TransformPosition(Riding.Hip), OffHip, Separated);
    const FRotator Body(-9 - 72 * Prone - 52 * Bend - 10 * Gait - 35 * Vault - 23 * StepOver - 32 * Tumble,
        Facing, (Head ? -11 : 9) * Prone - 7 * Rub + 55 * Tumble);
    const FQuat Spine = FQuat::Slerp(Frame.GetRotation() * Riding.Spine.Quaternion(), Body.Quaternion(), Separated);
    const FVector Up = Spine.RotateVector(FVector::UpVector);
    const FVector Chest = ClearGround(Hip + 30 * Up, 18.);
    const FVector HeadPos = ClearGround(Hip + 60 * Up + Axis(FVector(4,0,6)), 14.);
    Hips->SetWorldLocationAndRotation(Hip, FQuat::Slerp(Heading.Quaternion(),Frame.GetRotation(),1. - Separated));
    Torso->SetWorldLocationAndRotation(Chest, Spine);
    Helmet->SetWorldLocation(HeadPos);


    static const auto* Debug = IConsoleManager::Get().FindConsoleVariable(TEXT("ridge.BikeDebug"));
    const int32 DebugMode = Debug ? Debug->GetInt() : 0;
    for (int32 Side : {-1,1})
    {
        const int32 I = Side < 0 ? 0 : 3;
        const double Stride = Side * Swing;
        const FVector Shoulder = Hip + Up * 46 + Spine.RotateVector(FVector(0,Side*18,0));
        const FVector Grip = Frame.TransformPosition(Riding.Grip(Side));
        FVector Hand = Base + Axis(FVector(7 - 31 * Stride, Side * 28., 74 + 18 * FMath::Abs(Stride)));
        const FVector Plant = Base + Axis(FVector((Obstacle ? 83 : 59) + Side * 6, Side * 29., 7));
        Hand = FMath::Lerp(Hand, Plant, Brace);
        // With a sore helmet the left hand remains free until the bike is upright.
        const FVector Handle = Frame.TransformPosition(Head || Side < 0 ? Riding.Grip(-1) : FVector(40,0,95));
        const FVector Regrip = FMath::Lerp(Handle, Grip, Ease(.28,.74,Mount));
        Hand = FMath::Lerp(Hand, Regrip, Grab);
        if (Side < 0 && Head)
        {
            const double Clock = (DisplayStep() - FMath::Min(DisplayStep(),To.CrashStep) + Blend) * FBikeSimulation::Step;
            Hand = FMath::Lerp(Hand, HeadPos + Axis(FVector(4 * FMath::Sin(Clock*12),-14,6+3*FMath::Cos(Clock*12))), Rub);
        }
        Hand = ClearGround(FMath::Lerp(Grip, Hand, Separated), 7.);
        // Do not plant until the hands can reach the ground. Limit extension
        // during the vault, while rising and when approaching from the far side.
        Hand = Shoulder + (Hand - Shoulder).GetClampedToMaxSize(64.);
        const FVector Elbow = ClearGround(Joint(Shoulder, Hand, Axis(FVector(-.7,Side*.85,-.45)),32), 7.);
        Segment(ArmParts[I], Shoulder, Elbow);
        Segment(ArmParts[I+1], Elbow, Hand);
        ArmParts[I+2]->SetWorldLocation(Hand);

        const FVector Socket = Hip + Hips->GetComponentQuat().RotateVector(FVector(0,Side * 11,0));
        const double FootRise = Gait * FMath::Max(0., -Side * FMath::Cos(Cycle)) * 26.;
        FVector Foot = Base + Axis(FVector(34 * Stride - 74 * Prone - 10 * Bend - 24 * Tumble,
            Side * (13 + 7 * Prone + 17 * Tumble), 0));
        Foot.Z = RideSurface::Sample(Foot.X,Foot.Y).Height + 6 + FootRise + Vault * 57;
        const FVector Pedal = Frame.TransformPosition(BikeMount::Pedal(Side));
        Foot = Mount > 0 ? (Side < 0 ? MountPose.Left : MountPose.Right) : FMath::Lerp(Pedal, Foot, Separated);
        const double Over = Side > 0 ? MountPose.Swing : 0.;
        const double Planted = Mount > 0 ? (Side < 0 ? Ease(.02,.26,Mount) : Ease(.26,.97,Mount)) : 1. - Separated;
        const FQuat Boot = FQuat::Slerp(BikeMount::GroundRotation(Foot,Heading.Vector()),Frame.GetRotation(),Planted)
            * FRotator(-26 * Over, 18 * Over, 28 * Over).Quaternion();
        if (Planted < 1.) Foot = BikeMount::ClearSole(Foot,Boot);
        const FVector Pole = FMath::Lerp(Axis(FVector(1,Side*.32,.45)),Frame.TransformVector(FVector(1,Side*.32,.45)),Planted);
        PlaceLeg(Side,Socket,Foot,Pole + Axis(FVector(-.75,1.45,-.83) * Over),Boot);
        if (DebugMode)
        {
            DrawDebugPoint(GetWorld(), Foot, 9, FColor::White,false,-1,1);
            DrawDebugPoint(GetWorld(), Pedal, 7, FColor::Cyan,false,-1,1);
            DrawDebugPoint(GetWorld(), Frame.TransformPosition(BikeMount::Seat()), 7, FColor::Yellow,false,-1,1);
            DrawDebugPoint(GetWorld(), Hand, 9, FColor::White, false,-1,1);
            DrawDebugPoint(GetWorld(), Grip, 7, FColor::Cyan, false,-1,1);
            DrawDebugPoint(GetWorld(), Elbow, 7, FColor::Orange, false,-1,1);
        }
    }
    if (DebugMode)
    {
        DrawDebugCircle(GetWorld(), To.Position + FVector(0,0,6), Tuning.PickupRadius, 48, FColor::Green,
            false,-1,1,1,FVector::ForwardVector,FVector::RightVector,false);
    }

    // Stay behind the runner, retaining the same camera-relative input axes.
    const FVector Relative = GetActorTransform().InverseTransformPosition(Base);
    const double Follow = Ease(0.,.8,Fall) * (1. - Ease(.35,1.,Mount));
    const FVector Focus = Relative + FVector(0,0,78);
    if (DebugMode == 2)
    {
        PlaceCamera(Focus,Focus + FVector(0,-310,75), FRotator(-13.6,90,0));
        return;
    }
    const FVector Offset = FMath::Lerp(FVector(-487,0,227), Focus + FVector(-335,-65,160), Follow);
    const FRotator Angle = FMath::Lerp(FRotator(-13,0,0), FRotator(-23,10,0), Follow);
    const double ShowLegs = Ease(.65,1.,Lift) * (1. - Ease(.72,1.,Mount));
    const FVector Eye = FMath::Lerp(Offset,FVector(-258,-156,158),ShowLegs);
    FRotator View = FMath::Lerp(Angle,FRotator(-15,26,0),ShowLegs);
    const FVector Arm = Eye - Focus;
    FRotator Orbit = (-Arm).Rotation();
    const double Pitch = FMath::Clamp(Orbit.Pitch + LookOffset.Y, -85., 45.);
    View.Pitch += Pitch - Orbit.Pitch;
    View.Yaw += LookOffset.X;
    Orbit.Pitch = Pitch;
    Orbit.Yaw += LookOffset.X;
    PlaceCamera(Focus, Focus - Orbit.Vector() * Arm.Size(), View);
}
