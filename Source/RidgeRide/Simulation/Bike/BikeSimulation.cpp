#include "BikeSimulation.h"
#include "Simulation/Common/SurfaceResponse.h"
#include "World/Terrain/RideSurface.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Common/SnowContact.h"

void FBikeSimulation::Start(double Time, const FVector& SpawnPosition, ERideRig Rig, bool Mixed, ERideRig ReserveRig, bool Stations)
{
    RideSurface::ResetSupportCursor();
    StartGate=false;
    const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
    ContactGeneration=Scene.Generation();
    ResistanceQuery.Prepare(Scene.VolumeCapacity());
    Spawn = SpawnPosition;
    SpawnHeading=RideSurface::StartYaw();
    State.ParkStation=0;
    UseStations=Stations && !RideSurface::Course().Stations.IsEmpty();
    State.bMixedCourse = Mixed || UseStations;
    State.ReserveRig = ReserveRig;
    State.Rig = Rig;
    State.bGoofy = false;
    ResetRig(Rig);
    Controls = FControls{};
    Events.Reset();
    ConsumedInputs.Reset();
    NextSequence=1;
    ResolvedStep=ConsumedCount=0;
    ReplayInput=false;
    Origin = Time;
    StepIndex = 0;
    Blend = 0.0;
    ActiveAttack = 0;
    State.bTrickCompleted = false;
}

void FBikeSimulation::ApplyStart(ERideRig Rig, TOptional<FVector> Position, TOptional<double> Yaw, double Speed, double Offset)
{
    RideSurface::ResetSupportCursor();
    if (Rig!=State.Rig)
    {
        if (!State.bMixedCourse) State.ReserveRig=Rig;
        ResetRig(Rig);
    }
    if (Yaw.IsSet()) State.Yaw=State.TravelYaw=Yaw.GetValue();
    if (Position.IsSet() || Yaw.IsSet())
    {
        if (Position.IsSet())
            State.Position=Position.GetValue()+FRotator(0.,State.Yaw,0.).RotateVector(FVector(0.,Offset,0.));
        State.bSnow=RideSurface::Snow(State.Position, State.bMixedCourse);
        if (State.SnowRig()) SnowContact::Ground(State);
        else State.Support=BikeContact::Ground(State.Position,State.Yaw,0,0);
        State.bGrounded=!Position.IsSet() || State.Position.Z<=State.Support.Height+1.;
        if (State.bGrounded) State.Position.Z=State.Support.Height;
    }
    State.Speed=Speed;
    PreviousState=State;
}

void FBikeSimulation::SuspendInput(double Capture)
{
    if (ReplayInput) return;
    Controls={};
    Events.Reset();
    State.InputChord=0;
    // Transition between two committed steps. Only the final suspend survives a review.
    Enqueue({Origin + StepIndex*Step, ERideAction::Suspend, 0.f, Capture});
}

void FBikeSimulation::Enqueue(FRideInputEvent Event)
{
    if (ReplayInput) return;
    Event.Sequence = NextSequence++;
    Event.ConsumedStep = 0;
    int32 InsertAt = Events.Num();
    while (InsertAt > 0 && Events[InsertAt - 1].Time > Event.Time)
    {
        --InsertAt;
    }
    Events.Insert(Event, InsertAt);
}

void FBikeSimulation::AdvanceTo(double Time, const FRideTuning& Tuning)
{
    const double Target = FMath::Max(Time - Origin, 0.0) / Step;
    const uint64 TargetStep = static_cast<uint64>(Target + 1e-7);
    const uint64 EndStep = FMath::Min<uint64>(TargetStep, StepIndex + 120);
    int32 Consumed = 0;
    while (StepIndex < EndStep)
    {
        RideSurface::ResetSupportCursor();
        const double StepEnd = Origin + (++StepIndex * Step);
        PreviousState = State;
        while (Consumed < Events.Num() && Events[Consumed].Time <= StepEnd &&
               Events[Consumed].ConsumedStep <= StepIndex)
        {
            auto Input = Events[Consumed++];
            Input.ConsumedStep = StepIndex;
            Consume(Input);
            if (CaptureInput) ConsumedInputs.Add(Input);
        }
        if (IsRewinding() && !Controls.bResetPressed)
        {
            RewindStep();
            continue;
        }
        RecordStep();
        SimulateStep(Tuning);
        ResolveWorldContact();
        // Keep the support foot on the fixed clock so rewind restores a partial step.
        State.FootPlant = State.SnowRig() || State.IsDown() ? 0. :
            FMath::FInterpConstantTo(State.FootPlant, State.bHillHold ? 1. : 0., Step, 4.);
        if (!State.SnowRig())
        {
            const FVector Away=SurfaceResponse::Contact(State,PreviousState,RideSurface::Features(State.Position));
            if (!Away.IsZero())
                ImpactResponse(Away,-State.Speed*(Away|FRotator(0.,State.TravelYaw,0.).Vector()),true,1.,TEXT("trail"),State.TrailFeature);
        }
    }
    if (StagedInputs!=INDEX_NONE)
    {
        check(EndStep<=StepIndex && StagedInputs==0);
        StagedInputs=Consumed;
    }
    else if (Consumed > 0)
    {
        ConsumedCount+=Consumed;
        Events.RemoveAt(0, Consumed, EAllowShrinking::No);
    }
    Blend = FMath::Clamp(Target - StepIndex, 0.0, 1.0);
}

void FBikeSimulation::Consume(FRideInputEvent& Event)
{
    ERideAction Action = Event.Action;
    const bool Press = Event.Value > 0.;
    const bool Flying = !State.bGrounded;
    if (Action>=ERideAction::AirLB && Action<=ERideAction::AirX)
    {
        AirKey(1 << (int32(Action)-int32(ERideAction::AirLB)), Press);
        return;
    }
    if (Action==ERideAction::PadBrake || Action==ERideAction::PadPedal)
    {
        const bool Right = Action==ERideAction::PadPedal;
        bool& Down = Right ? Controls.bPadPedal : Controls.bPadBrake;
        const bool Next = Event.Value >= (Down ? .30f : .60f);
        if (Down != Next)
        {
            Down = Next;
            AirKey(Right ? 8 : 2, Down);
        }
        Action = Right ? ERideAction::Pedal : ERideAction::Brake;
    }
    switch (Action)
    {
    case ERideAction::PadJump:
        AirKey(1,Press);
        if (Flying) return;
        Action=ERideAction::Jump;
        break;
    case ERideAction::PadThrow:
        AirKey(4,Press);
        if (Flying) return;
        Action=ERideAction::Toss;
        break;
    case ERideAction::PadTop:
        AirKey(16,Press);
        if (Flying && Press) return;
        Action=ERideAction::Tuck;
        break;
    case ERideAction::PadLeft:
        AirKey(32,Press);
        if (Flying) return;
        Action=ERideAction::AttackLeft;
        break;
    case ERideAction::PadRight:
        if (Flying) return;
        Action=ERideAction::AttackRight;
        break;
    case ERideAction::PadBottom:
        if (Flying && Press) return;
        Action=ERideAction::Sprint;
        break;
    default: break;
    }
    switch (Action)
    {
    case ERideAction::Tuck: Controls.bTuck = Press; break;
    case ERideAction::NextStation:
        if (Press && UseStations)
        {
            State.ParkStation=(State.ParkStation+1)%RideSurface::Course().Stations.Num();
            Controls.bResetPressed=true;
        }
        break;
    case ERideAction::NextRig: Controls.bNextRig |= Event.Value > 0; break;
    case ERideAction::SwitchStance:
        if (Event.Value > 0 && State.Rig == ERideRig::Board && State.bGrounded && State.Speed < 10.)
            State.bGoofy = !State.bGoofy;
        break;
    case ERideAction::PreviewFall: Controls.Preview = 1; break;
    case ERideAction::PreviewHelmet: Controls.Preview = 2; break;
    case ERideAction::Steer: Controls.Steer = Event.Value; break;
    case ERideAction::SteerLeft: Controls.Left = Event.Value; break;
    case ERideAction::SteerRight: Controls.Right = Event.Value; break;
    case ERideAction::Weight: Controls.Weight = Event.Value; break;
    case ERideAction::WeightForward: Controls.Forward = Event.Value; break;
    case ERideAction::WeightBack: Controls.Back = Event.Value; break;
    case ERideAction::Pedal: Controls.Pedal = Event.Value; break;
    case ERideAction::Brake: Controls.Brake = Event.Value; break;
    case ERideAction::Sprint: Controls.bSprint = Event.Value > 0.0f; break;
    case ERideAction::Drift: Controls.bDrift = Event.Value > 0.0f; break;
    case ERideAction::Jump:
        if (Flying && Press) return;
        if (Event.Value > 0.0f && !Controls.bJumpHeld)
        {
            Controls.HeldJumpTime = Event.Time;
        }
        if (Event.Value <= 0.0f && Controls.bJumpHeld)
        {
            Controls.bJumpReleased = true;
            Controls.ReleasedJumpTime = FMath::Max(0.0, Event.Time - Controls.HeldJumpTime);
            Event.ReleasedHold = Controls.ReleasedJumpTime;
        }
        Controls.bJumpHeld = Event.Value > 0.0f;
        break;
    case ERideAction::Toss: Controls.bToss |= Event.Value > 0; break;
    case ERideAction::AttackLeft:
    case ERideAction::AttackRight:
        if (Event.Value > 0.0f)
        {
            Controls.Attack = Action == ERideAction::AttackLeft ? -1 : 1;
        }
        break;
    case ERideAction::Rewind: Controls.bRewind = Press; break;
    case ERideAction::Reset: Controls.bResetPressed |= Event.Value > 0.0f; break;
    case ERideAction::Suspend: Controls = FControls{}; State.InputChord=0; break;
    case ERideAction::Clear: Controls = FControls{}; break;
    default: break;
    }
    if (Flying && Action >= ERideAction::Steer && Action <= ERideAction::WeightBack) AirDirection();
}

void FBikeSimulation::SimulateStep(const FRideTuning& Tuning)
{
    HandleResetAndSwap();
    if (WaitAtGate()) return;

    UpdateCourseState();
    if (State.SnowRig())
    {
        SnowStep(Tuning);
        return;
    }

    if (UpdateFallAndRecovery(Tuning)) return;

    AdvanceImpact();
    const FJumpRequest Jump = ConsumeJump(Tuning);
    const double Steer = Controls.Steering();
    UpdateRiderPose(Tuning, Steer);
    UpdateStrike(Jump.Released);
    UpdateMove(Steer);

    // Keep the same wheel constraint through steering, translation and support.
    const FWheelConstraint Wheels = WheelConstraint();
    UpdateHeading(Tuning, Wheels, Steer);
    const double Pedal = UpdatePedaling(Tuning, Wheels);
    if (State.bGrounded)
    {
        IntegrateGroundSpeed(Tuning, Wheels, Pedal);
        if (!Wheels.Pivoting && !Jump.Released && CatchBank(Tuning)) return;
        if (!Wheels.Pivoting && StartFlight(Tuning, Jump.Released, Jump.Charge))
        {
            CancelStrike();
            State.TrickPose = 0.0;
            State.bTrickCompleted = false;
        }
    }

    // A takeoff uses the remainder of this step in flight. Only a successful
    // landing may replace the airborne pose with grounded wheel support.
    MoveWithinBounds(Wheels);
    UpdateDrive(Tuning);
    if (!State.bGrounded && !AdvanceToLanding(Tuning)) return;
    SettleWheels(Wheels.Pinned);
}

void FBikeSimulation::HandleResetAndSwap()
{
    const bool FellOffMesh = !State.bGrounded && State.VerticalSpeed < -2200.
        && !RideSurface::Support(State.Position).Valid();
    if (Controls.bResetPressed || FellOffMesh)
    {
        ResetRig(State.ReserveRig == ERideRig::Bike ? State.Rig : ERideRig::Bike);
        Controls.bToss = Controls.bResetPressed = Controls.bJumpReleased = false;
    }
    else if (Controls.bNextRig && !Controls.Combo && !Controls.Ready && State.CanSwap() && !Controls.Preview)
    {
        SwapRig();
    }
    // Reject rather than buffering a swap through a dismount or unfinished trick.
    Controls.bNextRig = false;
}

bool FBikeSimulation::WaitAtGate()
{
    if (!State.bAtGate) return false;
    if (!Controls.bSprint && Controls.Pedal < .01 && !Controls.bJumpHeld &&
        State.bGrounded && State.Speed == 0. && !State.IsDown())
    {
        return true;
    }
    State.bAtGate = false;
    return false;
}

void FBikeSimulation::UpdateCourseState()
{
    State.RejectTime = FMath::Max(0., State.RejectTime - Step);
    State.LandingBoost = FMath::Max(0., State.LandingBoost - Step);
    State.bSnow = RideSurface::Snow(State.Position, State.bMixedCourse);
    State.RewardTime = FMath::Max(0., State.RewardTime - Step);
    if (State.bMixedCourse)
    {
        Controls.Attack = 0;
        Controls.bToss = false;
    }
}

bool FBikeSimulation::UpdateFallAndRecovery(const FRideTuning& Tuning)
{
    ContactTuning = Tuning;
    if (Controls.Preview && !State.IsDown())
    {
        BeginFall(Controls.Preview == 2 ? EFallCause::Helmet : EFallCause::Contact);
    }
    Controls.Preview = 0;
    if (!State.IsDown()) return false;
    UpdateRecovery(Tuning);
    return true;
}

FBikeSimulation::FJumpRequest FBikeSimulation::ConsumeJump(const FRideTuning& Tuning)
{
    const bool bJump = Controls.bJumpReleased;
    const double ChargedPower = FMath::Clamp(Controls.ReleasedJumpTime / Tuning.FullChargeTime, 0.0, 1.0);
    Controls.bJumpReleased = false;
    const double CurrentTime = Origin + StepIndex * Step;
    State.JumpCharge = Controls.bJumpHeld && State.bGrounded
        ? FMath::Clamp((CurrentTime - Controls.HeldJumpTime) / Tuning.FullChargeTime, 0.0, 1.0) : 0.0;
    return {bJump, ChargedPower};
}

void FBikeSimulation::UpdateRiderPose(const FRideTuning& Tuning, double Steer)
{
    State.ContactTime = FMath::Max(0.0, State.ContactTime - Step);
    State.FeedbackTime = FMath::Max(0.0, State.FeedbackTime - Step);
    State.Reaction = FMath::FInterpTo(State.Reaction, 0.0, Step, 9.0);
    State.bTucked = Controls.bTuck && State.bGrounded && Controls.Brake < .1 && !State.Impact.Pivoting();
    const double Input = State.bTucked ? -1. : Controls.Shift();
    State.WeightShift = FMath::FInterpTo(State.WeightShift, Input, Step, 12.0);
    // Leave the middle of the stick available for moving the rider alone.
    const double Lift = FMath::Clamp((FMath::Abs(Input) - 0.55) / 0.45, 0.0, 1.0);
    const double Moving = FMath::Clamp(State.Speed / 280.0, 0.0, 1.0);
    const double Braking = FMath::Clamp((Controls.Brake - 0.55) / 0.45, 0.0, 1.0);
    const double GroundTarget = Lift * Moving * (Input > 0 ? Tuning.WheeliePitch : -Braking * Tuning.StoppiePitch);
    const double Target = State.bGrounded ? GroundTarget : Input * Tuning.AirPitch;
    if (!State.Impact.Pivoting())
        State.Pitch = FMath::FInterpTo(State.Pitch, Target, Step, State.bGrounded ? 11.0 : 5.0);
    State.bDrifting = State.bGrounded && Controls.bDrift && State.Speed > 330.0 && FMath::Abs(Steer) > 0.1;
    State.Lean = FMath::FInterpTo(State.Lean, Steer * (State.bDrifting ? 30.0 : 18.0), Step, 10.0);
}

void FBikeSimulation::UpdateStrike(bool bJump)
{
    const double Duration = State.CombatTier > 0 ? .28 : .17;
    State.AttackCooldown = FMath::Max(0.0, State.AttackCooldown - Step);
    if (State.AttackWindup > 0.0)
    {
        State.AttackWindup = FMath::Max(0.0, State.AttackWindup - Step);
        const double Progress = 1.0 - State.AttackWindup / Duration;
        State.Strike = State.AttackSide * FMath::SmoothStep(.25, 1.0, Progress);
        if (State.AttackWindup == 0.0)
        {
            ActiveAttack = State.AttackSide;
            State.AttackSide = 0;
            State.FeedbackTime = .42;
            State.bHitConfirmed = false;
        }
    }
    else
    {
        State.Strike = FMath::FInterpConstantTo(State.Strike, 0.0, Step, 1.0 / ReturnTime);
    }
    if (Controls.Attack != 0 && State.AttackCooldown == 0.0 && State.bGrounded)
    {
        State.AttackSide = Controls.Attack;
        State.AttackWindup = Duration;
        State.AttackCooldown = 0.62;
    }
    Controls.Attack = 0;
    State.bTossPressed = Controls.bToss && State.AttackCooldown == 0.0 && !bJump;
    Controls.bToss = false;
}

int32 FBikeSimulation::TakeAttack()
{
    const int32 Side = ActiveAttack;
    ActiveAttack = 0;
    return Side;
}

void FBikeSimulation::CancelStrike()
{
    ActiveAttack = 0;
    State.AttackWindup = 0.0;
    State.AttackSide = 0;
}

void FBikeSimulation::SetCombatModifiers(double AttackPercent, double ResistancePercent)
{
    Power = 1.0 + FMath::Clamp(AttackPercent, 0.0, 300.0) / 100.0;
    Resistance = 1.0 + FMath::Clamp(ResistancePercent, 0.0, 300.0) / 100.0;
}

void FBikeSimulation::ReceiveHit(const FVector& Direction, int32 Tier, double Loss, EFallCause Cause)
{
    CancelStrike();
    State.HitStep = StepIndex;
    ++State.Hits;
    State.Stability = FMath::Max(0.0, State.Stability - Loss);
    State.PushVelocity = (State.PushVelocity + Direction * (245.0 + 70.0 * Tier)).GetClampedToMaxSize(420.0);
    State.Reaction = FVector::DotProduct(Direction, FRotator(0, State.Yaw, 0).RotateVector(FVector::RightVector));
    State.Speed *= .91 - .05 * Tier;
    if (State.Stability <= UE_SMALL_NUMBER)
    {
        BeginFall(Cause);
    }
}

void FBikeSimulation::MoveAfterContact(const FVector& Correction)
{
    RideSurface::ResetSupportCursor();
    State.Position += Correction;
    State.Position.X = FMath::Clamp(State.Position.X, RideSurface::MinX() + 65, RideSurface::EndX() - 65);
    State.Position.Y = FMath::Clamp(State.Position.Y, -RideSurface::ExtentY() + 40, RideSurface::ExtentY() - 40);
    if (State.bGrounded)
    {
        State.Support = BikeContact::Ground(State.Position, State.Yaw, State.Lean, State.Pitch);
        State.Position.Z = State.Support.Height;
    }
    else
    {
        State.Support = BikeContact::Measure(State.Position, State.Yaw, State.Support.Pitch, State.Support.Roll);
        State.Position.Z = FMath::Max(State.Position.Z, State.Support.Height);
        State.Support.FrontGap += State.Position.Z - State.Support.Height;
        State.Support.RearGap += State.Position.Z - State.Support.Height;
    }
}
