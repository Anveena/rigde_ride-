#include "RidePractice.h"
#include "World/Terrain/RideSurface.h"
#include "PracticeLayout.h"
#include "Simulation/Common/RideUnits.h"
#include "Simulation/Bike/BikeSimulation.h"

double RidePractice::FLayout::StartX(const RideSurface::FCourse& Course) const
{
    if (Id==ELayout::Climb) return Course.FirstAscent.Get(0.) + Offset;
    if (Id==ELayout::Descent || Id==ELayout::HighSpeed) return Course.FirstDescent.Get(0.) + Offset;
    return Offset;
}

double RidePractice::FSetup::TimedLength() const
{
    const auto& Course=RideSurface::Course();
    return Course.Straights.IsValidIndex(Straight) ? Course.TimedLength : BenchmarkCm;
}

double RidePractice::FSetup::StartX() const
{
    const auto& Course=RideSurface::Course();
    if (Course.Ramps.IsValidIndex(Jump)) return Course.Ramps[Jump].X;
    return Course.Straights.IsValidIndex(Straight) ? Course.Straights[Straight].X : 0.;
}

FRideTuning RidePractice::FSetup::Tuning() const
{
    FRideTuning Result;
    Result.Gravity *= Gravity[GravityIndex];
    Result.AeroDrag *= Drag[DragIndex];
    return Result;
}

void RidePractice::FRun::Record(const FBikeSimulation& Bike, bool Timed, double LengthCm)
{
    // Match the bike's pre-step snapshots. Wall time keeps moving during rewind,
    // but splits and landing feedback belong to the path the rider keeps.
    constexpr int32 Capacity = FBikeSimulation::HistoryCapacity;
    if (Bike.IsRewinding())
    {
        const int32 Back = FMath::Min(Count, FBikeSimulation::RewindRate);
        if (Back)
        {
            Head = (Head + Capacity - Back) % Capacity;
            Count -= Back;
            static_cast<FMeasurements&>(*this) = History[Head];
        }
        return;
    }
    if (History.IsEmpty()) History.Reserve(Capacity);
    if (Head == History.Num()) History.Add(*this);
    else History[Head] = *this;
    Head = (Head + 1) % Capacity;
    Count = FMath::Min(Count + 1, Capacity);
    const auto& S = Bike.GetState();
    const uint64 Step = Bike.GetStepIndex();
    if (S.LandingStep == Step && Step)
    {
        Air = (Step - S.TakeoffStep) * FBikeSimulation::Step;
        Height = S.FlightGap * .01;
        Failed = S.IsDown();
    }
    if (Finish || (!ElapsedSteps && S.Speed <= 0.)) return;
    const double Seconds = ++ElapsedSteps * FBikeSimulation::Step;
    Peak = FMath::Max(Peak, RideUnits::ToKmh(S.Speed));
    if (!ToSixty && Peak >= 60.) ToSixty = Seconds;
    if (S.Life==Bike.GetPreviousState().Life)
        Distance+=FVector::Dist2D(S.Position,Bike.GetPreviousState().Position);
    const double X = Distance;
    if (!Hundred && X >= 10000.) Hundred = Seconds;
    if (Timed && X >= LengthCm) Finish = Seconds;
}

void RidePractice::FReview::Record(const FBikeSimulation& Sim)
{
    if (Sim.IsRewinding())
    {
        Recording = {};
        Tail = 0;
        return;
    }
    const auto& S=Sim.GetState();
    const auto& Prev=Sim.GetPreviousState();
    const uint64 Step=Sim.GetStepIndex();
    if (S.Life!=Prev.Life || (Recording.Frames.Num() && S.Life!=Recording.Frames[0].Life))
    {
        Recording={};
        Tail=0;
    }
    if (!S.bGrounded && Prev.bGrounded)
    {
        Recording={};
        Recording.First=Step-1;
        Recording.Frames.Add(Prev);
        Tail=0;
    }
    if (!S.bGrounded && !Recording.Frames.IsEmpty())
    {
        if (Recording.Frames.Num()>=960) { Recording={}; return; }
        Recording.Peak=FMath::Max(Recording.Peak,S.Position.Z-S.Support.Height);
        Recording.Frames.Add(S);
    }
    else if (S.bGrounded && !Prev.bGrounded && !Recording.Frames.IsEmpty())
    {
        if (Recording.Frames.Num()>12)
        {
            Recording.Contact=Recording.Frames.Add(S);
            Recording.Failed=S.IsDown() || S.SnowRecovery>0. || S.CrashStep==Step;
            Last=MoveTemp(Recording);
            Tail=48;
        }
        Recording={};
    }
    else if (Tail>0 && S.Life==Last.Frames.Last().Life && S.Rig==Last.Frames.Last().Rig)
    {
        Last.Frames.Add(S);
        --Tail;
    }
}

bool RidePractice::FReview::Key(const FKey& K,bool Press)
{
    if (K==EKeys::Tab || K==EKeys::Gamepad_Special_Right || (Playing && K==EKeys::Gamepad_FaceButton_Right))
    {
        if (Press && !Last.Frames.IsEmpty())
        {
            Playing=!Playing;
            Paused=false;
            Cursor=0.;
        }
        return true;
    }
    if (K==EKeys::F3 || (Playing && K==EKeys::Gamepad_FaceButton_Left))
    {
        if (Press) Camera=(Camera+1)%5;
        return true;
    }
    if (!Playing) return false;
    if (Press)
    {
        if (K==EKeys::SpaceBar || K==EKeys::Gamepad_FaceButton_Bottom) Paused=!Paused;
        const bool Left=K==EKeys::Comma || K==EKeys::Gamepad_LeftShoulder;
        const bool Right=K==EKeys::Period || K==EKeys::Gamepad_RightShoulder;
        if (Left || Right)
        {
            Paused=true;
            Cursor=FMath::Clamp(Frame()+(Right ? 1 : -1),0,Last.Frames.Num()-1);
        }
        if (K==EKeys::End || K==EKeys::Gamepad_FaceButton_Top)
        {
            Paused=true;
            Cursor=Last.Contact-1;
        }
    }
    return true;
}

void RidePractice::FReview::Advance(double Dt)
{
    if (Playing && !Paused)
        Cursor=FMath::Fmod(Cursor+Dt*.25/FBikeSimulation::Step,double(Last.Frames.Num()));
}
