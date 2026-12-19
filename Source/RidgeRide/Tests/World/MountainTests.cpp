#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "World/Terrain/OpenMountain.h"
#include "Launch/RidgeLaunch.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "UnrealClient.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainMapTest,"Alpes.OpenMountain",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainMapTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    if (!TestTrue(TEXT("Loaded full terrain"),RideSurface::Mountain())) return false;
    const auto Route=MountainMap::Guide();
    const auto Height=[](const FVector2D& P) { return 2000.+RideSurface::Sample(P.X,P.Y).Height*.01; };
    TestTrue(TEXT("Glacier to valley"), Height(Route[0])>3100 && Height(Route.Last())<980);
    int32 Trunks=0;
    TArray<FRideCapsule> Forest;
    for (const auto& P : Route)
    {
        const double Z=Height(P);
        if (!FMath::IsFinite(Z) || Z<700 || Z>3700) return false;
        Forest.Reset();
        MountainMap::Nearby(FVector(P,0.),Forest);
        Trunks+=Forest.Num();
    }
    TestTrue(TEXT("Forest close to guide"),Trunks>10);
    URidgeViewport* View=Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || !View->IsFrontEndActive()) return false;
    auto& Mapper=IPlatformInputDeviceMapper::Get();
    const auto Key=Mapper.GetDefaultInputDevice(), Pad=Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad,Mapper.GetPrimaryPlatformUser(),EInputDeviceConnectionState::Connected);
    auto Press=[&](FInputDeviceId Id,FKey K)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport,Id,K,IE_Pressed,FPlatformTime::Cycles64()));
    };
    Press(Key,EKeys::Enter);
    Press(Key,EKeys::Down);
    Press(Key,EKeys::Enter);
    Press(Key,EKeys::Enter);
    Press(Pad,EKeys::Gamepad_Special_Right);
    const int32 Steps = FRidgeSelection::HasSnowEquipment() ? 3 : 2;
    for (int32 Step = 0; Step < Steps; ++Step)
    {
        Press(Key,EKeys::Enter);
        Press(Pad,EKeys::Gamepad_FaceButton_Bottom);
    }
    if (View->IsFrontEndActive()) return false;
    if (!TestEqual(TEXT("Both riders spawned"),View->GetGameInstance()->GetLocalPlayers().Num(),2)) return false;
    const auto& Launch=FRidgeLaunch::Get();
    const bool Woods=Launch.At(TEXT("Forest"));
    const bool Wild=Launch.At(TEXT("Wild"));
    const FString Zone=Launch.At(TEXT("Start")) || Launch.At(TEXT("Glacier")) || Woods || Wild
        ? FString() : Launch.Spawn;
    if (FParse::Param(FCommandLine::Get(),TEXT("InspectTerrain")) && View->ShowTrailGuide())
    {
        Press(Key,EKeys::N);
        TestFalse(TEXT("Inspect terrain without route markers"),View->ShowTrailGuide());
    }
    Press(Key,EKeys::W);
    View->InputAxis(FInputKeyEventArgs(nullptr,Pad,EKeys::Gamepad_RightTriggerAxis,1.f,1,0.f,FPlatformTime::Cycles64()));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Woods,Wild,Zone]
    {
        const FString File=Zone.IsEmpty() ? (Wild ? TEXT("Wild.png") : Woods ? TEXT("Timber.png") : TEXT("Glacier.png")) : Zone+TEXT(".png");
        FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/File,true,false);
    }),1.1f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([View,Woods,Wild,Zone,this]
    {
        const FString File=Zone.IsEmpty() ? (Wild ? TEXT("Thicket.png") : Woods ? TEXT("Trees.png") : TEXT("Ridge.png")) : Zone+TEXT("Ride.png");
        FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/File,true,false);
        for (auto It=View->GetWorld()->GetPlayerControllerIterator();It;++It)
        {
            const auto* Rider=Cast<ARidgeBike>(It->Get()->GetPawn());
            if (!TestNotNull(TEXT("Rider present"),Rider)) continue;
            const FVector P=Rider->GetBikeState().Position;
            const double D=FVector::Dist2D(P,MountainMap::Start(0.))*.01;
            AddInfo(FString::Printf(TEXT("Displacement %.1f m, altitude %.1f m"),D,2000.+P.Z*.01));
            TestTrue(TEXT("Rider moving in landscape"),D>3. && !P.ContainsNaN());
        }
    }),3.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Woods,Wild,Zone]
    {
        const FString File=Zone.IsEmpty() ? (Wild ? TEXT("Deadfall.png") : Woods ? TEXT("Windthrow.png") : TEXT("Serac.png")) : Zone+TEXT("Bend.png");
        FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/File,true,false);
    }),.36f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}),.5f));
    return true;
}
#endif
