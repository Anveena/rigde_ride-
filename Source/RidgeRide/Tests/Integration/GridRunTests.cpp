#if WITH_DEV_AUTOMATION_TESTS
#include "GridRun.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Framework/RidgeGameMode.h"
#include "Framework/RideStreaming.h"
#include "Loadout/RidgeCatalog.h"
#include "Misc/FileHelper.h"
#include "Player/Input/RidgeViewport.h"
#include "Tests/RidgeTestOutput.h"
#include "Tests/World/RaceDriver.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/WorldDefinition.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/course.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

IMPLEMENT_COMPLEX_AUTOMATION_TEST(FGridTest,"RidgeGrid.Live",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
void FGridTest::GetTests(TArray<FString>& Names,TArray<FString>& Commands) const
{
    for (const TCHAR* Name : {TEXT("Single"),TEXT("Departure"),TEXT("Forward"),TEXT("Reverse")})
    {
        Names.Add(Name);
        Commands.Add(Name);
    }
}
bool FGridTest::RunTest(const FString& Case)
{
    auto* View=Cast<URidgeViewport>(GEngine->GameViewport.Get());
    auto* Mode=View ? View->GetWorld()->GetAuthGameMode<ARidgeGameMode>() : nullptr;
    if (!TestNotNull(TEXT("Active game"),Mode)) return false;
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FGridRun>(*this,*Mode,*View,Case));
    return true;
}

FGridRun::FGridRun(FAutomationTestBase& Owner,ARidgeGameMode& Game,URidgeViewport& Client,const FString& Case)
    : Test(Owner),Mode(Game),View(Client),Reverse(Case==TEXT("Reverse")),Single(Case==TEXT("Single")),
      Departure(Case==TEXT("Departure")),Folder(RidgeTestOutput::Directory()/TEXT("Temp/ObjectTrial"))
{
}

void FGridRun::Check(bool Ok,const TCHAR* Reason)
{
    if (Ok || Failed) return;
    Failed=true;
    Test.AddError(FString::Printf(TEXT("Grid race=%llu step=%llu %s %s"),Round,Committed,Reason,*Snapshot.Error));
}

bool FGridRun::Start()
{
    TArray<uint8> Data;
    ridge::course::Driver Controls;
    ridge::course::Space Space;
    auto Driver=MakeShared<FRaceDriver>();
    const auto File=Folder/FString::Printf(TEXT("%llu.pb"),Round);
    if (!FFileHelper::LoadFileToArray(Data,*File) || !Controls.ParseFromArray(Data.GetData(),Data.Num()) ||
        !Driver->Open(Controls) || Controls.race()!=Round || Controls.controls_size()!=(Single ? 1 : 16) ||
        !FFileHelper::LoadFileToArray(Data,*(Folder/TEXT("space.pb"))) ||
        !Space.ParseFromArray(Data.GetData(),Data.Num()) || Space.layout().grid_size()!=16) return false;
    const auto& Choice=View.GetSelection(0);
    TArray<FRideEntrant> Entries;
    for (int32 I=0;I<Controls.controls_size();++I)
    {
        const auto& C=Controls.controls(Reverse ? Controls.controls_size()-1-I : I);
        auto& E=Entries.AddDefaulted_GetRef();
        E.Id={C.player(),C.equipment(),C.seat(),C.generation()};
        if (!C.seat() || C.seat()>16) return false;
        const auto& P=Space.layout().grid(C.seat()-1);
        if (P.seat()!=C.seat()) return false;
        E.Position={P.feet().x(),P.feet().y(),P.feet().z()};
        E.Yaw=P.yaw_deg();
        E.Speed=250./.036;
        E.Source=Driver;
        E.Rider=RidgeCatalog::At(ERidgeKind::Rider,Choice.Rider).Id;
        E.Bike=RidgeCatalog::At(ERidgeKind::Bike,Choice.Bike).Id;
        E.Snow=Choice.EquipmentItem().Id;
    }
    if (!Single)
    {
        auto Bad=Entries;
        ++Bad.Last().Id.Generation;
        if (Mode.BeginGrid(Round,Bad)) return false;
        Bad=Entries;
        Bad.Last().Id=Bad[0].Id;
        if (Mode.BeginGrid(Round,Bad)) return false;
        Bad=Entries;
        Bad[Reverse ? 0 : 15].Source.Reset();
        if (Mode.BeginGrid(Round,Bad)) return false;
    }
    TArray<TWeakObjectPtr<ARidgeBike>> Retired;
    FRideIdentity Departing;
    if (Round==27002)
    {
        for (auto& Pawn : Mode.Riders)
        {
            if (!Pawn->IsLocallyControlled()) Retired.Add(Pawn);
            TConstArrayView<FRideInputEvent> Pending;
            const auto& Id=Pawn->GetSimulation().GetIdentity();
            if (Id.Seat==16) Departing=Id;
            if (Driver->At(Round,Id,1,Pending) || Driver->At(Round-1,Id,1,Pending)) return false;
        }
        if (!Mode.LeaveGrid(Round-1,Departing) || Mode.Riders.Num()!=15 ||
            Mode.LeaveGrid(Round-1,Departing)) return false;
        auto Stale=Entries;
        Stale[Reverse ? 0 : 15].Id.Generation=Departing.Generation;
        if (Mode.BeginGrid(Round,Stale)) return false;
    }
    Committed=Binding=Attempts=Fault=0;
    if (!Mode.BeginGrid(Round,Entries) || !Mode.Streaming) return false;
    if (Round==27002 && (Mode.LeaveGrid(Round-1,Departing) || Mode.LeaveGrid(Round,Departing))) return false;
    for (const auto& Pawn : Retired) if (Pawn.IsValid()) return false;
    if (Reverse) Mode.Streaming->ReverseCompletion(true);
    UE_LOG(LogTemp,Display,TEXT("GridStart race=%llu world=%llu count=%d views=%d retired=%d reverse=%d"),
        Round,FRideTravel::WorldId(),Entries.Num(),View.GetGameInstance()->GetLocalPlayers().Num(),Retired.Num(),int32(Reverse));
    return true;
}

void FGridRun::Ready(TArrayView<FBikeSimulation*> Bikes)
{
    Check(Bikes.Num()==(Single ? 1 : 16),TEXT("roster"));
    for (auto* B : Bikes)
    {
        B->CaptureInput=true;
        const auto& S=B->GetState();
        Check(!B->GetStepIndex() && !B->RewindSecondsLeft() && B->InputCursor().NextSequence==1 &&
            !S.IsDown() && !S.Toss.Active() && !S.SwapStep && S.Life==1,TEXT("initial residue"));
    }
    if (!Single)
    {
        const int32 Local=View.GetGameInstance()->GetLocalPlayers().Num();
        for (auto& Pawn : Mode.Riders)
            Check(Pawn->IsLocallyControlled()==(int32(Pawn->GetSimulation().GetIdentity().Seat)<=Local) &&
                (Pawn->IsLocallyControlled() || !Pawn->GetController()),TEXT("controller assignment"));
    }
    Running=true;
}

bool FGridRun::Complete() const
{
    if (Departure) return Failed || Committed>=(Departed ? 100u : 55u);
    return Failed || Committed>=(Single ? 180u : 1800u);
}

bool FGridRun::Withdraw()
{
    const auto Gone=Mode.Riders.Last()->GetSimulation().GetIdentity();
    const auto& Owner=Mode.Riders[14]->GetSimulation();
    TArray<FBikeSimulation*> Remaining;
    for (auto& Pawn : Mode.Riders)
        if (Pawn->GetSimulation().GetIdentity().Player!=Gone.Player) Remaining.Add(&Pawn->GetSimulation());
    TArray<uint8> Data,Again;
    // Omitting a locked recipient alone leaves a dangling reference.
    if (!Snapshot.Bind(FRideTravel::WorldId(),Round,TEXT("grid-v1")+RidgeCatalog::EquipmentVersion()) ||
        Snapshot.Capture(Remaining,Mode.Clock,Data) || Snapshot.Error!=TEXT("invalid state or contact")) return false;
    if (Gone.Seat!=16 || Owner.GetState().Toss.Phase!=ETossPhase::Flying ||
        Owner.GetState().Toss.TargetPlayer!=Gone.Player || !Mode.LeaveGrid(Round,Gone) ||
        Owner.GetState().Toss.Phase!=ETossPhase::Lost || Mode.Riders.Num()!=15) return false;
    const double Now=FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-Mode.RideStartCycles);
    if (Snapshot.Restore(Remaining,Mode.Clock,Now,Old) ||
        !Snapshot.Capture(Remaining,Mode.Clock,Data) ||
        !Snapshot.Restore(Remaining,Mode.Clock,Now,Data) ||
        !Snapshot.Capture(Remaining,Mode.Clock,Again) || Data!=Again ||
        !FFileHelper::SaveArrayToFile(Data,*(Folder/TEXT("remaining.pb")))) return false;
    Departed=true;
    return true;
}

void FGridRun::Before(TArrayView<FBikeSimulation*> Bikes)
{
    ++Attempts;
    Events.Reset();
    const auto& World=FRideWorld::Get();
    const auto Gen=World.Contacts.ForQuery().Generation();
    if (Gen!=Binding)
    {
        if (!Binding)
        {
            BoundWorld=FRideTravel::WorldId();
            BoundEquipment=RidgeCatalog::EquipmentVersion();
            Check(Snapshot.Bind(BoundWorld,Round,TEXT("grid-v1")+BoundEquipment),TEXT("bind"));
            // Only comparison hashes use the fixed fixture key across processes.
            Check(Reference.Bind(27000,Round,TEXT("grid-v1")),TEXT("comparison bind"));
            Check(!Snapshot.RefreshTestWindow(BoundWorld,Round+1) &&
                  !Snapshot.RefreshTestWindow(0,Round),TEXT("foreign binding"));
        }
        else
        {
            // Only the object slots (including historical tokens) change on publication.
            Check(BoundWorld==FRideTravel::WorldId() &&
                  BoundEquipment.Equals(RidgeCatalog::EquipmentVersion(),ESearchCase::CaseSensitive) &&
                  Snapshot.RefreshTestWindow(BoundWorld,Round) && Reference.RefreshTestWindow(27000,Round),
                  TEXT("window refresh"));
        }
        Binding=Gen;
    }
    bool Hit=false;
    for (auto* B : Bikes)
    {
        B->ConsumedInputs.Reset();
        Check(B->GetStepIndex()==Committed,TEXT("repeat or skip"));
        const auto& T=B->GetState().Toss;
        Hit|=T.Phase==ETossPhase::Flying && T.ReleaseStep+T.FlightSteps==Committed+1;
    }
    if (Reverse && ((!Fault && Committed==9) || (Fault==1 && Hit)))
    {
        ++Fault;
        Check(Snapshot.Capture(Bikes,Mode.Clock,Prior),TEXT("before miss"));
    }
}

TArray<FRideInteraction>* FGridRun::AfterRiders(TArrayView<FBikeSimulation*> Bikes)
{
    for (auto* B : Bikes) Check(B->GetStepIndex()==Committed+1,TEXT("step count"));
    if (!Prior.IsEmpty())
    {
        // At the final participant boundary, before the interaction solver.
        const FVector P=Fault==1 ? FVector(3980000.,-3610000.,230.) : FVector(3995000.,-3602000.,230.);
        const FBox Range=FBox(P,P).ExpandBy(200.);
        Check(!FRideStreaming::Covers(Range),TEXT("fault already resident"));
        FRideStreaming::Require(Range);
        Mode.Streaming->DelayCompletion(5);
    }
    return &Events;
}

void FGridRun::Reject(TArrayView<FBikeSimulation*> Bikes)
{
    Check(Mode.Clock.StepIndex()==Committed && Events.IsEmpty(),TEXT("partial commit"));
    if (Prior.IsEmpty()) return;
    TArray<uint8> After;
    const FString Prefix=Folder/FString::Printf(TEXT("%llu-%llu"),Round,Fault);
    Check(Snapshot.Capture(Bikes,Mode.Clock,After) && After==Prior &&
        FFileHelper::SaveArrayToFile(Prior,*(Prefix+TEXT("-before.pb"))) &&
        FFileHelper::SaveArrayToFile(After,*(Prefix+TEXT("-after.pb"))),TEXT("rollback"));
    UE_LOG(LogTemp,Display,TEXT("GridRollback race=%llu fault=%llu step=%llu bytes=%d"),Round,Fault,Committed+1,Prior.Num());
    Prior.Reset();
}

void FGridRun::Commit(TArrayView<FBikeSimulation*> Bikes)
{
    ++Committed;
    const auto Probe=Mode.Streaming->Inspect();
    Check(Prior.IsEmpty() && Mode.Clock.StepIndex()==Committed && Probe.Safe==Committed,TEXT("commit boundary"));
    FString State,Event,Contact;
    Check(Reference.Sample(Bikes,State,Event,Contact,Events),TEXT("sample"));
    const auto Memory=FPlatformMemory::GetStats();
    Steps.Appendf(TEXT("%llu,%llu,%s,%s,%s,%llu,%d,%d,%d,%llu,%llu,%.9f,%llu,%llu\n"),
        Round,Committed,*State,*Event,*Contact,Probe.Ticket,Probe.Bodies,Probe.Visible,Probe.Rollbacks,Attempts,
        uint64(GFrameCounter),FPlatformTime::Seconds()-Begin,uint64(Memory.UsedPhysical),uint64(Memory.UsedVirtual));
    for (const auto& E : Events)
        Interactions.Appendf(TEXT("%llu,%llu,%d,%llu,%llu\n"),Round,Committed,int32(E.Kind),E.Actor,E.Target);
    int32 Order=0;
    const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
    for (auto* B : Bikes)
    {
        const auto& Id=B->GetIdentity();
        const auto& S=B->GetState();
        const auto* Body=Scene.Resolve(Scene.Handle(S.WorldHit.Body));
        const auto* History=Scene.Historical(S.WorldHit.Body);
        Tracks.Appendf(TEXT("%llu,%llu,%d,%u,%llu,%u,%llu,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%llu,%d,%d,%llu,%d,%d,%llu,%llu,%llu,%llu,%u,%d,%llu\n"),
            Round,Committed,++Order,Id.Seat,Id.Player,Id.Generation,Id.Equipment,S.Position.X,S.Position.Y,S.Position.Z,
            S.Speed,S.TravelYaw,int32(S.Rig),S.SwapStep,int32(S.IsDown()),int32(S.Recovery.Phase),S.Recovery.MountedStep,
            int32(B->IsRewinding()),int32(S.bGrounded),S.HitStep,S.ContactStep,Body ? Body->Id : History ? History->Key : uint64(0),
            Body ? Body->PartId : History ? History->Value : uint64(0),S.Life,int32(S.Toss.Phase),S.Toss.TargetPlayer);
        for (const auto& E : B->ConsumedInputs)
            Inputs.Appendf(TEXT("%llu,%llu,%llu,%llu,%.17g,%.17g,%d,%.9g\n"),Round,E.ConsumedStep,Id.Player,E.Sequence,
                E.Time,E.Capture,int32(E.Action),double(E.Value));
    }
    if (Committed==55)
    {
        TArray<uint8> Shared,Again;
        Check(Snapshot.Capture(Bikes,Mode.Clock,Shared) &&
            FFileHelper::SaveArrayToFile(Shared,*(Folder/FString::Printf(TEXT("snapshot-%llu.pb"),Round))),TEXT("capture"));
        const double Now=FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-Mode.RideStartCycles);
        if (!Old.IsEmpty()) Check(!Snapshot.Restore(Bikes,Mode.Clock,Now,Old),TEXT("accepted previous round"));
        if (Reverse) Check(Snapshot.Restore(Bikes,Mode.Clock,Now,Shared),TEXT("restore in flight"));
        Check(Snapshot.Capture(Bikes,Mode.Clock,Again) && Again==Shared,TEXT("snapshot mutation"));
        Old=MoveTemp(Shared);
    }
}

bool FGridRun::Save() const
{
    auto Write=[&](const TCHAR* Name,const FString& Data)
    {
        return FFileHelper::SaveStringToFile(Data,*(Folder/Name),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    };
    return Write(TEXT("steps.csv"),Steps) && Write(TEXT("tracks.csv"),Tracks) && Write(TEXT("inputs.csv"),Inputs) &&
        Write(TEXT("events.csv"),Interactions) && Visibility.Save(Folder);
}

bool FGridRun::Update()
{
    Check(FPlatformTime::Seconds()-Begin<100.,TEXT("timeout"));
    if (!Failed && !Draw.IsValid())
    {
        if (!Mode.InitialPositions.IsEmpty()) return false;
        Mode.GridTest=StaticCastSharedRef<FGridRun>(AsShared());
        Draw=View.OnEndDraw().AddLambda([this]()
        {
            if (Running && Committed) Visibility.Sample(View,Mode.Riders,Round,Committed);
        });
        Check(Start(),TEXT("start"));
    }
    if (!Complete()) return false;
    if (!Failed && Departure && !Departed)
    {
        Check(Withdraw(),TEXT("in-flight withdrawal"));
        if (!Failed) return false;
    }
    Running=false;
    if (Reverse) Check(Fault==2 && Prior.IsEmpty(),TEXT("missing fault"));
    if (!Failed && !Single && !Departure && Round==27001)
    {
        ++Round;
        Check(Start(),TEXT("rematch"));
        if (!Failed) return false;
    }
    if (Draw.IsValid()) View.OnEndDraw().Remove(Draw);
    Mode.GridTest.Reset();
    Check(Save(),TEXT("output"));
    return true;
}
#endif
