#include "Simulation/Common/SurfaceResponse.h"
#include "BikeSimulation.h"
#include "World/Collision/ContactScene.h"
#include "World/Terrain/RideSurface.h"

bool FBikeSimulation::CatchBank(const FRideTuning& Tuning)
{
    if (State.Speed < Tuning.CrestMinSpeed || State.Support.FrontGap > 2.) return false;
    // The leading tyre must actually be on the rising face. Subtract the
    // local hillside to distinguish a lip from a sustained side slope.
    const FVector P = State.Support.Front;
    const FVector2D Slope = RideSurface::Support(P).Gradient;
    if (Slope.SizeSquared() < .30 * .30) return false;
    auto Height = [&](double X, double Y) { return RideSurface::Support(P+FVector(X,Y,0.),75.).Height; };
    auto HeightDifference = [&](double Radius)
    {
        return FVector2D(Height(Radius, 0.) - Height(-Radius, 0.), Height(0., Radius) - Height(0., -Radius));
    };

    constexpr double HillsideRadiusCm = 135.;
    constexpr double ContactProbeCm = 22.;
    const FVector2D Base = HeightDifference(HillsideRadiusCm);
    if (Base.SizeSquared() > FMath::Square(2. * HillsideRadiusCm)) return false;
    const FVector2D Local = HeightDifference(ContactProbeCm);
    if (Local.SizeSquared() > FMath::Square(3. * ContactProbeCm)) return false;
    const FVector2D Rise = Local / (2. * ContactProbeCm) - Base / (2. * HillsideRadiusCm);
    if (Rise.SizeSquared() < .36 * .36) return false;

    const FVector2D Up = Rise.GetSafeNormal();
    const FVector2D Forward(FRotator(0., State.TravelYaw, 0.).Vector());
    const double Into = Forward | Up;
    if (Into < .05 || Into > .56) return false; // Parallel, retreating or riding up the face.
    const double RiseCm = Height(32. * Up.X, 32. * Up.Y) - Height(-32. * Up.X, -32. * Up.Y);
    if (RiseCm < 23. || RiseCm > 95.) return false;
    const double Side = (Forward ^ Up) > 0. ? 1. : -1.;
    // Lean into a bank reduces lateral clearance. A shallow brush at low
    // speed remains recoverable. Use the existing fixed-step impact response.
    const double Lean = FMath::Clamp(State.Lean * Side / 18., 0., 1.);
    const double NormalSpeed = State.Speed * Into;
    const double Scale = (1. + .24 * Lean / Into) * FMath::Clamp(RiseCm / 36., .6, 1.15)
        * FMath::SmoothStep(Tuning.CrestMinSpeed, 2. * Tuning.CrestMinSpeed, State.Speed);
    if (NormalSpeed * Scale < Tuning.LiftSpeed) return false;
    ImpactResponse(FVector(-Up, 0.), NormalSpeed, true, Scale, TEXT("shoulder"));
    return State.IsDown();
}

FBikeSimulation::FWheelConstraint FBikeSimulation::WheelConstraint() const
{
    const bool Pivoting = State.Impact.Pivoting();
    const bool Pinned = Pivoting && State.Impact.bPinned;
    const bool Blocked = State.Impact.bPinned && State.Speed < 50.
        && FVector::DistSquared2D(State.Position, State.Impact.FrontAxle) < 100. * 100.;
    return {Pivoting, Pinned, Blocked};
}

void FBikeSimulation::UpdateHeading(const FRideTuning& Tuning, FWheelConstraint Wheels, double Steer)
{
    const double Grip = State.bGrounded ? 1.0 : Tuning.AirSteerRatio;
    const double SteerSpeed = FMath::GetMappedRangeValueClamped(FVector2D(0.0, 450.0), FVector2D(0.0, 1.0), State.Speed);
    const double TurnGrip = State.bHillHold ? FMath::Max(.8, SteerSpeed) :
        (Wheels.Blocked && !Wheels.Pinned ? FMath::Max(.45, SteerSpeed) : SteerSpeed);
    const double Steering = Steer * Grip * TurnGrip * (1.0 - .22 * State.WeightShift);
    State.Yaw = FMath::UnwindDegrees(State.Yaw + Steering * Tuning.SteerRate * (State.bDrifting ? 1.27 : 1.0) * Step);
}

double FBikeSimulation::UpdatePedaling(const FRideTuning& Tuning, FWheelConstraint Wheels)
{
    const double Pedal = State.bTucked || Controls.Brake >= .1 ? 0. : (Controls.bSprint ? 1. : Controls.Pedal);
    State.bDriving = State.bGrounded && Pedal > .04 && Wheels.CanDrive();
    const bool Powered = State.bDriving && Controls.bSprint && State.Energy > 0.;
    State.bSprinting = Powered;
    State.Stand = FMath::FInterpConstantTo(State.Stand, Powered ? 1. : 0., Step, 5.);
    if (Powered && !State.bHillHold)
        State.Energy = FMath::Max(0.,State.Energy - Tuning.StaminaDrain * Step);
    else if (!Controls.bSprint && State.bGrounded && !State.bDriving)
        State.Energy = FMath::Min(1.,State.Energy + State.CoastRate * Step);
    return Pedal;
}

void FBikeSimulation::IntegrateGroundSpeed(const FRideTuning& Tuning, FWheelConstraint Wheels, double Pedal)
{
    const double Weight = State.WeightShift;
    const auto StartSurface = RideSurface::Support(State.Position);
    const bool Powered = State.bSprinting;
    const double Traction = (State.bDrifting ? Tuning.DriftTraction : Tuning.GroundTraction)
        * RideSurface::Properties(State.Position).Grip;
    State.TravelYaw = FMath::UnwindDegrees(State.TravelYaw
        + FMath::FindDeltaAngleDegrees(State.TravelYaw, State.Yaw) * Traction * Step);
    const double StartGrade = StartSurface.GradeAlong(State.TravelYaw);
    const double Area = 1.0 + Weight * (Weight < 0 ? Tuning.TuckReduction : Tuning.UprightPenalty);
    State.Grade = StartGrade;
    // Road forces act along the travel tangent. The integrator stores XY speed.
    const double AngleRad = FMath::Atan(StartGrade);
    const double Cos = FMath::Cos(AngleRad), Sin = FMath::Sin(AngleRad);
    const double TractionForce = Pedal * (Tuning.PedalAcceleration + (Powered ? Tuning.StandingAcceleration : 0.))
        - Controls.Brake * Tuning.BrakeDeceleration * (1.0 - 0.14 * Weight)
        - (State.bDrifting ? 100.0 : 0.0);
    State.Drag = (State.bSnow ? 156. : 22.) * Cos + Tuning.AeroDrag * Area * FMath::Square(State.Speed / Cos);
    State.Drag += SurfaceResponse::Drag(State);
    const double Acceleration = Cos * (TractionForce - State.Drag - Tuning.Gravity * Sin);
    const double GradeScale = FMath::Clamp(1. - Sin * Tuning.GradeLimitGain, .45, 1.65);
    State.SpeedCap = (Tuning.TopSpeed * GradeScale + (Powered ? Tuning.StandingSpeed : 0.)
        + (State.bTucked ? Tuning.StandingSpeed : 0.)) * (State.bSnow ? .58 : 1.);
    if (State.LandingBoost > 0.) State.SpeedCap += Tuning.CleanSpeedGain;
    const double Before = State.Speed;
    const double SpeedLimit = FMath::Max(State.SpeedCap, State.Speed - 150.0 * Step);
    State.Speed = Wheels.Pinned ? 0. : FMath::Clamp(State.Speed + Acceleration * Step, 0.0, SpeedLimit);
    // Once momentum runs out, plant a foot and permit a turn across
    // the slope. Hold through the turn until forward motion resumes.
    State.bHillHold = Wheels.CanDrive() && State.Speed < 12. &&
        (State.bHillHold || (StartGrade > .12 && Acceleration < 0. && Controls.Brake < .1));
    if (State.bHillHold && Acceleration <= 0.)
    {
        State.Speed = 0.;
        State.bDriving = State.bSprinting = false;
    }
    State.Acceleration = (State.Speed - Before) / Step;
}

void FBikeSimulation::MoveWithinBounds(FWheelConstraint Wheels)
{
    const double Angle = FMath::DegreesToRadians(State.TravelYaw);
    State.Position.X += (FMath::Cos(Angle) * State.Speed + State.PushVelocity.X) * Step;
    const double TargetY = State.Position.Y + (FMath::Sin(Angle) * State.Speed + State.PushVelocity.Y) * Step;
    State.PushVelocity *= 1.0 - 8.0 * Step;
    const double LaneLimit = RideSurface::ExtentY() - 40.0;
    State.Position.Y = FMath::Clamp(TargetY, -LaneLimit, LaneLimit);
    if (State.Position.Y != TargetY && State.bGrounded)
    {
        State.Speed *= 0.98;
        // Let a planted rider pivot in a corner. Once moving, follow the
        // nearest direction along the edge, including the return trip.
        if (!State.bHillHold)
        {
            const double AlongEdge = FMath::Abs(State.Yaw) > 90. ? FMath::Sign(State.Yaw) * 180. : 0.;
            State.TravelYaw = State.Yaw = FMath::FInterpConstantTo(State.Yaw, AlongEdge, Step, 130.);
        }
    }

    const double MinX = RideSurface::MinX() + 65.;
    const double MaxX = RideSurface::EndX() - 65.;
    if (State.Position.X <= MinX || State.Position.X >= MaxX)
    {
        State.Position.X = FMath::Clamp(State.Position.X, MinX, MaxX);
        State.Speed = State.Acceleration = 0.;
        // At zero speed normal steering has no grip. Plant a foot as on a
        // stalled climb so either steering direction can turn us back in.
        if (State.bGrounded && Wheels.CanDrive())
        {
            State.bHillHold = true;
            State.bDriving = State.bSprinting = State.bDrifting = false;
        }
    }
}

void FBikeSimulation::SettleWheels(bool Pinned)
{
    State.Support = BikeContact::Ground(State.Position, State.Yaw, State.Lean, State.Pitch);
    if (Pinned)
    {
        // Rotate about the supported front axle instead of translating the tire into the trunk.
        const FVector Front = FRotator(State.Support.Pitch, State.Yaw, 0).Vector() * BikeContact::HalfBase;
        State.Position.X = State.Impact.FrontAxle.X - Front.X;
        State.Position.Y = State.Impact.FrontAxle.Y - Front.Y;
        State.Support = BikeContact::Ground(State.Position, State.Yaw, State.Lean, State.Pitch);
    }
    State.Position.Z = State.Support.Height;
    State.VerticalSpeed = 0.0;
}
