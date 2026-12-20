#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Tests/World/RideLabFixture.h"
#include "World/Terrain/RideSurface.h"
#include "Tests/Gameplay/StyleInputTest.h"
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "ProceduralMeshComponent.h"
#include "Simulation/Bike/BikeContact.h"
#include "Framework/RidgeGameMode.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "InputKeyEventArgs.h"
#include "UnrealClient.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabTest, "RidgeLab.Course",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Launch with --scene RideLab"), RideLab::Active())) return false;
    using namespace RideLab;
    auto Run = [](FSetup Setup, int32 Code = 0, bool Pedal = true)
    {
        FBikeSimulation Sim;
        FRun Stats;
        const auto Tuning = Setup.Tuning();
        Sim.Start(0.,FVector(Setup.StartX(),-190.,0.));
        Sim.SetPracticeLevel(Setup.Level);
        if (Pedal) Sim.Enqueue({0.,ERideAction::Pedal,1});
        for (int32 I = 1; I <= 120*90; ++I)
        {
            const double Time = I * FBikeSimulation::Step;
            Sim.AdvanceTo(Time,Tuning);
            Stats.Record(Sim, Setup.Straight >= 0);
            if (Code && Sim.GetState().TakeoffStep == uint64(I)) StyleTest::Chord(Sim, Time+.05, Code);
            if (Stats.Finish || Stats.Air || Sim.GetState().IsDown()) break;
        }
        return TPair<FRun,FRideState>(Stats,Sim.GetState());
    };

    FSetup Setup;
    double LastPeak = 0.;
    for (int32 I = 0; I < UE_ARRAY_COUNT(Grades); ++I)
    {
        Setup.Straight = I;
        const double X = Setup.StartX();
        TestTrue(TEXT("Uniform 600 m grade"), FMath::IsNearlyEqual(
            RideSurface::Sample(X+TimedLength,0.).Height - RideSurface::Sample(X,0.).Height, TimedLength*Grades[I], .001));
        const auto R = Run(Setup);
        const auto& S = R.Key;
        AddInfo(FString::Printf(TEXT("Grade %.0f%% peak %.2f km/h 0-60 %.3f s 100m %.3f s 600m %.3f s"),
            Grades[I]*100., S.Peak,S.ToSixty,S.Hundred,S.Finish));
        TestTrue(TEXT("Faster downhill with ordered splits"), S.Peak > LastPeak && S.ToSixty > 0.
            && S.ToSixty < S.Hundred && S.Hundred < S.Finish && !R.Value.CrashStep);
        LastPeak = S.Peak;
    }
    const double Coast = Run(Setup,0,false).Key.Peak;
    Setup.DragIndex = 2;
    TestTrue(TEXT("Double drag slows descent"), Run(Setup,0,false).Key.Peak < Coast);
    Setup = {};
    Setup.Straight = INDEX_NONE;
    double LastAir = 0.;
    for (int32 I = 0; I < 3; ++I)
    {
        Setup.Jump = I;
        const auto R = Run(Setup,1);
        AddInfo(FString::Printf(TEXT("Jump %d air %.3f s clearance %.2f m score %d"),I+1,
            R.Key.Air,R.Key.Height,R.Value.TrickScore));
        TestTrue(TEXT("Longer clean flights"), R.Key.Air > LastAir && !R.Key.Failed && R.Value.TrickScore > 0);
        LastAir = R.Key.Air;
    }
    Setup.GravityIndex = 1;
    TestTrue(TEXT("Low gravity lengthens flight"), Run(Setup).Key.Air > LastAir);
    Setup.GravityIndex = 2;
    TestTrue(TEXT("High gravity shortens flight"), Run(Setup).Key.Air < LastAir);
    Setup.GravityIndex = 0;
    Setup.Level = 2;
    for (const auto& Move : RideStyle::List(ERideRig::Bike))
    {
        const auto R = Run(Setup,Move.Code);
        TestTrue(FString::Printf(TEXT("Big air scores %s"),Move.Name),
            R.Value.TrickScore > 0 && !R.Key.Failed && R.Value.Move().Code == Move.Code);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabSurfaceTest, "RidgeLab.Surface",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabSurfaceTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active() || !GEngine->GameViewport) return false;
    UWorld* World = GEngine->GameViewport->GetWorld();
    UProceduralMeshComponent* Terrain = nullptr;
    for (TActorIterator<AActor> It(World); It; ++It)
    {
        auto* Mesh = It->FindComponentByClass<UProceduralMeshComponent>();
        if (Mesh && Mesh->GetFName() == TEXT("OpenSlope"))
        {
            Terrain = Mesh;
            break;
        }
    }
    if (!TestNotNull(TEXT("Generated course mesh"),Terrain)) return false;

    // Sample the rendered triangle edges, including where a sideways front
    // wheel reaches past the limit on the simulated center of the bike.
    constexpr double Reach = RideLab::HalfWidth - 40. + BikeContact::HalfBase;
    int32 Samples = 0, Left = 0, Right = 0;
    double MaxLift = 0., MaxDip = 0., MaxBank = 0.;
    auto Probe = [&](const FVector& Point)
    {
        if (Point.X < RideLab::StartX || Point.X > RideLab::End || FMath::Abs(Point.Y) > Reach + .001) return;
        const double Offset = Point.Z - RideSurface::Sample(Point.X,Point.Y).Height;
        ++Samples;
        MaxLift = FMath::Max(MaxLift,Offset);
        MaxDip = FMath::Max(MaxDip,-Offset);
        if (FMath::Abs(Point.Y) >= Reach - .001)
        {
            if (Point.Y < 0.) ++Left;
            else ++Right;
            MaxBank = FMath::Max(MaxBank,FMath::Abs(Offset));
        }
    };
    const FTransform Transform = Terrain->GetComponentTransform();
    for (int32 I = 0; I < Terrain->GetNumSections(); ++I)
    {
        const auto& Section = *Terrain->GetProcMeshSection(I);
        auto Vertex = [&](int32 Index)
        {
            return Transform.TransformPosition(FVector(Section.ProcVertexBuffer[Section.ProcIndexBuffer[Index]].Position));
        };
        for (int32 J = 0; J < Section.ProcIndexBuffer.Num(); J += 3)
        for (int32 K = 0; K < 3; ++K)
        {
            const FVector A = Vertex(J+K), B = Vertex(J+(K+1)%3);
            Probe(A);
            Probe((A+B)*.5);
            for (double Y : {-Reach,Reach})
            {
                if ((A.Y < Y) != (B.Y < Y))
                    Probe(FMath::Lerp(A,B,(Y-A.Y)/(B.Y-A.Y)));
            }
        }
    }
    AddInfo(FString::Printf(TEXT("%d edge samples, maximum rise %.3f cm, dip %.3f cm, bank error %.3f cm"),
        Samples,MaxLift,MaxDip,MaxBank));
    TestTrue(TEXT("Both verges support a sideways wheel"),Left && Right && MaxBank < .1);
    TestTrue(TEXT("Road paint follows the riding surface within 6 mm"),MaxLift < .6 && MaxDip < .1);

    // No scenery may intrude into the lane.
    for (TActorIterator<AStaticMeshActor> It(World); It; ++It)
    {
        const FBox Bounds = It->GetComponentsBoundingBox(true);
        for (double X = RideLab::StartX; X <= FMath::Min(RideLab::End,Bounds.Max.X); X += 100.)
        {
            if (Bounds.IsInside(FVector(X,0.,RideSurface::Sample(X,0.).Height)))
            {
                AddError(FString::Printf(TEXT("Course crosses %s at %.1f m"),*It->GetName(),X*.01));
                return false;
            }
        }
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabFieldTest, "RidgeLab.Field",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabFieldTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    FBikeSimulation Seats[16];
    TArray<FBikeSimulation*> Field;
    for (auto& Bike : Seats) Field.Add(&Bike);
    RideLab::FSetup Setup;
    Setup.Straight = 2;
    const auto Tuning = Setup.Tuning();
    double FirstFinish = 0.;
    for (int32 Heat = 0; Heat < 2; ++Heat)
    {
        RideLab::FRun Runs[16];
        for (int32 I = 0; I < 16; ++I)
        {
            Seats[I].Start(0.,FVector(Setup.StartX(), (I-7.5)*160., 0.));
            Seats[I].SetIdentity({101u + I, 201u + I, 1u + I, 1});
            Seats[I].Enqueue({0.,ERideAction::Pedal,1});
        }
        for (int32 Tick = 1; Tick <= 120*35; ++Tick)
        {
            for (auto& Bike : Seats) Bike.AdvanceTo(Tick * FBikeSimulation::Step,Tuning);
            FBikeInteractions::Resolve(Field);
            for (int32 I = 0; I < 16; ++I) Runs[I].Record(Seats[I],true);
        }
        if (!Heat) FirstFinish = Runs[0].Finish;
        for (const auto& Run : Runs)
            TestTrue(TEXT("All 16 clear 600 m and retain the same result after restart"),
                Run.Finish > 0. && Run.Finish == FirstFinish);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabClientTest, "RidgeLab.Client",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabClientTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!RideLab::Active() || !View || View->IsFrontEndActive()) return false;
    auto* Mode = View->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    auto* Rider = Cast<ARidgeBike>(View->GetWorld()->GetFirstPlayerController()->GetPawn());
    if (!Mode || !Rider) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    auto Tap = [View, &Mapper](FKey Key)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport,Mapper.GetDefaultInputDevice(),Key,IE_Pressed,FPlatformTime::Cycles64()));
    };
    Tap(EKeys::F1);
    TestEqual(TEXT("Select grade"),Mode->GetLab().Straight,1);
    Tap(EKeys::F2);
    Tap(EKeys::F3);
    Tap(EKeys::LeftBracket);
    Tap(EKeys::RightBracket);
    Tap(EKeys::R);
    const auto& Lab = Mode->GetLab();
    TestTrue(TEXT("Retry preserves setup"), Lab.Jump == 0 && Lab.GravityIndex == 1 && Lab.DragIndex == 1
        && Rider->GetBikeState().Position.X == RideLab::FirstJump && Rider->GetBikeState().Meter == 150
        && Rider->LabRun.Peak == 0.);
    Tap(EKeys::BackSpace);
    TestTrue(TEXT("Restore conditions"), Lab.Level == 0 && Lab.GravityIndex == 0 && Lab.DragIndex == 0);
    for (int32 I = 1; I <= 15; ++I)
    {
        Tap(I <= 3 ? EKeys::F9 : I <= 6 ? EKeys::F6 : I <= 9 ? EKeys::F5 : EKeys::F4);
        Tap(EKeys::R);
        TestEqual(TEXT("Practice layout"),int32(Mode->GetPracticeMode()),I);
    }
    Tap(EKeys::P);
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad,Mapper.GetPrimaryPlatformUser(),EInputDeviceConnectionState::Connected);
    View->InputKey(FInputKeyEventArgs(View->Viewport,Pad,EKeys::Gamepad_Special_Right,IE_Pressed,FPlatformTime::Cycles64()));
    TestEqual(TEXT("Second seat joins"),View->GetGameInstance()->GetLocalPlayers().Num(),2);
    Tap(EKeys::F1);
    TestEqual(TEXT("Back to flat"),Rider->GetBikeState().Position.X,RideLab::FirstStraight);
    Tap(EKeys::F2);
    Tap(EKeys::F2);
    Tap(EKeys::F2);
    Tap(EKeys::W);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        TestTrue(TEXT("Live split-screen run builds speed"), Rider->LabRun.Peak > 0.);
        if (FParse::Param(FCommandLine::Get(),TEXT("RidgeCapture")))
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/TEXT("RideLab-Split.png"),true,false);
    }),1.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        TestTrue(TEXT("Live flight recorded"), Rider->LabRun.Air > 0.);
        auto& Devices = IPlatformInputDeviceMapper::Get();
        auto Retry = [View, Pad]
        {
            View->InputKey(FInputKeyEventArgs(View->Viewport, Pad, EKeys::Gamepad_Special_Left,
                IE_Pressed, FPlatformTime::Cycles64()));
        };
        Devices.Internal_SetInputDeviceConnectionState(Pad, EInputDeviceConnectionState::Disconnected);
        Retry();
        TestTrue(TEXT("A stale View event cannot restart the other rider's run"), Rider->LabRun.Air > 0.);
        View->InputKey(FInputKeyEventArgs(View->Viewport, Pad, EKeys::Gamepad_Special_Right,
            IE_Pressed, FPlatformTime::Cycles64()));
        TestFalse(TEXT("A queued Start cannot reconnect a disconnected pad"), View->IsSeatConnected(1));
        Retry();
        TestTrue(TEXT("Stale Start then View preserves the active run"), Rider->LabRun.Air > 0.);
        Devices.Internal_SetInputDeviceConnectionState(Pad, EInputDeviceConnectionState::Connected);
        Retry();
        TestTrue(TEXT("Reconnected pad can retry"), Rider->LabRun.Peak == 0. && Rider->LabRun.Air == 0.);
        Tap(EKeys::R);
        TestTrue(TEXT("Retry clears measurements"), Rider->LabRun.Peak == 0. && Rider->LabRun.Air == 0.);
    }),6.f));
    return true;
}
#endif
