#include "RideStyle.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/RideSurface.h"
#include "Simulation/Common/SnowContact.h"

void FBikeSimulation::ResetRig(ERideRig Rig)
{
    HistoryHead = HistoryCount = 0;
    Controls.bRewind = false;
    const ERideRig ReserveRig = State.ReserveRig;
    const bool Mixed = State.bMixedCourse;
    const bool Goofy = State.bGoofy;
    const int32 Station=State.ParkStation;
    State = FRideState{};
    State.ReserveRig = ReserveRig;
    State.ParkStation=Station;
    State.Life = ++Life;
    State.Position = Spawn;
    State.bAtGate=StartGate;
    State.Yaw=State.TravelYaw=SpawnHeading;
    State.Rig = Rig;
    State.CoastRate = CoastRate;
    State.bAlternateSignature = bAlternateSignature;
    Controls.Combo = Controls.Ready = 0;
    Controls.Flick = Controls.Axis = 0;
    State.bMixedCourse = Mixed;
    State.bGoofy = Goofy;
    if (UseStations) RideSurface::AdjustStation(State.Position,Station,State.SnowRig());
    State.bSnow = RideSurface::Snow(State.Position,Mixed);
    if (State.SnowRig()) SnowContact::Ground(State);
    else State.Support = BikeContact::Ground(State.Position, State.Yaw, 0, 0);
    State.Position.Z = State.Support.Height;
    PreviousState = State;
    State.bTrickCompleted = false;
    ActiveAttack = 0;
}

void FBikeSimulation::SwapRig()
{
    // Same rider, same life and trajectory. Only the support and pose change.
    // Free practice cycles all rigs. A race alternates only the two equipped items.
    State.Rig = State.ReserveRig == ERideRig::Bike ? ERideRig((int32(State.Rig)+1) % 3)
        : State.SnowRig() ? ERideRig::Bike : State.ReserveRig;
    State.Current = 0;
    State.SwapStep = StepIndex;
    State.bTucked = State.bHillHold = false;
    State.FlightGap = State.LandingBoost = 0.;
    State.RewardTime = 0.;
    State.Stand = State.Pitch = State.Cadence = 0.;
    State.bDriving = State.bSprinting = State.bDrifting = false;
    State.Impact = {};
    State.Support = {};
    if (State.bGrounded)
    {
        if (State.SnowRig()) SnowContact::Ground(State);
        else State.Support = BikeContact::Ground(State.Position,State.Yaw,State.Lean,0.);
        State.Position.Z = State.Support.Height;
    }
    else
    {
        State.Support.Pitch = LaunchPitch;
        State.Support.Roll = State.Lean;
        State.BoardHeight[0] = State.BoardHeight[1] = State.Position.Z;
    }
    // No interpolation between unrelated binding and pedal frames.
    PreviousState = State;
}

void FBikeSimulation::AirKey(uint8 Bit, bool Press)
{
    auto& C = Controls;
    if (bool(C.Held & Bit) == Press) return;
    if (Press) C.Held |= Bit;
    else C.Held &= ~Bit;
    if (State.bGrounded || State.IsDown() || State.SnowRecovery>0.) return;

    if (State.TrickFrames)
    {
        // Y after entry extends the current pose. Y during entry is part
        // of the button chord and selects a different move.
        const auto Code = State.Move().Code;
        if (Bit==16 && Press && Code<16 && (C.Held & Code)==Code && !State.bExtended)
        {
            State.bExtended = true;
        }
        return;
    }
    if (C.Ready) return;
    if (Press)
    {
        if (!C.Combo)
        {
            C.Window = StepIndex;
            C.Axis = C.Flick = 0;
        }
        if (StepIndex-C.Window <= 10) C.Combo |= Bit;
    }
    else if (C.Combo & Bit)
    {
        // A chord must overlap. The first release seals it, even when
        // several events arrive in a single render frame.
        C.Ready = C.Combo;
        if (C.Combo==8 && C.Flick>=64 && StepIndex-C.Window<=40) C.Ready = uint8(C.Flick);
        C.Combo = 0;
    }
}

void FBikeSimulation::AirDirection()
{
    auto& C = Controls;
    if (C.Combo!=8 || StepIndex-C.Window>40 || C.Flick>=64) return;
    const double X = C.Steer+C.Right-C.Left, Y = C.Weight+C.Back-C.Forward;
    if (FMath::Max(FMath::Abs(X),FMath::Abs(Y)) < .65) return;
    const int32 Dir = FMath::Abs(X)>FMath::Abs(Y) ? (X<0 ? -1 : 1) : (Y<0 ? -2 : 2);
    if (Dir==-C.Axis) C.Flick = FMath::Abs(Dir)==1 ? 64 : Dir>0 ? 65 : 66;
    C.Axis = Dir;
}

void FBikeSimulation::UpdateMove(double Steer)
{
    auto& C = Controls;
    if (State.bGrounded) return;
    if (C.Combo && StepIndex-C.Window >= (C.Combo==8 ? 40u : 10u))
    {
        C.Ready = C.Combo;
        C.Combo = 0;
    }
    State.InputChord = C.Combo;
    if (C.Ready)
    {
        const int32 Index = RideStyle::Find(State.Rig,C.Ready);
        if (Index==INDEX_NONE || (C.Ready==31 && State.Meter<300))
            State.RejectTime = .4;
        else
        {
            if (C.Ready==31) State.Meter = 0;
            State.Current = Index;
            State.TrickFrames = State.Move().Steps;
            State.bTrickCompleted = State.bExtended = false;
            State.HeldFrames = 0;
            State.RejectTime = 0.;
            TrickDirection = C.Ready==64 ? FMath::Sign(double(C.Axis)) : Steer<-.1 ? -1. : 1.;
        }
        C.Ready = 0;
    }
    if (!State.TrickFrames) return;
    const auto& Move = State.Move();
    const uint8 Code = Move.Code;
    const bool Rotation = Code>=40 || Code==31 || (State.SnowRig() && (Code&16));
    const bool Hold = !Rotation && (C.Held & Code)==Code;
    State.bHolding = State.TrickFrames==Move.Steps/2 && (Hold || (State.bExtended && State.HeldFrames<12));
    if (State.bHolding) ++State.HeldFrames;
    else --State.TrickFrames;
    State.TrickTime = State.TrickFrames * Step;
    const double T = 1. - double(State.TrickFrames) / Move.Steps;
    const double Spin = FMath::SmoothStep(0.,1.,T) * 360.;
    State.Style = FMath::SmoothStep(0.,.36,T) * (1. - FMath::SmoothStep(.62,1.,T));
    State.Flip = State.Turn = State.TrickPose = 0.;
    switch (Move.Id)
    {
    case EAirMove::Roll: State.TrickPose = TrickDirection * Spin; break;
    case EAirMove::Table: State.TrickPose = TrickDirection * State.Style * 62.; break;
    case EAirMove::Spin: State.Turn = TrickDirection * Spin; break;
    case EAirMove::FrontFlip: State.Flip = -Spin; break;
    case EAirMove::BackFlip: State.Flip = Spin; break;
    case EAirMove::Shifty: State.Turn = TrickDirection * 68. * State.Style; break;
    case EAirMove::Method: State.TrickPose = -48. * State.Style; break;
    case EAirMove::Whip: State.Turn = TrickDirection * 54. * State.Style; break;
    case EAirMove::Toboggan: State.TrickPose = 34.*State.Style; break;
    case EAirMove::LookDown: State.Flip = -32.*State.Style; break;
    default: break;
    }
    if (State.SnowRig() && Code>=17 && Code<=30) State.Turn += TrickDirection*Spin;
    if (Code==31) { State.Flip += State.bAlternateSignature ? -Spin : Spin; State.Turn += TrickDirection*Spin; }
    if (State.bExtended) State.TrickPose += TrickDirection*18.*State.Style;
    if (State.TrickFrames) return;
    const int32 Key = int32(State.Rig)*100+Code;
    State.Repeats = Key==State.PreviousCode ? FMath::Min(3,State.Repeats+1) : 0;
    State.PreviousCode = Key;
    const int32 Extra = FMath::Min(60, State.HeldFrames) + (State.bExtended ? 60 : 0);
    State.PendingScore += (Move.Points+Extra)*(4-State.Repeats)/4;
    ++State.ComboCount;
    State.bTrickCompleted = true;
    State.Flip = State.Turn = State.TrickPose = 0.;
}

bool FBikeSimulation::BadLanding() const
{
    if (!State.TrickFrames) return false;
    // A barely unfinished retraction with restored contacts is rideable,
    // but cannot score. A fresh attempt or an unrecovered pose is a fall.
    return State.TrickFrames > 5 || State.Style>.08
        || FMath::Abs(FMath::UnwindDegrees(State.Turn))>10.
        || FMath::Abs(FMath::UnwindDegrees(State.Flip))>8.
        || FMath::Abs(FMath::UnwindDegrees(State.TrickPose))>8.;
}

void FBikeSimulation::FinishMove(bool Success)
{
    if (Success && State.bTrickCompleted && !State.TrickFrames)
    {
        State.LastCombo = State.ComboCount;
        State.LastPoints = State.PendingScore;
        State.TrickScore += State.LastPoints;
        State.Meter = FMath::Min(300,State.Meter + FMath::Min(150,State.LastPoints));
        State.CombatTier = FMath::Min(2,State.CombatTier + 1);
        State.LastRestore = FMath::Min(1. - State.Energy,RideStyle::Recovery(State.LastPoints));
        State.Energy += State.LastRestore;
        State.RewardTime = 1.2;
    }
    State.PendingScore = State.ComboCount = State.TrickFrames = State.InputChord = 0;
    Controls.Combo = Controls.Ready = 0;
    State.Style = State.TrickTime = State.TrickPose = State.Flip = State.Turn = 0.;
    State.bTrickCompleted = State.bHolding = State.bExtended = false;
}

void FBikeSimulation::UpdateDrive(const FRideTuning& Tuning)
{
    State.Cadence = 0.;
    if (!State.bGrounded)
    {
        State.bDriving = false;
        return;
    }
    // Only longitudinal travel drives the hub. Impacts, sideways slip and
    // changes of pitch at rest cannot spin the crank.
    const FVector& P = PreviousState.Position;
    const FVector Forward = FRotator(0,State.Yaw,0).Vector();
    const double Run = FMath::Clamp(FVector::DotProduct(State.Position - P,Forward),0.,State.Speed * Step);
    const double Rise = RideSurface::Sample(P.X+Forward.X*Run,P.Y+Forward.Y*Run).Height
        - RideSurface::Sample(P.X,P.Y).Height;
    const double Distance = FMath::Sqrt(Run * Run + Rise * Rise);
    State.WheelAngle += Distance / BikeContact::Radius;
    if (State.bDriving && State.Support.RearGap < 1.)
    {
        const double Advance = Distance / (BikeContact::Radius * FMath::Max(1., Tuning.DriveRatio));
        State.DrivenDistance += Distance;
        State.CrankAngle += Advance;
        State.Cadence = Advance * 30. / (Step * UE_DOUBLE_PI);
    }
}
