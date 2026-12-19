#include "Simulation/Bike/BikeSimulation.h"
#include "SnowContact.h"
#include "World/Collision/ContactScene.h"
#include "World/Terrain/RideSurface.h"

void FBikeSimulation::SnowStep(const FRideTuning& Tuning)
{
    auto& S = State;
    Controls.Attack = 0;
    Controls.bToss = false;
    if (S.SnowRecovery > 0.)
    {
        S.SnowRecovery = FMath::Max(0., S.SnowRecovery - Step);
        Controls.bJumpHeld = Controls.bJumpReleased = false;
        S.Lean = FMath::FInterpTo(S.Lean,0.,Step,6.);
        SnowContact::Ground(S);
        S.Position.Z = S.Support.Height;
        return;
    }
    const double Steer = Controls.Steering();
    S.WeightShift = FMath::FInterpTo(S.WeightShift, Controls.Shift(), Step, 10.);
    const FJumpRequest Jump = ConsumeJump(Tuning);
    S.bDrifting = Controls.bDrift && S.bGrounded;
    S.bSprinting = S.bGrounded && Controls.Pedal > .05 && S.Energy > 0. && Controls.Brake < .1;
    UpdateMove(Steer);
    if (S.bGrounded)
    {
        const auto& Profile = S.Rig == ERideRig::Skis ? SnowHandling::Skis : SnowHandling::Board;
        S.Lean = FMath::FInterpTo(S.Lean,Steer * Profile.MaxLeanDegrees * FMath::Min(S.Speed/350.,1.),Step,8.);
        const double TurnRate = Profile.TurnDegreesPerSecond * (S.bDrifting ? 1.32 : 1.);
        S.Yaw = FMath::UnwindDegrees(S.Yaw + Steer * TurnRate * Step * FMath::Min(S.Speed/260.,1.));
        S.TravelYaw = FMath::UnwindDegrees(S.TravelYaw + FMath::FindDeltaAngleDegrees(S.TravelYaw,S.Yaw)
            * (S.bDrifting ? 2.8 : Profile.Traction) * RideSurface::Properties(S.Position).Grip * Step);
        S.Grade = RideSurface::Support(S.Position).GradeAlong(S.TravelYaw);
        const double Angle = FMath::Atan(S.Grade);
        const double Before = S.Speed;
        const double Push = Controls.Pedal * (S.bSprinting ? (Controls.bSprint ? 495. : 385.) : 225.);
        S.Energy = FMath::Clamp(S.Energy + Step * (S.bSprinting ? -(Controls.bSprint ? .30 : .16) :
            (Controls.Pedal < .05 ? S.CoastRate : 0.)),0.,1.);
        S.Drag = (S.bSnow ? Profile.Resistance : SnowHandling::DryResistance) + FMath::Square(S.Speed)*.000032
            + FMath::Abs(Steer)*(S.bDrifting ? 210. : 45.);
        S.SpeedCap = (S.bSnow ? Profile.SpeedCap : SnowHandling::DrySpeedCap) * FMath::Clamp(1.-FMath::Sin(Angle),.6,1.5);
        S.Speed = FMath::Clamp(S.Speed + Step * FMath::Cos(Angle) * (Push - S.Drag
            - Tuning.Gravity * FMath::Sin(Angle) - SnowHandling::BrakeDeceleration * Controls.Brake),0.,FMath::Max(S.SpeedCap,S.Speed - SnowHandling::OverSpeedDeceleration * Step));
        S.Acceleration = (S.Speed - Before) / Step;
        StartFlight(Tuning, Jump.Released, Jump.Charge);
    }
    S.Position += FRotator(0,S.TravelYaw,0).Vector() * S.Speed * Step;
    const FVector Unbounded = S.Position;
    S.Position.X = FMath::Clamp(S.Position.X, RideSurface::MinX() + 88.,RideSurface::EndX() - 88.);
    S.Position.Y = FMath::Clamp(S.Position.Y,-RideSurface::ExtentY()+90.,RideSurface::ExtentY()-90.);
    if (S.Position != Unbounded) S.Speed = 0.;
    if (S.bGrounded) SnowContact::Ground(S);
    else
    {
        const auto Surface = RideSurface::Support(S.Position);
        AdvanceFlight(Tuning, Surface);
        S.Support.Pitch = LaunchPitch + S.WeightShift*22.;
        S.Support.Roll = FMath::FInterpConstantTo(PreviousState.Support.Roll, S.Lean, Step, 90.);
        SnowContact::Measure(S,true);
        const double Floor = FMath::Max(S.BoardHeight[0], S.BoardHeight[1]);
        ReleaseTail(Tuning, Floor, SnowContact::HalfLength(S.Rig), Surface);
        if (S.Position.Z >= Floor)
        {
            S.BoardHeight[0] = S.BoardHeight[1] = S.Position.Z;
            return;
        }
        const double AirPitch = S.Support.Pitch + S.Flip;
        SnowContact::Ground(S);
        const double PitchError = FMath::Abs(FMath::UnwindDegrees(AirPitch - S.Support.Pitch));
        const double Impact = Surface.ClosingSpeed(S.TravelYaw, S.Speed, S.VerticalSpeed);
        S.LandingStep = StepIndex;
        S.bGrounded = true;
        if (BadLanding() || Impact > LandingLimit(Tuning, PitchError) || PitchError > Tuning.LandingPitchTolerance)
        {
            S.CrashStep = StepIndex;
            S.Speed = 0.;
            S.SnowRecovery = 1.35;
            FinishMove(false);
        }
        else
        {
            const double Grade = Surface.GradeAlong(S.TravelYaw);
            S.Speed = Tuning.RunoutSpeed(S.Speed, S.VerticalSpeed, Grade);
            FinishMove(true);
        }
        S.VerticalSpeed = 0.;
    }
    S.Position.Z = S.Support.Height;
}
