#if WITH_DEV_AUTOMATION_TESTS
#include "TravelSample.h"
#include "Async/Fundamental/Scheduler.h"
#include "HAL/Event.h"
#include "Tasks/Task.h"
#include "RidgeClientInput.h"
#include "Framework/RidgeGameMode.h"
#include "Framework/RideStreaming.h"
#include "Launch/RidgeLaunch.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Environment/ObjectDisplay.h"
#include "World/Terrain/MountainData.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "HAL/MemoryMisc.h"

#include "Framework/RideVideoMemory.h"

DEFINE_LOG_CATEGORY_STATIC(LogRideTravel, Warning, All);

namespace
{
    // Worker and STATGROUP_Threads names are interned on first use. Exercise
    // both queues before the two warm-up circuits. Do not change UE thread
    // limits, omit any FNames, or let warm-up jobs overlap sampled visits.
    void WarmTravelWorkers()
    {
        const uint32 Count=LowLevelTasks::FScheduler::Get().GetMaxNumWorkers();
        const int32 Before=FName::GetNumAnsiNames()+FName::GetNumWideNames();
        for (auto Priority : {UE::Tasks::ETaskPriority::High,UE::Tasks::ETaskPriority::BackgroundNormal})
        {
            FEventRef Release(EEventMode::ManualReset);
            TArray<UE::Tasks::FTask> Jobs;
            Jobs.Reserve(Count);
            for (uint32 I=0;I<Count;++I)
                Jobs.Add(UE::Tasks::Launch(UE_SOURCE_LOCATION,[&Release]()
                {
                    // Bounded waits ask the normal scheduler for standby workers.
                    Release->Wait(250);
                },Priority));
            FPlatformProcess::SleepNoStats(.1f);
            Release->Trigger();
            for (const auto& Job : Jobs) Job.Wait();
        }
        UE_LOG(LogRideTravel,Display,TEXT("TravelWarm jobs=%u before=%d after=%d"),2*Count,Before,
               FName::GetNumAnsiNames()+FName::GetNumWideNames());
    }

    FString TravelReports() { return FPaths::ProjectSavedDir()/TEXT("Reports/Tests/Lifecycle"); }
    FString Fixtures() { return FPaths::ProjectSavedDir()/TEXT("Temp/Lifecycle"); }
    constexpr uint64 SampleSteps=120;
    constexpr auto Encoding=FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM;


}

TSharedPtr<FTravelSample> FTravelSample::Start(URidgeViewport* View,TArrayView<FBikeSimulation*> Bikes,uint64 Origin)
{
    if (!View || !UE_LOG_ACTIVE(LogRideTravel,Verbose) ||
        !IFileManager::Get().FileExists(*(Fixtures()/TEXT("sample.enable"))) ||
        FRidgeLaunch::Get().Scene!=TEXT("CollisionLab") || (FRideWorld::Get().Visuals.IsEmpty() && !FRideWorld::Get().Partition)) return {};
    auto Sample=MakeShared<FTravelSample>();
    const auto& Trip=View->Travel;
    Sample->World=Trip.WorldId();
    Sample->Round=Trip.RoundId();
    Sample->Generation=FRideWorld::Get().Contacts.ForQuery().Generation();
    // Real bindings must validate for every sample. A second diagnostic binding
    // gives separate processes the same two envelope keys for hash comparison.
    if (!Sample->Live.Bind(Trip.WorldId(),Trip.RoundId(),TEXT("cycle")) ||
        !Sample->Reference.Bind(18001,18002,TEXT("cycle")))
    {
        UE_LOG(LogTemp,Error,TEXT("Cannot bind travel sample"));
        return {};
    }
    Sample->File=TravelReports()/FString::Printf(TEXT("%llu.csv"),Trip.RoundId());
    Sample->Rows=TEXT("step,state,events,contacts,inputs\n");
    const auto Keys=IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    View->InputKey(FInputKeyEventArgs(View->Viewport,Keys,EKeys::W,IE_Pressed,Origin-1));
    for (int32 Seat=0;Seat<Bikes.Num();++Seat)
    {
        auto& Bike=*Bikes[Seat];
        const auto Cursor=Bike.InputCursor();
        if (!Cursor.Pending.IsEmpty() || Cursor.NextSequence!=1 || Cursor.Replay || Bike.GetStepIndex())
            UE_LOG(LogTemp,Error,TEXT("Stale input or clock"));
        using E=ERideAction;
        Bike.Enqueue({.001,E::Pedal,1.f,.001});
        Bike.Enqueue({.173,E::Steer,Seat ? -.25f : .25f,.173});
        Bike.Enqueue({.32,E::Steer,0.f,.32});
        Bike.Enqueue({.45,E::Jump,1.f,.45});
        Bike.Enqueue({.59,E::Jump,0.f,.59});
        Bike.Enqueue({.75,E::Pedal,0.f,.75});
        Bike.Enqueue({.85,E::Brake,1.f,.85});
    }
    return Sample;
}

bool FTravelSample::Record(TArrayView<FBikeSimulation*> Bikes,const FRideClock& Clock)
{
    FString S,E,C;
    const auto Current=FRideWorld::Get().Contacts.ForQuery().Generation();
    if (Generation!=Current)
    {
        if (World!=FRideTravel::WorldId() || !Live.Bind(World,Round,TEXT("cycle")) ||
            !Reference.Bind(18001,18002,TEXT("cycle")))
        {
            UE_LOG(LogTemp,Error,TEXT("Travel sample crossed world"));
            return true;
        }
        Generation=Current;
    }
    if (!Live.Sample(Bikes,S,E,C,Interactions) || !Reference.Sample(Bikes,S,E,C,Interactions))
    {
        UE_LOG(LogTemp,Error,TEXT("Travel sample failed %s %s"),*Live.Error,*Reference.Error);
        return true;
    }
    int32 Count=0;
    for (auto* Bike : Bikes) Count+=Bike->ConsumedInputs.Num();
    Rows+=FString::Printf(TEXT("%llu,%s,%s,%s,%d\n"),Clock.StepIndex(),*S,*E,*C,Count);
    if (Clock.StepIndex()<SampleSteps) return false;
    if (!FFileHelper::SaveStringToFile(Rows,*File,Encoding))
        UE_LOG(LogTemp,Error,TEXT("Travel sample save failed"));
    return true;
}

class FWorldCycle final : public IAutomationLatentCommand
{
    FAutomationTestBase& Test;
    const int32 Players;
    const bool Cold;
    struct FVisit { int32 Loop; FString Label; };
    TArray<FVisit> Visits;
    int32 Index=0,Frames=0,PreviousNames=0,EntryCount=0;
    bool Waiting=false;
    FInputDeviceId Pad=INPUTDEVICEID_NONE;
    TWeakObjectPtr<UWorld> Old;
    TArray<TWeakObjectPtr<AActor>> OldActors;
    TWeakPtr<FResidentRide> Cancelled,Previous;
    FContactScene::FHandle Handle;
    TSet<uint64> Worlds,Rounds;
    uint64 Started=0;
    const double Deadline=FPlatformTime::Seconds()+600.;
    const FString File=TravelReports()/TEXT("resources.csv");

    bool Fail(const FString& What)
    {
        Test.AddError(FString::Printf(TEXT("visit=%d %s"),Index,*What));
        return true;
    }

    bool Record(URidgeViewport& View,ARidgeGameMode& Mode,const FVisit& Visit)
    {
        const auto& Trip=View.Travel;
        auto& World=*View.GetWorld();
        const auto& W=FRideWorld::Get();
        const auto& C=W.Contacts.ForQuery();
        const auto& M=MountainMap::Data();
        if (Old.IsValid() || Cancelled.IsValid() || Previous.IsValid() || Trip.Pending || C.Resolve(Handle))
            Test.AddError(TEXT("Old world, request, resident data or contact handle survived"));
        Previous=Trip.ResidentForTest();
        for (auto Actor : OldActors)
            if (Actor.IsValid()) Test.AddError(TEXT("Surviving actor ")+Actor->GetPathName());
        OldActors.Reset();
        Old=&World;
        Handle=C.Handle(0);
        int32 Suns=0,Fogs=0,Bikes=0,Components=0;
        for (TActorIterator<AActor> It(&World);It;++It)
        {
            OldActors.Add(*It);
            Components+=It->GetComponents().Num();
            Suns+=It->IsA<ADirectionalLight>();
            Fogs+=It->IsA<AExponentialHeightFog>();
            Bikes+=It->IsA<ARidgeBike>();
        }
        const bool Menu=Visit.Label==TEXT("menu");
        const auto& Locals=View.GetGameInstance()->GetLocalPlayers();
        const int32 Count=Menu ? 0 : Players;
        int32 Visuals=ObjectDisplay::Count(Mode.ObjectActors);
        if (W.Partition)
        {
            if (!Mode.Streaming || !W.Contacts.Published || Visuals || !W.Visuals.IsEmpty()) return false;
            const auto P=Mode.Streaming->Inspect();
            if (!P.Idle || P.Waiting || P.Visible!=C.Bodies.Num() || P.Safe!=Mode.Clock.StepIndex()) return false;
            Visuals=P.Visible;
        }
        if (Bikes!=Count || Mode.Riders.Num()!=Count || Mode.Traces.Num()!=Count ||
            Suns!=(Menu ? 0 : 2) || Fogs!=(Menu ? 0 : 1) || (!W.Partition && Visuals!=W.Visuals.Num()) ||
            !Mode.Partners.IsEmpty() || !Mode.PracticeTree.IsEmpty() || !Mode.Branches.IsEmpty() ||
            Mode.GetPracticeMode()!=RidePractice::ELayout::Free || Mode.Lab.GravityIndex || Mode.Lab.DragIndex ||
            Mode.Lab.Level || Mode.ContactView || View.IsFrontEndActive()!=Menu ||
            Locals.Num()!=FMath::Max(1,Count) || !View.Seats.HasKeyboard() ||
            (!Cold && Players==2 && (View.Seats.Pad(1)!=Pad || !View.IsSeatConnected(1))))
            Test.AddError(FString::Printf(TEXT("Unexpected actors, practice or seats %s bikes=%d riders=%d traces=%d locals=%d keyboard=%d pad=%d"),
                *Visit.Label,Bikes,Mode.Riders.Num(),Mode.Traces.Num(),Locals.Num(),View.Seats.HasKeyboard(),View.IsSeatConnected(1)));
        if (Menu)
        {
            if (Trip.WorldId() || Trip.RoundId() || !C.Instances.IsEmpty() || !C.Bodies.IsEmpty() ||
                !M.Line.IsEmpty() || !M.Trees.IsEmpty() || !C.Labels.IsEmpty() || !C.PartNames.IsEmpty() ||
                M.Roads.Active() || !W.Profile.IsEmpty() || Mode.Clock.Running()) return false;
        }
        else
        {
            if (!Trip.WorldId() || !Trip.RoundId() || Worlds.Contains(Trip.WorldId()) || Rounds.Contains(Trip.RoundId()))
                return false;
            Worlds.Add(Trip.WorldId());
            Rounds.Add(Trip.RoundId());
            if (Players==2 && (Locals[0]->Size.X!=.5 || Locals[1]->Size.X!=.5 ||
                Locals[0]->Origin.X!=0. || Locals[1]->Origin.X!=.5)) return false;
            const bool Park=Visit.Label==TEXT("C");
            const bool Lab=Visit.Label==TEXT("B") || Visit.Label==TEXT("retry");
            const FString Expected=Park ? TEXT("StylePark") : Lab ? TEXT("RideLab") : TEXT("CollisionLab");
            if (FRidgeLaunch::Get().Scene!=Expected || RideSurface::Mountain()!=Park ||
                FRidgeLaunch::Get().LabTools()!=Lab || (Park && (!M.Roads.Active() || M.Line.IsEmpty())) ||
                (Lab && !W.HasDrills()) || !RideSurface::Ready() ||
                (Visit.Label.StartsWith(TEXT("A")) && (Visuals<1 || C.Bodies.IsEmpty()))) return false;
            for (int32 I=0;I<Count;++I)
            {
                auto* Bike=View.FindBike(I);
                if (!Bike || Bike->GetSimulation().GetIdentity().Player!=uint64(101+I) ||
                    Bike->GetSimulation().GetIdentity().Equipment!=uint64(1101+I) ||
                    View.GetSelection(I).Rider!=(I==0 ? 1 : 0) || !Bike->GetSimulation().GetStepIndex()) return false;
            }
        }
        int64 Bytes=C.Instances.GetAllocatedSize()+C.Labels.GetAllocatedSize()+C.PartNames.GetAllocatedSize();
        for (const auto& Part : C.PartNames) Bytes+=Part.Value.GetAllocatedSize();
        const int32 Names=FName::GetNumAnsiNames()+FName::GetNumWideNames();
        if (Names!=PreviousNames)
        {
            const auto Entries=FName::DebugDump();
            if (EntryCount)
                for (int32 I=EntryCount;I<Entries.Num();++I)
                    if (!Entries[I]->IsNumbered())
                        UE_LOG(LogRideTravel,Display,TEXT("TravelName %d %s %s"),Visit.Loop,*Visit.Label,*Entries[I]->GetPlainNameString());
            EntryCount=Entries.Num();
            PreviousNames=Names;
        }
        FGenericMemoryStats Heap;
        GMalloc->GetAllocatorStats(Heap);
        const auto Memory=FPlatformMemory::GetStats();
        uint64 Budget;
        const uint64 Gpu=RideVideoMemory(Budget);
        // UE sparse maps count their embedded bit arrays even before the
        // first insert. Keep the raw G15 number and measure a fresh empty pair.
        const int64 EmptyBytes=decltype(C.Instances){}.GetAllocatedSize()+decltype(C.PartNames){}.GetAllocatedSize();
        if (!Gpu || (Menu && Bytes!=EmptyBytes))
            Test.AddError(FString::Printf(TEXT("VRAM=%llu mapping=%lld empty=%lld"),Gpu,Bytes,EmptyBytes));
        const auto Row=FString::Printf(
            TEXT("%d,%s,%u,%llu,%llu,%llu,%llu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%lld,%lld,%d,%d,%d,%d,%lld,%llu,%llu,%llu,%llu\n"),
            Visit.Loop,*Visit.Label,FPlatformProcess::GetCurrentProcessId(),Trip.RequestId(),Trip.WorldId(),Trip.RoundId(),
            C.Generation(),Count,OldActors.Num(),Components,Suns,Fogs,Visuals,C.Bodies.Num(),C.Instances.Num(),C.PartNames.Num(),
            Bytes,EmptyBytes,M.Line.Num(),M.Trees.Num(),GUObjectArray.GetObjectArrayNumMinusAvailable(),
            Names,int64(FName::GetNameTableMemorySize()),uint64(Memory.UsedPhysical),uint64(Memory.UsedVirtual),Gpu,
            uint64(Heap.FindRef(TEXT("TotalAllocated"))));
        UE_LOG(LogRideTravel,Display,TEXT("TravelVisit %s"),*Row);
        return FFileHelper::SaveStringToFile(Row,*File,Encoding,&IFileManager::Get(),FILEWRITE_Append);
    }

public:
    FWorldCycle(FAutomationTestBase& InTest,int32 InPlayers,bool InCold)
        : Test(InTest),Players(InPlayers),Cold(InCold)
    {
        if (Cold) { Visits.Add({0,TEXT("A")}); return; }
        for (const auto* Name : {TEXT("missing"),TEXT("corrupt"),TEXT("invalid"),TEXT("cancel"),TEXT("field")})
            Visits.Add({0,Name});
        for (int32 I=1;I<=22;++I)
        {
            for (const auto* Name : {TEXT("A"),TEXT("menu"),TEXT("B"),TEXT("retry"),TEXT("C"),TEXT("A2"),TEXT("menu")})
                Visits.Add({I,Name});
            Visits.Add({I,FString::Printf(TEXT("fresh%02d"),I)});
            Visits.Add({I,TEXT("menu")});
        }
        for (const auto* Name : {TEXT("numeric"),TEXT("menu"),TEXT("letters"),TEXT("menu")})
            Visits.Add({23,Name});
    }

    virtual bool Update() override
    {
        auto* View=Cast<URidgeViewport>(GEngine->GameViewport);
        if (!View || FPlatformTime::Seconds()>Deadline) return Fail(TEXT("timeout or missing viewport"));
        auto& Trip=View->Travel;
        if (!Index && !Waiting)
        {
            if (!FFileHelper::SaveStringToFile(
                TEXT("loop,visit,pid,request,world,round,generation,players,actors,components,suns,fogs,visuals,bodies,instances,parts,mapBytes,emptyBytes,guide,trees,objects,names,nameBytes,rss,commit,vram,heap\n"),*File,Encoding))
                return Fail(TEXT("resources.csv"));
            if (!Cold)
            {
                if (!View->IsFrontEndActive() || Trip.Rematch()) return Fail(TEXT("initial menu"));
                WarmTravelWorkers();
                auto& Mapper=IPlatformInputDeviceMapper::Get();
                View->ClaimKeyboard();
                View->Selections[0].Rider=1;
                if (Players==2)
                {
                    View->bDualRide=true;
                    Pad=Mapper.AllocateNewInputDeviceId();
                    Mapper.Internal_MapInputDeviceToUser(Pad,Mapper.GetPrimaryPlatformUser(),EInputDeviceConnectionState::Connected);
                    View->JoinPad(Pad);
                }
            }
        }
        const auto& Visit=Visits[Index];
        const FString& Name=Visit.Label;
        if (!Waiting)
        {
            Waiting=true;
            Frames=0;
            if (Cold) return false;
            Trip.FixtureDirectory.Reset();
            const bool Fixture=Name.StartsWith(TEXT("fresh")) || Name==TEXT("numeric") || Name==TEXT("letters") ||
                Name==TEXT("missing") || Name==TEXT("corrupt") || Name==TEXT("field");
            if (Fixture) Trip.FixtureDirectory=Fixtures()/Name;
            FRideDestination Target;
            Target.Scene=Name==TEXT("B") ? TEXT("RideLab") : (Name==TEXT("C") || Name==TEXT("field")) ? TEXT("StylePark") : TEXT("CollisionLab");
            Target.Players=Players;
            if (Name==TEXT("invalid")) Target.Spawn=TEXT("UnknownPoint");
            if (Name==TEXT("cancel") || Name==TEXT("A"))
            {
                const auto Superseded=Trip.Load({TEXT("StylePark"),{},TEXT("Start"),{},Players});
                Trip.Pump(*View);
                Cancelled=Trip.Pending;
                if (!Superseded || !Cancelled.IsValid()) return Fail(TEXT("request not staged"));
                if (Name==TEXT("cancel"))
                {
                    if (!Trip.Cancel(Superseded) || Trip.Complete(Superseded) || Cancelled.IsValid())
                        return Fail(TEXT("cancel"));
                    return false;
                }
                Started=Trip.Load(Target);
                if (Trip.Cancel(Superseded) || Trip.Complete(Superseded) || Cancelled.IsValid())
                    return Fail(TEXT("late callback"));
            }
            else if (Name==TEXT("menu")) Started=Trip.ReturnToMenu();
            else if (Name==TEXT("retry")) Started=Trip.Rematch();
            else Started=Trip.Load(Target);
            if (!Started) return Fail(TEXT("request rejected ")+Name);
            return false;
        }
        if (Trip.Busy() || ++Frames<6) return false;
        if (Visit.Loop==0 && !Cold)
        {
            const bool Cancel=Name==TEXT("cancel");
            if (Name==TEXT("field") && (Trip.WorldId() || Trip.RequestId()!=Started))
                return Fail(TEXT("incomplete rollback"));
            if (Trip.State()!=(Cancel ? ERideTravel::Cancelled : ERideTravel::Failed) || !View->IsFrontEndActive() ||
                Trip.Pending || Trip.RoundId() || (!Cancel && Trip.Error().IsEmpty())) return Fail(TEXT("unsafe rejection ")+Name);
            UE_LOG(LogRideTravel,Display,TEXT("TravelRejected %s %s"),*Name,*Trip.Error());
        }
        else
        {
            if (Trip.State()!=(Name==TEXT("menu") ? ERideTravel::Menu : ERideTravel::Playing) ||
                Trip.RequestId()!=Started || !Trip.Error().IsEmpty()) return Fail(Name+TEXT(" ")+Trip.Error());
            auto* Mode=View->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
            if (!Mode) return Fail(TEXT("game mode"));
            // Two full warm-up circuits, including sustained riding on the
            // generated field. Keep the first 120 steps of every A unchanged.
            const uint64 Steps=Visit.Loop>0 && Visit.Loop<=2 ? 300 : Name.StartsWith(TEXT("A")) ? SampleSteps : 1;
            if (Name!=TEXT("menu") && Mode->Clock.StepIndex()<Steps) return false;
            if (Mode->Streaming && !Mode->Streaming->Inspect().Idle) return false;
            if (!Record(*View,*Mode,Visit)) return Fail(TEXT("resource/seat invariant ")+Name);
            if (!Cold && Mode->Streaming)
            {
                // Leave a genuine in-flight request behind on each map switch.
                auto& Stream=*Mode->Streaming;
                const FVector Far(3980000.125,-3610000.25,240.);
                Stream.DelayCompletion(1000);
                if (!Stream.Register({FRideStreaming::ESource::AI,22,FBox(Far,Far).ExpandBy(300.),
                                      Mode->Clock.StepIndex()+120,false})) return Fail(TEXT("travel request"));
                TArray<FBikeSimulation*,TInlineAllocator<2>> Bikes;
                for (const auto& Rider : Mode->Riders) Bikes.Add(&Rider->GetSimulation());
                Stream.Pump(Bikes);
                if (!Stream.Inspect().Pending) return Fail(TEXT("missing in-flight job"));
            }
            if (Name==TEXT("B"))
            {
                Mode->LabKey(EKeys::LeftBracket);
                Mode->CycleContactPractice();
                if (!Mode->Lab.GravityIndex || Mode->GetPracticeMode()==RidePractice::ELayout::Free)
                    return Fail(TEXT("practice mutation"));
            }
            if (Name!=TEXT("menu"))
                View->FindBike(0)->SubmitInput({500.,ERideAction::Jump,1.f});
        }
        Waiting=false;
        return ++Index==Visits.Num();
    }
};

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FColdSingleTravel,"RidgeTravel.ColdSingle",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FColdSingleTravel::RunTest(const FString&)
{
    ADD_LATENT_AUTOMATION_COMMAND(FWorldCycle(*this,1,true));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FColdSplitTravel,"RidgeTravel.ColdSplit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FColdSplitTravel::RunTest(const FString&)
{
    ADD_LATENT_AUTOMATION_COMMAND(FWorldCycle(*this,2,true));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCycleSingleTravel,"RidgeTravel.CycleSingle",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FCycleSingleTravel::RunTest(const FString&)
{
    ADD_LATENT_AUTOMATION_COMMAND(FWorldCycle(*this,1,false));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCycleSplitTravel,"RidgeTravel.CycleSplit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FCycleSplitTravel::RunTest(const FString&)
{
    ADD_LATENT_AUTOMATION_COMMAND(FWorldCycle(*this,2,false));
    return true;
}

#endif
