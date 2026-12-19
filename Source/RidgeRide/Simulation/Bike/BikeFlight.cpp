#include "BikeSimulation.h"
#include "World/Terrain/RideSurface.h"
#include "Simulation/Common/SnowContact.h"

bool FBikeSimulation::StartFlight(const FRideTuning& Tuning, bool Jump, double Charge)
{
    if (State.Speed <= 40.) return false;
    double Grade = State.Grade;
    if (!Jump)
    {
        if (State.Speed < Tuning.CrestMinSpeed) return false;
        const FVector Forward = FRotator(0., State.TravelYaw, 0.).Vector();
        auto Sample = [&](double Distance)
        {
            const FVector P = State.Position + Forward * Distance;
            return RideSurface::Support(P);
        };
        // Test the actual face crossing this step. A drop further ahead cannot
        // pull us off a still-supported flat or concave approach.
        if (Sample(State.Speed * Step).GradeAlong(State.TravelYaw) >= Grade - 1.e-5) return false;
        const double Height = Sample(0.).Height;
        // Smooth isolated mesh facets over the trailing half of the footprint.
        const double Tail = State.SnowRig() ? SnowContact::HalfLength(State.Rig) : BikeContact::HalfBase;
        const auto Trailing=Sample(-Tail);
        if (!Trailing.Valid()) return false;
        Grade = (Height - Trailing.Height) / Tail;
        const double T = Tuning.CrestPrediction;
        const double Arc = Height + Grade * State.Speed * T - .5 * Tuning.Gravity * T * T;
        // Preloading the bike lets its wheels follow small undulations. A real lip
        // still launches it. This depends only on rider input and suspension travel.
        const double Clearance = !State.SnowRig() && Controls.bJumpHeld
            ? Tuning.CompressedClearance : Tuning.CrestClearance;
        if (Arc - Sample(State.Speed * T).Height < Clearance) return false;
        if (!State.SnowRig() && Grade > .08)
        {
            // The speed stored by the integrator is horizontal. Project the
            // incoming momentum onto the ramp instead of creating extra energy.
            Grade = FMath::Min(Grade, .52);
            State.Speed /= FMath::Sqrt(1. + Grade*Grade);
        }
    }
    bCoastingFlight = !Jump;
    LaunchPitch = State.Support.Pitch - (State.SnowRig() ? 0. : PreviousState.Pitch);
    State.TakeoffStep = StepIndex;
    Controls.bJumpHeld = false;
    State.RewardTime = State.RejectTime = 0.;
    State.LastRestore = 0.;
    State.FlightGap = 0.;
    State.bHillHold = State.bTucked = false;
    State.bGrounded = State.bDriving = State.bSprinting = State.bDrifting = false;
    State.VerticalSpeed = Grade * State.Speed;
    if (Jump) State.VerticalSpeed += FMath::Lerp(Tuning.MinJumpSpeed, Tuning.MaxJumpSpeed, Charge);
    return true;
}

void FBikeSimulation::AdvanceFlight(const FRideTuning& Tuning, const RideSurface::FSurface& Surface)
{
    State.Position.Z += (State.VerticalSpeed - .5 * Tuning.Gravity * Step) * Step;
    State.VerticalSpeed -= Tuning.Gravity * Step;
    State.Drag = State.Acceleration = 0.;
    if (bCoastingFlight)
    {
        // Look for the first runout along the ballistic arc. Avoid pitching
        // into every gully that passes beneath us. Only the neutral pose turns.
        const FVector Forward = FRotator(0., State.TravelYaw, 0.).Vector();
        double Target = FMath::RadiansToDegrees(FMath::Atan(Surface.GradeAlong(State.Yaw)));
        for (int32 I=1; I<=24; ++I)
        {
            const double Time = I / 24.;
            const FVector P = State.Position + Forward * (State.Speed * Time);
            const auto Ground = RideSurface::Support(P);
            const double Z = P.Z + (State.VerticalSpeed - .5 * Tuning.Gravity * Time) * Time;
            if (Z > Ground.Height) continue;
            Target = FMath::RadiansToDegrees(FMath::Atan(Ground.GradeAlong(State.Yaw)));
            break;
        }
        LaunchPitch = FMath::FInterpConstantTo(LaunchPitch, Target, Step, Tuning.CrestPitchRate);
    }
}

void FBikeSimulation::ReleaseTail(const FRideTuning& Tuning, double Floor, double Tail, const RideSurface::FSurface& Surface)
{
    // The rear contact can still support the rig as its centre clears a lip.
    // Clamp small overlaps without consuming the outgoing velocity. A closing
    // impact, large overlap or a cleared tail always uses normal landing rules.
    if (!bCoastingFlight || State.Position.Z >= Floor) return;
    const double Travel = (StepIndex - State.TakeoffStep) * Step * State.Speed;
    if (Travel < Tail && Floor - State.Position.Z <= Tuning.CrestClearance
        && State.VerticalSpeed > Surface.GradeAlong(State.TravelYaw) * State.Speed)
        State.Position.Z = Floor;
}

double FBikeSimulation::LandingLimit(const FRideTuning& Tuning, double PitchError) const
{
    // Aligned landings can use the full suspension and rider compression.
    const double Alignment = 1. - FMath::SmoothStep(0., Tuning.LandingPitchTolerance * .5, PitchError);
    const double Runout = FMath::SmoothStep(600., 1800., State.Speed);
    return Tuning.HardLandingSpeed * (1. + Tuning.AlignedLandingGain * Alignment * Runout);
}

bool FBikeSimulation::AdvanceToLanding(const FRideTuning& Tuning)
{
    const auto Surface = RideSurface::Support(State.Position);
    AdvanceFlight(Tuning, Surface);
    const double Roll = FMath::FInterpConstantTo(PreviousState.Support.Roll, State.Lean, Step, 90.);
    // Probe the same wheel frame shown by RidgeBike. Preserve the base
    // attitude for interpolation so presentation applies the trick once.
    const double Pitch = LaunchPitch + State.Pitch;
    State.Support = BikeContact::Measure(State.Position, State.Yaw + State.Turn,
        Pitch + State.Flip, Roll + State.TrickPose);
    State.Support.Pitch = Pitch;
    State.Support.Roll = Roll;
    ReleaseTail(Tuning, State.Support.Height, BikeContact::HalfBase, Surface);
    const double Clearance = State.Position.Z - State.Support.Height;
    if (Clearance >= 0.0)
    {
        State.FlightGap = FMath::Max(State.FlightGap, Clearance);
        State.Support.FrontGap += Clearance;
        State.Support.RearGap += Clearance;
        return false;
    }
    return ResolveLanding(Tuning, Surface, Pitch);
}

bool FBikeSimulation::ResolveLanding(const FRideTuning& Tuning, const RideSurface::FSurface& Surface, double Pitch)
{
    State.LandingStep = StepIndex;
    const double Impact = Surface.ClosingSpeed(State.TravelYaw, State.Speed, State.VerticalSpeed);
    const auto Level = BikeContact::Ground(State.Position, State.Yaw, State.Lean, 0);
    State.Pitch = FMath::UnwindDegrees(Pitch + State.Flip - Level.Pitch);
    const double PitchError = FMath::Abs(State.Pitch);
    const double Slip = FMath::Abs(FMath::FindDeltaAngleDegrees(State.TravelYaw, State.Yaw + State.Turn));
    const double Limit = LandingLimit(Tuning, PitchError);
    if (Impact > Limit || PitchError > Tuning.LandingPitchTolerance || Slip > 55.0 || BadLanding())
    {
        State.Grade = Surface.GradeAlong(State.TravelYaw);
        State.Impact = {};
        State.Impact.Load = FMath::Max(Impact / Limit, PitchError / Tuning.LandingPitchTolerance);
        State.Impact.Kind = State.Impact.Load > 1.4 ? EImpact::Ejection : EImpact::Fall;
        State.Impact.Step = StepIndex;
        State.Impact.NormalSpeed = FMath::Max(0.,Impact);
        State.Impact.SlopeAngle = FMath::RadiansToDegrees(FMath::Atan(State.Grade));
        BeginFall(EFallCause::Landing);
        return false;
    }
    // Keep part of the extra downhill speed after compression.
    const double Grade = Surface.GradeAlong(State.TravelYaw);
    State.Speed = Tuning.RunoutSpeed(State.Speed, State.VerticalSpeed, Grade);
    // Use the air pose at first contact, before the support solver
    // can level the frame and turn a one-wheel landing into a perfect one.
    if (!State.TrickFrames && State.FlightGap >= Tuning.CleanDrop && Impact > 0. && Slip <= 12.
        && FMath::Abs(State.Lean) <= 14. && State.LandingBoost <= 0.
        && FMath::Max(State.Support.FrontGap,State.Support.RearGap) <= Tuning.CleanWheelGap)
    {
        State.PerfectStep = StepIndex;
        State.LandingBoost = Tuning.CleanDuration;
        State.Speed += Tuning.CleanSpeedGain;
    }
    FinishMove(true);
    State.bGrounded = true;
    State.TrickTime = State.TrickPose = 0.0;
    State.bTrickCompleted = false;
    return true;
}
