#include "BikeSimulation.h"
#include "World/Terrain/RideSurface.h"

namespace
{
    void OnSlope(FVector& P)
    {
        P.X = FMath::Clamp(P.X, RideSurface::MinX() + 65., RideSurface::EndX() - 65.);
        P.Y = FMath::Clamp(P.Y, -RideSurface::ExtentY() + 40., RideSurface::ExtentY() - 40.);
        P.Z = RideSurface::Support(P).Height;
    }

    FVector LiftOffset(const FRotator& Heading, double Lift)
    {
        return Heading.RotateVector(FVector(11., -98. + 42. * Lift, 0.));
    }

    // Shorten the original slide on the terrain, including its vertical drop.
    FVector LimitTravel(FVector Origin, FVector Delta, double Limit)
    {
        FVector End = Origin + Delta;
        OnSlope(End);
        if (FVector::Dist(Origin,End) <= Limit) return Delta;
        double Lo = 0., Hi = 1.;
        for (int32 I=0; I<12; ++I)
        {
            const double T = (Lo+Hi)*.5;
            FVector P = Origin + Delta*T;
            OnSlope(P);
            if (FVector::Dist(Origin,P) <= Limit) Lo = T;
            else Hi = T;
        }
        return Delta*Lo;
    }

}

void FBikeSimulation::BeginFall(EFallCause Cause, double Deflect)
{
    if (State.IsDown()) return;
    if (State.Impact.Step != StepIndex) State.Impact = {};
    FinishMove(false);
    State.bDriving = State.bHillHold = State.bTucked = false;
    State.LandingBoost = 0.;
    State.Stand = State.CrankAngle = State.Cadence = State.DrivenDistance = 0.;
    State.CrashStep = StepIndex;
    State.CombatTier = FMath::Max(0, State.CombatTier - 1);
    CancelStrike();
    State.Strike = State.Reaction = State.WeightShift = State.JumpCharge = 0;
    State.TrickPose = State.TrickTime = State.FeedbackTime = 0;
    State.bDrifting = State.bSprinting = State.bTossPressed = false;
    State.bGrounded = true;
    State.PushVelocity = FVector::ZeroVector;
    State.Toss = {};
    State.Stability = 0;
    State.Recovery = {};
    auto& R = State.Recovery;
    R.Phase = ERecovery::Falling;
    R.Cause = Cause;
    R.Facing = State.Yaw;
    R.Origin = State.Position;
    OnSlope(R.Origin);
    R.Rider = R.Origin;
    const FRotator Heading(0, State.Yaw, 0);
    const bool Solid = Cause == EFallCause::Obstacle;
    const bool Ejected = State.Impact.Kind == EImpact::Ejection;
    R.Severity = Ejected ? FMath::Clamp(.55 + .4 * (State.Speed / ContactTuning.EjectionSpeed - 1.),.55,1.) : 0.;
    const double Slope = FMath::Sin(FMath::Atan(State.Grade));
    const double Carry = FMath::Clamp(1. - .85 * Slope, .6, 1.45);
    const double Slide = FMath::Min(175., State.Speed * .13);
    R.Slide = Heading.RotateVector(Solid
        ? FVector(-Slide * .45, Deflect * (125. + .4 * Slide), 0)
        : FVector(205. + Slide * Carry, 32, 0));
    R.RiderSlide = Heading.RotateVector(Solid
        ? FVector(Ejected ? (245. + 245. * R.Severity) * Carry : -210. - .35 * Slide,
            Deflect * (Ejected ? 220. : 90.),0)
        : FVector(-70. - 130. * R.Severity, -64. - 80. * R.Severity,0));
    if (Cause == EFallCause::Landing)
    {
        // Retain the incoming line. A straight landing has no lateral impulse
        // to throw the rider and bike in opposite directions.
        const FRotator Travel(0., State.TravelYaw, 0.);
        const double Slip = FMath::FindDeltaAngleDegrees(State.TravelYaw, State.Yaw);
        const double Side = FMath::Clamp((State.Lean + Slip) / 35., -1., 1.);
        R.Slide = Travel.RotateVector(FVector(205. + Slide * Carry, 36. * Side, 0.));
        R.RiderSlide = Travel.RotateVector(FVector(40. * Carry, -(70. + 90. * R.Severity) * Side, 0.));
    }
    // Leave room on the left for the rider to stand up the bike. Move the
    // slide endpoint inwards instead of snapping either body during pickup.
    const FVector Beside = R.Origin + R.Slide + LiftOffset(Heading, 0.);
    FVector Inside = Beside;
    OnSlope(Inside);
    R.Slide += FVector(Inside.X - Beside.X, Inside.Y - Beside.Y, 0.);
    const auto Surface = RideSurface::Support(R.Origin);
    R.bSteep = Surface.Gradient.Size() >= ContactTuning.SteepGrade;
    if (R.bSteep)
    {
        R.Slide = LimitTravel(R.Origin,R.Slide,ContactTuning.SlideLimit);
        R.RiderSlide = LimitTravel(R.Origin,R.RiderSlide,ContactTuning.SlideLimit);
    }
    State.Speed = State.VerticalSpeed = State.Drag = State.Acceleration = 0;
    State.Pitch = State.Lean = 0;
    State.Support = BikeContact::Ground(State.Position, State.Yaw, 0., 0.);
    State.Position.Z = State.Support.Height;
    State.TravelYaw = State.Yaw;
    State.bTrickCompleted = false;
}

void FBikeSimulation::UpdateRecovery(const FRideTuning& Tuning)
{
    auto& R = State.Recovery;
    const FRotator Heading(0, State.Yaw, 0);
    const bool bObstacle = R.Cause == EFallCause::Obstacle;
    auto Enter = [&](ERecovery Next)
    {
        R.Phase = Next;
        R.Frames = 0;
        R.Progress = 0;
    };
    auto Animate = [&](int32 Duration)
    {
        R.Progress = FMath::Min(1., double(++R.Frames) / Duration);
        return R.Progress >= 1.;
    };
    State.AttackCooldown = FMath::Max(0., State.AttackCooldown - Step);
    State.ContactTime = 0;
    Controls.bJumpHeld = Controls.bJumpReleased = Controls.bToss = false;
    Controls.Attack = 0;
    if (R.Phase == ERecovery::Falling)
    {
        const bool bDone = Animate((bObstacle ? 88 : 74) + FMath::RoundToInt(58. * R.Severity));
        const double Travel = 1. - FMath::Square(1. - R.Progress);
        State.Position = R.Origin + R.Slide * Travel;
        OnSlope(State.Position);
        const double RiderTravel = R.Severity > 0. ? FMath::SmoothStep(0.,1.,R.Progress) : Travel;
        R.Rider = R.Origin + R.RiderSlide * RiderTravel;
        // Clear the post laterally before carrying the rider past it.
        if (bObstacle && R.Severity > 0.)
        {
            const FVector Right = Heading.RotateVector(FVector::RightVector);
            R.Rider += Right * FVector::DotProduct(Right,R.RiderSlide) *
                (FMath::SmoothStep(0.,.36,R.Progress) - RiderTravel);
        }
        OnSlope(R.Rider);
        State.Lean = -68. * FMath::SmoothStep(0., .84, R.Progress);
        if (bDone) Enter(ERecovery::Rising);
    }
    else if (R.Phase == ERecovery::Rising)
    {
        if (Animate(90 + FMath::RoundToInt(64. * R.Severity))) Enter(ERecovery::Running);
    }
    else if (R.Phase == ERecovery::Running)
    {
        const FVector Input(Controls.Pedal - Controls.Brake - Controls.Weight,
            Controls.Right - Controls.Left + Controls.Steer, 0);
        FVector Motion = Heading.RotateVector(Input.GetClampedToMaxSize(1.));
        if (R.bSteep && !Motion.IsNearlyZero())
        {
            const FVector Toward = (State.Position-R.Rider).GetSafeNormal2D();
            const double Aim = FVector::DotProduct(Motion.GetSafeNormal(), Toward);
            const double Help = .8 * FMath::SmoothStep(.15,.8,Aim);
            Motion = FMath::Lerp(Motion,Toward*Motion.Size(),Help);
        }
        R.Gait = FMath::FInterpConstantTo(R.Gait, Motion.Size(), Step, 10.);
        const double Gradient = RideSurface::Support(R.Rider).GradeAlong(Motion.Rotation().Yaw);
        const double Pace = Tuning.RunSpeed * FMath::Clamp(1. - .65 * FMath::Sin(FMath::Atan(Gradient)), .6, 1.2);
        const double Distance = Motion.Size() * Pace * Step;
        if (Distance > .01)
        {
            R.Facing += FMath::Clamp(FMath::FindDeltaAngleDegrees(R.Facing, Motion.Rotation().Yaw), -7., 7.);
            R.Stride += Distance * UE_DOUBLE_PI / 105.;
            R.Rider += Motion * Pace * Step;
            OnSlope(R.Rider);
        }
        if ((R.bSteep ? FVector::Dist(R.Rider,State.Position) : FVector::Dist2D(R.Rider, State.Position)) <= Tuning.PickupRadius)
        {
            R.Approach = R.Rider;
            R.PickupStep = StepIndex;
            Enter(ERecovery::Lifting);
        }
    }
    else if (R.Phase == ERecovery::Lifting)
    {
        const bool bDone = Animate(150);
        const double Approach = FMath::SmoothStep(0., .32, R.Progress);
        const double Lift = FMath::SmoothStep(.46, .92, R.Progress);
        R.Facing += FMath::Clamp(FMath::FindDeltaAngleDegrees(R.Facing, State.Yaw), -6., 6.);
        const FVector Beside = State.Position + LiftOffset(Heading, Lift);
        R.Rider = FMath::Lerp(R.Approach, Beside, Approach);
        OnSlope(R.Rider);
        // Finish the last running step as the rider slows to lift the bike.
        R.Gait = FMath::FInterpConstantTo(R.Gait, 0., Step, 10.);
        State.Lean = -68. * (1. - Lift);
        if (bDone)
        {
            R.Approach = R.Rider;
            Enter(ERecovery::Mounting);
        }
    }
    else if (R.Phase == ERecovery::Mounting)
    {
        const bool bDone = Animate(120);
        R.Rider = FMath::Lerp(R.Approach, State.Position, FMath::SmoothStep(.15, .9, R.Progress));
        OnSlope(R.Rider);
        if (bDone)
        {
            R.MountedStep = StepIndex;
            State.Stability = 100.;
            State.Impact = {};
            Enter(ERecovery::Riding);
        }
    }
    if (R.Phase != ERecovery::Running)
    {
        State.Support = BikeContact::Ground(State.Position, State.Yaw, State.Lean, 0.);
        State.Position.Z = State.Support.Height;
        // Measure against the leaned frame, not just the terrain beneath it.
        // Never pull the player back during free running.
        if (R.bSteep && (R.Phase == ERecovery::Falling || R.Phase == ERecovery::Rising))
        {
            const FVector Gap = R.Rider - State.Position;
            R.Rider = State.Position + LimitTravel(State.Position, FVector(Gap.X,Gap.Y,0.), Tuning.SeparationLimit);
            OnSlope(R.Rider);
        }
    }
}
