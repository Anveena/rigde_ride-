#include "BikeSimulation.h"
#include "World/Terrain/RideSurface.h"

void FBikeSimulation::ImpactResponse(const FVector& Away, double NormalSpeed, bool bSolid, double LoadScale, const TCHAR* Source, int32 Id)
{
    auto& I = State.Impact;
    const auto& T = ContactTuning;
    const FRotator Heading(0,State.TravelYaw,0);
    const double Into = FMath::Clamp(-FVector::DotProduct(Heading.Vector(), Away), 0., 1.);
    const double Side = Heading.UnrotateVector(Away).Y < 0 ? -1. : 1.;
    const double Angle = FMath::Atan(RideSurface::Support(State.Position).GradeAlong(State.TravelYaw));
    // A descent loads the front end. Bracing aft helps resist going over the bar.
    const double Load = FImpact::FrontLoad(NormalSpeed,Angle,State.WeightShift) * LoadScale;
    const bool Glancing = Into < .58;
    // Held pedal against a post must not retrigger the impact every few steps.
    const bool Persistent = bSolid && I.bPinned && NormalSpeed < 40.
        && FVector::DistSquared2D(State.Position, I.FrontAxle) < 100. * 100.;
    const bool Fresh = !Persistent && (I.Remaining <= 0. || Load > I.Load * 1.35 + 45.);
    if (Fresh)
    {
        I = {};
        I.Step = StepIndex;
        I.Source = Source;
        I.ObjectId = Id;
        I.NormalSpeed = NormalSpeed;
        I.SlopeAngle = FMath::RadiansToDegrees(Angle);
        I.Load = Load;
        I.bPinned = bSolid && !Glancing;
        I.FrontAxle = State.Position + FRotator(State.Support.Pitch,State.Yaw,0).Vector() * BikeContact::HalfBase;
        if (Load >= T.ObstacleFallSpeed || (!State.bGrounded && Load >= T.LiftSpeed))
        {
            I.Kind = Load >= T.EjectionSpeed ? EImpact::Ejection : EImpact::Fall;
            BeginFall(bSolid ? EFallCause::Obstacle : EFallCause::Contact, Side);
            return;
        }
        if (Glancing)
        {
            I.Kind = EImpact::Scrape;
            State.Reaction = Side * FMath::Clamp(.28 + Load / 500., .28, .94);
            I.Duration = .38;
        }
        else if (Load < T.LiftSpeed)
        {
            I.Kind = EImpact::Tap;
            I.Duration = .32;
        }
        else
        {
            I.Kind = EImpact::RearLift;
            const double Strength = FMath::GetMappedRangeValueClamped(
                FVector2D(T.LiftSpeed,T.ObstacleFallSpeed),FVector2D(0.,1.),Load);
            I.Peak = FMath::Lerp(4.,T.MaxImpactPitch,Strength);
            I.Duration = .48 + .34 * Strength;
            I.StartPitch = State.Pitch;
            CancelStrike();
        }
        I.Remaining = I.Duration;
    }
    if (!bSolid) return;
    State.PushVelocity = FVector::VectorPlaneProject(State.PushVelocity,Away);
    if (Into <= 0.) return;
    if (Glancing)
    {
        const FVector Tangent = FVector::VectorPlaneProject(Heading.Vector(),Away);
        State.Speed *= Tangent.Size() * (Fresh ? .94 : 1.);
        State.TravelYaw = Tangent.Rotation().Yaw;
        State.Yaw = FMath::UnwindDegrees(State.Yaw + .68 * FMath::FindDeltaAngleDegrees(State.Yaw,State.TravelYaw));
        MoveAfterContact(Away * .5);
    }
    else
    {
        State.Speed = 0.;
        State.PushVelocity = FVector::ZeroVector;
        State.bSprinting = false;
    }
}

void FBikeSimulation::AdvanceImpact()
{
    auto& I = State.Impact;
    if (I.Remaining <= 0.) return;
    I.Remaining = FMath::Max(0., I.Remaining - Step);
    const double T = 1. - I.Remaining / I.Duration;
    const double Pulse = FMath::Sin(UE_DOUBLE_PI * T);
    I.Compression = I.Kind == EImpact::Tap ? .4 * Pulse : 0.;
    if (I.Kind != EImpact::RearLift) return;

    // Front load, rise of rear axle, gravity return, then a smaller tire rebound.
    const double Rise = FMath::SmoothStep(0., .38, T);
    const double Settle = FMath::SmoothStep(.38, .82, T);
    const double Rebound = FMath::Sin(UE_DOUBLE_PI * FMath::Clamp((T - .82) / .18,0.,1.));
    State.Pitch = I.StartPitch * (1. - Rise) - I.Peak * (Rise - Settle + .065 * Rebound);
    I.Compression = FMath::Sin(UE_DOUBLE_PI * FMath::Min(1.,T / .64)) + .34 * Rebound;
}
