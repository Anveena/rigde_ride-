#include "RidgeGameMode.h"
#include "RideStreaming.h"
#include "Debug/RideBaseline.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Integration/RideInputFixture.h"
#include "Tests/Integration/SnapshotProbe.h"
#include "Tests/Integration/TravelSample.h"
#include "Tests/Integration/GridRun.h"
#endif
#include "World/Environment/ObjectDisplay.h"
#include "Simulation/Common/RideUnits.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "UI/HUD/RidgeHUD.h"
#include "Player/Input/RidgeViewport.h"
#include "UObject/ConstructorHelpers.h"

ARidgeGameMode::ARidgeGameMode()
{
    PrimaryActorTick.bCanEverTick = true;
    DefaultPawnClass = ARidgeBike::StaticClass();
    HUDClass = ARidgeHUD::StaticClass();
    static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
    static ConstructorHelpers::FObjectFinder<UMaterialInterface> Shape(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    BlockMesh = Cube.Object;
    BlockMaterial = Shape.Object;
}

void ARidgeGameMode::InitGame(const FString& MapName,const FString& Options,FString& ErrorMessage)
{
    if (auto* View=Cast<URidgeViewport>(GetGameInstance()->GetGameViewportClient()))
        View->Travel.Install(*GetWorld());
    Super::InitGame(MapName,Options,ErrorMessage);
}

void ARidgeGameMode::StartPlay()
{
    const auto& Launch=FRidgeLaunch::Get();
    auto* Viewport=Cast<URidgeViewport>(GetGameInstance()->GetGameViewportClient());
    if (Launch.MenuOnly)
    {
        Super::StartPlay();
        if (Viewport)
        {
            auto& Travel=Viewport->Travel;
            Travel.Phase=Travel.Error().IsEmpty() ? ERideTravel::Menu : ERideTravel::Failed;
            Viewport->BeginFrontEnd();
        }
        return;
    }
    if (Launch.Options==TEXT("help") || !Launch.Error.IsEmpty() ||
        !RideSurface::Ready())
    {
        Super::StartPlay();
        return;
    }
    if (RideSurface::Course().Straights.IsEmpty() || !Launch.LabTools()) Lab.Straight=INDEX_NONE;
    InspectionIndex=Launch.World.InspectionPoints.IndexOfByPredicate(
        [&](const auto& P){ return P.Name==Launch.Spawn; });
    ShowDebug=Launch.Debug;
    DebugPage=Launch.DebugPage==TEXT("contact") ? 1 : Launch.DebugPage==TEXT("events") ? 2 : 0;
    if (Launch.Fps && GEngine) GEngine->SetMaxFPS(Launch.Fps);
    if (Launch.Position.IsSet())
    {
        const auto& P=Launch.Position.GetValue();
        if (P.X<RideSurface::MinX() || P.X>RideSurface::EndX() || FMath::Abs(P.Y)>RideSurface::ExtentY())
        {
            UE_LOG(LogTemp,Error,TEXT("Spawn outside terrain: %s"),*P.ToString());
            FPlatformMisc::RequestExitWithStatus(false,2);
            return;
        }
    }
    UWorld& World = *GetWorld();
    if (!BuildScene(World))
    {
        Super::StartPlay();
        const FString Reason=TEXT("Invalid field geometry or object visual ")+Launch.Scene;
        if (Viewport && Viewport->Travel.State()==ERideTravel::Starting)
            Viewport->Travel.Recover(Reason);
        else
        {
            UE_LOG(LogTemp,Error,TEXT("%s"),*Reason);
            FPlatformMisc::RequestExitWithStatus(false,3);
        }
        return;
    }
    Super::StartPlay();
    if (Viewport && Viewport->Travel.State()==ERideTravel::Starting)
    {
        Viewport->ResumeRide();
    }
    else if (Viewport && Launch.Quick)
    {
        Viewport->QuickStart();
    }
    else if (Launch.DirectSession && !Launch.ExplicitQuick)
    {
        if (Viewport) Viewport->BeginLab();
        BeginRidePrototype();
    }
    else if (RideSurface::Course().HasDrills() && Launch.LabTools() && !Launch.ExplicitQuick)
    {
        if (Viewport) Viewport->BeginLab();
        SetPractice(RidePractice::ELayout::Free);
    }
    else if (Viewport)
    {
        Viewport->Travel.Phase=ERideTravel::Menu;
        Viewport->BeginFrontEnd();
    }
    else
    {
        BeginRidePrototype();
    }
}

void ARidgeGameMode::BeginRidePrototype()
{
    CloseGrid();
    BeginRide();
}

void ARidgeGameMode::BeginRide()
{
    // The device queue and the simulation must agree on the exact boundary.
    for (auto& T : Traces) T.Close();
    Traces.Reset();
    TraceOwners.Reset();
    RideStartCycles = FPlatformTime::Cycles64();
    Clock.Start(0.);
    auto* Viewport = Cast<URidgeViewport>(GetGameInstance()->GetGameViewportClient());
    if (Viewport) Viewport->BeginRideInput(RideStartCycles);
    InitialPositions.Reset();
    InitialVelocities.Reset();
    Streaming.Reset();
    if (FRideWorld::Get().Partition)
    {
        Streaming=MakeShared<FRideStreaming>(*GetWorld(),BlockMaterial,GetGameInstance()->GetLocalPlayers().Num());
        Journals.SetNum(Riders.Num());
        const auto& Config=FRidgeLaunch::Get();
        if (Grid) PrimeGrid();
        else
        for (const auto& Rider : Riders)
        {
            if (!Rider.IsValid()) continue;
            Rider->SetActorTickEnabled(false);
            Rider->Review={};
            Rider->GetSimulation().RestoreInput({});
            FVector P=Rider->GetActorLocation();
            const int32 Slot=InitialPositions.Num();
            if (!bInspecting && Slot<Config.Quick && Config.Position.IsSet() &&
                RidePractice::Describe(PracticeMode).Group==RidePractice::EGroup::Free)
            {
                const double Lane=Config.Quick==2 ? (Slot ? 190. : -190.) : 0.;
                P=Config.Position.GetValue()+FRotator(0.,Config.Yaw.Get(RideSurface::StartYaw()),0.).RotateVector(FVector(0.,Lane,0.));
            }
            InitialPositions.Add(P);
        }
        if (!InitialPositions.IsEmpty())
        {
#if WITH_DEV_AUTOMATION_TESTS
            FSnapshotProbe::Prime(InitialPositions,InitialVelocities);
#endif
            if (Viewport) Viewport->Travel.Phase=ERideTravel::Priming;
            Clock.Block(0.,true);
            return;
        }
    }
    StartReadyRide();
}

void ARidgeGameMode::StartReadyRide()
{
    auto* Viewport=Cast<URidgeViewport>(GetGameInstance()->GetGameViewportClient());
    const FString Session=FGuid::NewGuid().ToString(EGuidFormats::Digits);
    const auto& Launch = FRidgeLaunch::Get();
    const auto& Drill = RidePractice::Describe(PracticeMode);
    const bool Free = Drill.Group == RidePractice::EGroup::Free;
    FRideStart Start;
    Start.Rig = Drill.Rig;
    Start.UseStations = Launch.UseStations();
    Start.Mixed = Drill.Group == RidePractice::EGroup::Style || Launch.Review();
    Start.UseLoadout = Free && !Launch.Review();
    int32 Seat = 0;
    for (const auto& Rider : Riders)
    {
        if (Rider.IsValid())
        {
            if (Launch.Timing()) Rider->ConfigureLab(Lab);
            auto& Sim = Rider->GetSimulation();
            FBikeSimulation::FInputCursor Pending;
            if (Streaming) Pending=Sim.InputCursor();
            Rider->RestartSimulation(0., Start);
            if (Streaming)
            {
                Sim.RestoreInput(MoveTemp(Pending));
                Rider->SetActorTickEnabled(true);
            }
            if (Launch.LabTools()) Sim.SetPracticeLevel(Lab.Level);
            if (Grid) StartGridRider(*Rider);
            else if (Seat < Launch.Quick && Free)
            {
                check(Viewport);
                const auto& Selection = Viewport->GetSelection(Seat);
                if (!bInspecting)
                    Sim.ApplyStart(Selection.Rig,Launch.Position,Launch.Yaw,Launch.Speed,Launch.Quick==2 ? (Seat ? 190. : -190.) : 0.);
            }
            if (bInspecting && Free && Launch.World.InspectionPoints.IsValidIndex(InspectionIndex))
            {
                const auto& Point=Launch.World.InspectionPoints[InspectionIndex];
                Sim.SetSpawnHeading(Point.Yaw);
                Sim.ApplyStart(Seat<Launch.Quick ? Viewport->GetSelection(Seat).Rig : Sim.GetState().Rig,
                               {},Point.Yaw,Launch.Speed,0.);
            }
            Sim.SetStartGate(Launch.StartGate && Free);
            if (Rider->IsLocallyControlled())
            {
                const int32 Local=Sim.GetIdentity().Seat-1;
                if (!ensure(Local>=0 && Local<2)) return;
                if (Traces.Num()<=Local) { Traces.SetNum(Local+1); TraceOwners.SetNum(Local+1); }
                TraceOwners[Local]=Rider;
                auto& Trace=Traces[Local];
                if (!Trace.Start(Sim,Local+1,RideStartCycles,Session)) return;
                if (bInspecting && Launch.World.InspectionPoints.IsValidIndex(InspectionIndex))
                    Trace.ActiveSpawn=Launch.World.InspectionPoints[InspectionIndex].Name;
            }
            ++Seat;
        }
    }
    if (Viewport)
    {
        Viewport->Travel.Home.Players=GetGameInstance()->GetLocalPlayers().Num();
        Viewport->Travel.Started();
    }
    // A rejected second stream must never publish a partially ready session.
    Seat=0;
    for (const auto& Rider : Riders)
    {
        if (!Rider.IsValid()) continue;
        const auto& State=Rider->GetSimulation().GetState();
        UE_LOG(LogTemp,Display,TEXT("RidgeReady scene=%s seat=%d pos_cm=%s speed_kmh=%.2f yaw=%.2f rig=%d"),*Launch.Scene,
            int32(Rider->GetSimulation().GetIdentity().Seat),*State.Position.ToString(),RideUnits::ToKmh(State.Speed),State.Yaw,int32(State.Rig));
        ++Seat;
    }
#if WITH_DEV_AUTOMATION_TESTS
    RideBaseline::Ready(Viewport,ObjectActors.Num(),ObjectDisplay::Count(ObjectActors));
    FRideInputFixture::Start(Viewport,RideStartCycles);
    TArray<FBikeSimulation*,TInlineAllocator<16>> Participants;
    for (const auto& Rider : Riders) if (Rider.IsValid()) Participants.Add(&Rider->GetSimulation());
    FSnapshotProbe::Start(Participants,Clock,RideStartCycles);
    TravelSample=FTravelSample::Start(Viewport,Participants,RideStartCycles);
    if (GridTest) GridTest->Ready(Participants);
#endif
}

void ARidgeGameMode::SaveTraces(const TCHAR* Reason)
{
    for (auto& T : Traces) { T.Flush(); T.Save(Reason); }
}

void ARidgeGameMode::EndPlay(const EEndPlayReason::Type Reason)
{
#if WITH_DEV_AUTOMATION_TESTS
    TravelSample.Reset();
    RideBaseline::Finish();
#endif
    if (FRidgeLaunch::Get().Record) SaveTraces(TEXT("end"));
    for (auto& T : Traces) T.Close();
    CloseGrid();
    Streaming.Reset();
    Super::EndPlay(Reason);
}

void ARidgeGameMode::InspectObjects(const FKey& Key)
{
    const auto& Launch=FRidgeLaunch::Get();
    const auto& Points=Launch.World.InspectionPoints;
    if (!ShowDebug || !Clock.Running()) return;
    if (Key==EKeys::Insert)
    {
        ContactView=(ContactView+1)%3;
        for (auto& Actor : ObjectActors) if (Actor.IsValid()) Actor->SetActorHiddenInGame(ContactView==2);
        return;
    }
    if (Points.IsEmpty() || !Launch.Replay.IsEmpty() || Launch.Mode!=ERideMode::Free) return;
    if (Key==EKeys::RightBracket) InspectionIndex=(InspectionIndex+1)%Points.Num();
    else if (Key==EKeys::LeftBracket)
        InspectionIndex=(FMath::Max(0,InspectionIndex)+Points.Num()-1)%Points.Num();
    else if (InspectionIndex==INDEX_NONE) InspectionIndex=0;
    const auto& Point=Points[InspectionIndex];
    SaveTraces(TEXT("station"));
    for (int32 Seat=0;Seat<Riders.Num();++Seat)
    {
        if (!Riders[Seat].IsValid()) continue;
        const double Lane=Riders.Num()==1 ? 0. : (Seat==0 ? -190. : 190.);
        FVector P=FVector(Point.XY,0.)+FRotator(0.,Point.Yaw,0.).RotateVector(FVector(0.,Lane,0.));
        P.Z=RideSurface::Sample(P.X,P.Y).Height;
        Riders[Seat]->SetActorLocationAndRotation(P,FRotator(0.,Point.Yaw,0.));
    }
    bInspecting=true;
    BeginRidePrototype();
}

void ARidgeGameMode::DebugClock(const FKey& Key)
{
    if (!ShowDebug || !Clock.Running() || Clock.Blocked()) return;
    const double Now = FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-RideStartCycles);
    if (Key == EKeys::Period) Clock.SingleStep(Now);
    else if (Key == EKeys::Pause) Clock.TogglePause(Now);
    else Clock.ToggleSlowMotion(Now);
}

void ARidgeGameMode::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    if (!Clock.Running())
    {
        return;
    }

    if (ContactView && ShowDebug) ObjectDisplay::DrawContacts(*GetWorld());
    if (ContactView==2 && !ShowDebug)
    {
        ContactView=0;
        for (auto& Actor : ObjectActors) if (Actor.IsValid()) Actor->SetActorHiddenInGame(false);
    }
    if (Riders.RemoveAll([](const TWeakObjectPtr<ARidgeBike>& Rider) { return !Rider.IsValid(); }))
    {
        if (Streaming) Streaming->RosterChanged();
        // Never reassign a locked index when a local seat disappears.
        for (const auto& Rider : Riders)
        {
            Rider->GetSimulation().ClearToss();
        }
    }
    TArray<FBikeSimulation*, TInlineAllocator<16>> Bikes;
    for (const auto& Rider : Riders)
    {
        Bikes.Add(&Rider->GetSimulation());
    }
    if (Streaming)
    {
        if (Bikes.IsEmpty())
        {
            InitialPositions.Reset();
            Streaming->Begin(Bikes,Clock.StepIndex());
            Streaming->Pump(Bikes);
            return;
        }
        Streaming->Pump(Bikes);
        if (!InitialPositions.IsEmpty())
        {
            if (!Streaming->Prime(InitialPositions,InitialVelocities)) return;
            InitialVelocities.Reset();
            InitialPositions.Reset();
            Clock.Resume(FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-RideStartCycles));
            StartReadyRide();
            return;
        }
        if (Journals.Num()!=Bikes.Num()) Journals.SetNum(Bikes.Num());
    }
    const double Now = FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-RideStartCycles);
    const uint64 EndStep = Clock.BeginFrame(Now);
#if WITH_DEV_AUTOMATION_TESTS
    const uint64 FirstStep = Clock.StepIndex();
    const uint64 StartCycles = bMeasureRideSteps ? FPlatformTime::Cycles64() : 0;
#endif
    while (Clock.StepIndex() < EndStep)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (GridTest && GridTest->Complete()) break;
        if (!Clock.Blocked()) FRideInputFixture::Late(Clock.StepIndex());
#endif
        if (Grid && !QueueGridInput())
        {
            UE_LOG(LogTemp,Error,TEXT("Invalid grid or stale input source before step %llu"),Clock.StepIndex()+1);
            FPlatformMisc::RequestExitWithStatus(false,3);
            return;
        }
        if (Streaming && !Streaming->Begin(Bikes,Clock.StepIndex()))
        {
            if (!Clock.Blocked()) for (auto* Bike : Bikes) Bike->FreezeLiveInputs(Now);
            Clock.Block(Now);
            break;
        }
        if (!AdvanceRiders(Bikes))
        {
            if (!Clock.Blocked()) for (auto* Bike : Bikes) Bike->FreezeLiveInputs(Now);
            Clock.Block(Now);
            break;
        }
    }
    if (Grid) UpdateGridDisplay();
    for (auto& T : Traces) T.FlushIfDue();
#if WITH_DEV_AUTOMATION_TESTS
    if (bMeasureRideSteps && Clock.StepIndex() > FirstStep)
    {
        MeasuredCycles += FPlatformTime::Cycles64() - StartCycles;
        MeasuredSteps += Clock.StepIndex() - FirstStep;
    }
#endif
}

// Advance all seats before resolving interactions. Diagnostics capture the resolved step.
bool ARidgeGameMode::AdvanceRiders(TArrayView<FBikeSimulation*> Bikes)
{
#if WITH_DEV_AUTOMATION_TESTS
    RideBaseline::BeginStep();
    if (GridTest) GridTest->Before(Bikes);
#endif
    if (Streaming)
        for (int32 I=0;I<Bikes.Num();++I) Journals[I].Stage(*Bikes[I]);
    for (int32 I=0;I<Riders.Num();++I)
    {
        Riders[I]->AdvanceSimulation(Clock.NextStepTime(),Streaming.IsValid());
#if WITH_DEV_AUTOMATION_TESTS
        if (I==1 && Streaming && InjectSecondSeatMiss.IsValid)
        {
            FRideStreaming::Require(InjectSecondSeatMiss);
            InjectSecondSeatMiss.Init();
        }
#endif
    }
    Nearby.Reset();
    Nearby.Append(Branches);
    bool Valid=true;
    if (Streaming || RideSurface::Mountain())
    {
        TArray<FBikeSimulation*,TInlineAllocator<16>> Ordered;
        Ordered.Append(Bikes.GetData(),Bikes.Num());
        Valid=ensure(FBikeInteractions::Order(Ordered));
        if (Valid && RideSurface::Mountain())
            for (const auto* Bike : Ordered) RideSurface::Nearby(Bike->GetState().Position, Nearby);
    }
    TArray<FRideInteraction>* Audit=nullptr;
#if WITH_DEV_AUTOMATION_TESTS
    Audit=FSnapshotProbe::BeginStep();
    if (GridTest) Audit=GridTest->AfterRiders(Bikes);
    if (TravelSample)
    {
        TravelSample->Interactions.Reset();
        Audit=&TravelSample->Interactions;
    }
#endif
    if (Valid) FBikeInteractions::Resolve(Bikes,Nearby,Audit);
    if (Streaming)
    {
        Valid=Streaming->Finish(Valid);
        for (int32 I=0;I<Bikes.Num();++I) Journals[I].Finish(*Bikes[I],Valid);
    }
    if (!Valid)
    {
        if (Audit) Audit->Reset();
#if WITH_DEV_AUTOMATION_TESTS
        RideBaseline::AbortStep();
        if (GridTest) GridTest->Reject(Bikes);
#endif
        if (!Streaming || !ensure(Streaming->WaitingForRegion())) FPlatformMisc::RequestExitWithStatus(false,3);
        return false;
    }
    if (Clock.Blocked()) Clock.Resume(FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-RideStartCycles));
    Clock.AdvanceStep();
    if (Streaming)
    {
        for (const auto& Rider : Riders)
        {
            if (Rider->Review.Playing) ++Rider->Review.Skipped;
            else if (FRidgeLaunch::Get().Review()) Rider->Review.Record(Rider->GetSimulation());
        }
    }
    for (int32 Seat=0;Seat<Traces.Num();++Seat)
        if (TraceOwners[Seat].IsValid()) Traces[Seat].Capture(TraceOwners[Seat]->GetSimulation());
#if WITH_DEV_AUTOMATION_TESTS
    RideBaseline::EndStep(Bikes);
    FSnapshotProbe::Step(Bikes,Clock);
    if (TravelSample && TravelSample->Record(Bikes,Clock)) TravelSample.Reset();
    if (GridTest) GridTest->Commit(Bikes);
#endif

    for (int32 Seat=0;Seat<Traces.Num();++Seat)
        if (TraceOwners[Seat].IsValid()) Traces[Seat].Sample(TraceOwners[Seat]->GetSimulation());

    const auto& Launch = FRidgeLaunch::Get();
    if (!Launch.Timing()) return true;
    const bool Timed = Lab.Straight >= 0 || !RideSurface::Course().HasDrills() || !Launch.LabTools();
    const double Length = Lab.TimedLength();
    for (const auto& Rider : Riders) Rider->LabRun.Record(Rider->GetSimulation(), Timed, Length);
    return true;
}

bool ARidgeGameMode::IsThreatened(const ARidgeBike* Target) const
{
    for (const auto& Rider : Riders)
    {
        if (const ARidgeBike* Other = Rider.Get())
        {
            const FRideState& Attacker = Other->GetBikeState();
            const auto& Toss = Attacker.Toss;
            const auto& Id=Target->GetSimulation().GetIdentity();
            if (Toss.Active() && Toss.TargetPlayer==Id.Player && Toss.TargetGeneration==Id.Generation &&
                Toss.TargetLife==Target->GetBikeState().Life)
            {
                return true;
            }
            if (Other != Target && Attacker.AttackWindup > 0.0
                && FBikeInteractions::InReach(Attacker, Target->GetBikeState(), Attacker.AttackSide))
            {
                return true;
            }
        }
    }
    return false;
}

void ARidgeGameMode::RestartPlayer(AController* NewPlayer)
{
    if (!IsValid(NewPlayer) || FRidgeLaunch::Get().MenuOnly)
    {
        return;
    }

    // A newly joined human takes precedence over the solo practice pawn.
    if (PracticeMode != RidePractice::ELayout::Free)
    {
        SetPractice(RidePractice::ELayout::Free);
    }
    bool bFirst = true;
    for (auto It = GetWorld()->GetPlayerControllerIterator(); It; ++It)
    {
        if (It->Get() == NewPlayer)
        {
            break;
        }
        bFirst = false;
    }
    // Profile starts use the authored reference line. Preserve legacy paired lanes without a spawn.
    const auto& Course=FRideWorld::Get();
    const bool Solo=FRidgeLaunch::Get().Quick==1 && !Course.Profile.IsEmpty() &&
        (Course.StartXY.IsSet() || !Course.InspectionPoints.IsEmpty());
    const double StartY = Solo ? 0. : (bFirst ? -190.0 : 190.0);
    const FVector Start=RideSurface::Start(StartY);
    RestartPlayerAtTransform(NewPlayer, FTransform(Start));
    if (ARidgeBike* Bike = Cast<ARidgeBike>(NewPlayer->GetPawn()))
    {
        const auto* PC=Cast<APlayerController>(NewPlayer);
        const auto* Local=PC ? PC->GetLocalPlayer() : nullptr;
        const int32 Guest=Local ? Local->GetLocalPlayerIndex() : INDEX_NONE;
        if (!ensure(Guest==0 || Guest==1)) return;
        // Bind once to a logical guest, independent of actor creation or later view order.
        const uint64 Key=Guest==0 ? 101 : 102;
        Bike->GetSimulation().SetIdentity({Key,1000+Key,uint32(Guest+1),++GuestGeneration[Guest]});
        Riders.AddUnique(Bike);
        Bike->AddTickPrerequisiteActor(this);
        if (FRidgeLaunch::Get().LabTools() && Clock.Running()) SetPractice(RidePractice::ELayout::Free);
    }
}
