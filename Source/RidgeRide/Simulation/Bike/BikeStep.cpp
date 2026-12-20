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

void FBikeSimulation::RebindContacts(const FContactScene& Old,FContactScene& New,
                                      TMap<TPair<uint64,uint64>,int32>& Slots)
{
    check(StagedInputs==INDEX_NONE);
    auto Remap=[&](int32 Slot)
    {
        if (ContactGeneration!=Old.Generation()) return int32(INDEX_NONE);
        FContactScene::FObjectKey Key;
        if (const auto* Body=Old.Resolve({ContactGeneration,Slot})) Key={Body->Id,Body->PartId};
        else if (const auto* Previous=Old.Historical(Slot)) Key=*Previous;
        else return int32(INDEX_NONE);
        if (const auto* Mapped=Slots.Find(Key)) return *Mapped;
        const int32 Token=FContactScene::HistoryToken(New.HistoryKeys.Add(Key));
        Slots.Add(Key,Token);
        return Token;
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
            // Only an invalid generation or corrupt source loses its identity.
            if (Impact.ObjectId==INDEX_NONE) Impact.Source=TEXT("solid");
        }
    };
    Rebind(State);
    Rebind(PreviousState);
    for (int32 I=1;I<=HistoryCount;++I)
        Rebind(History[(HistoryHead+HistoryCapacity-I)%HistoryCapacity].State);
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
