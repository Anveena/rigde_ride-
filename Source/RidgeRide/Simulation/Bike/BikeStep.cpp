#include "BikeSimulation.h"
#include "World/Terrain/RideSurface.h"

TOptional<FVector> FBikeSimulation::PendingDestination() const
{
    bool Reset=Controls.bResetPressed, Rewind=Controls.bRewind;
    int32 Station=State.ParkStation;
    for (const auto& E : Events)
    {
        if (E.Time>Origin+(StepIndex+1)*Step || E.ConsumedStep>StepIndex+1) break;
        if (E.Action==ERideAction::Rewind) Rewind=E.Value>0.f;
        if (E.Action==ERideAction::Reset && E.Value>0.f) Reset=true;
        if (E.Action==ERideAction::NextStation && E.Value>0.f && UseStations)
        {
            Station=(Station+1)%RideSurface::Course().Stations.Num();
            Reset=true;
        }
        if (E.Action==ERideAction::Clear || E.Action==ERideAction::Suspend) Reset=Rewind=false;
    }
    if (Reset)
    {
        FVector P=Spawn;
        if (UseStations) RideSurface::AdjustStation(P,Station,State.ReserveRig==ERideRig::Bike && State.SnowRig());
        return P;
    }
    if (Rewind && HistoryCount)
        return History[(HistoryHead+HistoryCapacity-FMath::Min(HistoryCount,RewindRate))%HistoryCapacity].State.Position;
    return {};
}

void FBikeSimulation::FreezeLiveInputs(double WallTime)
{
    // Pending live devices sampled in a slow frame must not be overtaken by
    // later releases during the wait. Keep replay fences and future stimuli.
    if (ReplayInput) return;
    const double Due=Origin+(StepIndex+1)*Step;
    bool Changed=false;
    for (auto& E : Events)
    {
        if (E.Capture>WallTime || E.Time<=Due) continue;
        E.Time=Due;
        Changed=true;
    }
    if (Changed) Events.Sort([](const FRideInputEvent& A,const FRideInputEvent& B)
    {
        return A.Time!=B.Time ? A.Time<B.Time : A.Sequence<B.Sequence;
    });
}

void FBikeSimulation::RebindContacts(const FContactScene& Old,const FContactScene& New)
{
    check(StagedInputs==INDEX_NONE);
    TMap<TPair<uint64,uint64>,int32> Slots;
    Slots.Reserve(New.Bodies.Num());
    for (int32 I=0;I<New.Bodies.Num();++I)
    {
        const auto& Body=New.Bodies[I];
        Slots.Add({Body.Id,Body.PartId},I);
    }
    auto Remap=[&](int32 Slot)
    {
        if (const auto* Body=Old.Resolve({ContactGeneration,Slot}))
            if (const auto* Mapped=Slots.Find({Body->Id,Body->PartId})) return *Mapped;
        return int32(INDEX_NONE);
    };
    auto Rebind=[&](FRideState& S)
    {
        auto& H=S.WorldHit;
        if (H.Body!=INDEX_NONE)
        {
            H.Body=Remap(H.Body);
            if (H.Body==INDEX_NONE) H={};
        }
        auto& Impact=S.Impact;
        if (FCString::Strcmp(Impact.Source,TEXT("object"))==0)
        {
            Impact.ObjectId=Remap(Impact.ObjectId);
            // Released contacts can no longer supply a local debug slot.
            // Never clear physical impact state or its remaining duration.
            if (Impact.ObjectId==INDEX_NONE) Impact.Source=TEXT("solid");
        }
    };
    Rebind(State);
    Rebind(PreviousState);
    for (auto& Frame : History) Rebind(Frame.State);
    ContactGeneration=New.Generation();
    ResistanceQuery.Prepare(New.VolumeCapacity());
    RideSurface::ResetSupportCursor();
}

void FBikeSimulation::FStepJournal::Stage(FBikeSimulation& B)
{
    check(B.StagedInputs==INDEX_NONE);
    Current=B.State;
    Previous=B.PreviousState;
    Input=B.Controls;
    Tuning=B.ContactTuning;
    Head=B.HistoryHead;
    Count=B.HistoryCount;
    Size=B.History.Num();
    if (Head<Size) Overwritten=B.History[Head];
    Attack=B.ActiveAttack;
    Captured=B.ConsumedInputs.Num();
    Index=B.StepIndex;
    Resolved=B.ResolvedStep;
    Consumed=B.ConsumedCount;
    Sequence=B.NextSequence;
    LifeNumber=B.Life;
    Launch=B.LaunchPitch;
    Direction=B.TrickDirection;
    Alpha=B.Blend;
    Coasting=B.bCoastingFlight;
    B.StagedInputs=0;
}

void FBikeSimulation::FStepJournal::Finish(FBikeSimulation& B,bool Commit)
{
    check(B.StagedInputs>=0 && B.StepIndex>=Index && B.StepIndex<=Index+1);
    const int32 Used=B.StagedInputs;
    B.StagedInputs=INDEX_NONE;
    if (Commit)
    {
        if (Used)
        {
            B.ConsumedCount+=Used;
            B.Events.RemoveAt(0,Used,EAllowShrinking::No);
        }
        return;
    }
    B.State=Current;
    B.PreviousState=Previous;
    B.Controls=Input;
    B.ContactTuning=Tuning;
    B.HistoryHead=Head;
    B.HistoryCount=Count;
    B.History.SetNum(Size,EAllowShrinking::No);
    if (Head<Size) B.History[Head]=Overwritten;
    B.ActiveAttack=Attack;
    B.ConsumedInputs.SetNum(Captured,EAllowShrinking::No);
    B.StepIndex=Index;
    B.ResolvedStep=Resolved;
    B.Life=LifeNumber;
    B.LaunchPitch=Launch;
    B.TrickDirection=Direction;
    B.Blend=Alpha;
    B.bCoastingFlight=Coasting;
    check(B.ConsumedCount==Consumed && B.NextSequence==Sequence && B.Events.Num()>=Used);
    RideSurface::ResetSupportCursor();
}
