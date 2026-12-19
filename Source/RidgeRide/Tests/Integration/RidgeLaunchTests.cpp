#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/OpenMountain.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Player/Input/RidgeViewport.h"
#include "Framework/RidgeGameMode.h"
#include "GameFramework/PlayerController.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Trails/MountainTrails.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeLaunchTest,"RidgeRide.Launch.Options",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeLaunchTest::RunTest(const FString&)
{
    auto L=FRidgeLaunch::Parse(TEXT("--scence Alpes --start_right_way=2 --spawn Forest --enable_debug_hud 1 --initial_speed 36"));
    TestTrue(TEXT("Legacy spelling"),L.Error.IsEmpty() && L.Quick==2 && L.Debug && L.At(TEXT("Forest")) && L.Speed==1000.);
    TestTrue(TEXT("Menu by default"),FRidgeLaunch::Parse(TEXT("")).Quick==0);
    const auto Display = FRidgeLaunch::Parse(TEXT("--resolution 1600x900 --window_mode windowed --enable_hud 0"));
    TestTrue(TEXT("UE display switches keep their exact spelling"), Display.Error.IsEmpty() && !Display.Hud &&
        Display.Options == TEXT(" -ResX=1600 -ResY=900 -windowed"));

    const auto Legacy = FRidgeLaunch::Parse(TEXT("-RidgeMountain=Custom.bin -RidgeTrails=Custom.trails -ForestDrop"));
    TestFalse(TEXT("Arbitrary terrain cannot masquerade as a registered scene"), Legacy.Error.IsEmpty());
    TestEqual(TEXT("Forest guide point"),L.World.GuideIndex,1542);
    const auto Wild=FRidgeLaunch::Parse(TEXT("--scene Alpes --spawn wild"));
    TestTrue(TEXT("Off-guide position and yaw"),Wild.Error.IsEmpty() && Wild.World.StartXY.IsSet() &&
        Wild.World.StartXY.GetValue()==FVector2D(399413.,-199990.) && Wild.World.StartHeading==-63.);
    const auto Park=FRidgeLaunch::Parse(TEXT("--scene StylePark"));
    TestTrue(TEXT("No implicit alpine scenery or datum"),Park.Error.IsEmpty() && !Park.World.Daylight &&
        !Park.World.AltitudeBase.IsSet() && Park.World.ContactLayer.IsEmpty() && Park.World.Stations.Num()==3);

    const auto Default = FRidgeLaunch::Parse(TEXT(""));
    TestTrue(TEXT("Menu loads the complete mountain"), Default.Scene == TEXT("Alpes") &&
        Default.Map.EndsWith(TEXT("L_Alpes_Cutbank")) && !Default.World.Mountain.IsEmpty() &&
        !Default.World.Trails.IsEmpty() && !Default.World.ContactLayer.IsEmpty());

    const auto Duo = FRidgeLaunch::Parse(TEXT("--quick_start 2 --vehicle ski --p1_vehicle Bike01 ")
        TEXT("--spawn_xyz 1.25,-2,0 --replay inputs-{seat}.csv"));
    TestTrue(TEXT("Seat overrides and meter conversion"), Duo.Error.IsEmpty() &&
        Duo.Vehicle[0] == TEXT("Bike01") && Duo.Vehicle[1] == TEXT("Ski01") &&
        Duo.Position.IsSet() && Duo.Position.GetValue().Equals(FVector(125., -200., 0.)));

    for (const TCHAR* Invalid : {TEXT("--scene Alpes --scence Alpes"), TEXT("--variant Missing"),
        TEXT("--scene Alpes --variant Missing --spawn Forest"), TEXT("--quick_start 2 --replay shared.csv"),
        TEXT("--quick_start 1 --spawn_xyz 1,,3"), TEXT("--resolution 800x1"), TEXT("--enable_hud 0.5")})
    {
        TestFalse(Invalid, FRidgeLaunch::Parse(Invalid).Error.IsEmpty());
    }

    for (const TCHAR* Scene : {TEXT("Alpes"),TEXT("RideLab"),TEXT("StylePark"),TEXT("CollisionLab")})
    for (const TCHAR* Mode : {TEXT("free"),TEXT("physics_lab"),TEXT("trick_practice"),TEXT("speed_test"),TEXT("contact_practice")})
    {
        const FString Line=FString::Printf(TEXT("--scene %s --mode %s"),Scene,Mode);
        const auto C=FRidgeLaunch::Parse(*Line);
        TestTrue(Line,C.Error.IsEmpty() && C.ModeName==Mode && C.LabTools()==(C.ModeName==TEXT("physics_lab")) &&
            C.UseStations()==(C.Scene==TEXT("StylePark") && C.Review()));
    }
    for (const TCHAR* Cmd : {TEXT("--mode bad"),TEXT("--start_gate 2"),TEXT("--start_gate 1 --initial_speed 10 --quick_start 1"),TEXT("--scene bad"),TEXT("--quick_start 3"),TEXT("--scene StylePark --spawn Forest"),
        TEXT("--scene Alpes -RidgeLab"),TEXT("--record 2"),TEXT("--enable_hu 0"),TEXT("--scene"),TEXT("--quick_start 2 --quick_start 1"),
        TEXT("--initial_speed nope"),TEXT("--record 1 --replay input.csv --quick_start 1")})
        TestFalse(Cmd,FRidgeLaunch::Parse(Cmd).Error.IsEmpty());
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSceneTest,"RidgeRide.Launch.CurrentScene",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeSceneTest::RunTest(const FString&)
{
    auto* V=Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestNotNull(TEXT("Viewport"),V)) return false;
    const auto& C=FRidgeLaunch::Get();
    auto* World=V->GetWorld();
    auto* Mode=World->GetAuthGameMode<ARidgeGameMode>();
    if (!TestNotNull(TEXT("Game mode"),Mode)) return false;
    if (!C.Map.IsEmpty()) TestEqual(TEXT("Loaded level"),World->GetOutermost()->GetName(),C.Map);
    if (!C.World.Mountain.IsEmpty()) TestTrue(TEXT("Both CRCs"),RideSurface::Mountain() && MountainMap::Trails().Active());
    if (!C.Quick)
    {
        TestTrue(TEXT("Menu ready"),V->IsFrontEndActive() || (!C.ExplicitQuick && ((C.World.HasDrills() && C.LabTools()) || !C.World.Mesh.IsEmpty())));
        return true;
    }
    TestFalse(TEXT("Menu closed"),V->IsFrontEndActive());
    TestEqual(TEXT("Diagnostics state"),Mode->ShowDebug,C.Debug);
    auto Players=World->GetGameInstance()->GetLocalPlayers();
    if (!TestEqual(TEXT("Seat count"),Players.Num(),C.Quick)) return false;
    for (int32 I=0;I<C.Quick;++I)
    {
        auto* PC=Players[I]->GetPlayerController(World);
        auto* Bike=PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
        if (!TestNotNull(TEXT("Rider"),Bike)) return false;
        TestNotNull(TEXT("Trace"),Mode->Trace(I));
        if (!C.Vehicle[I].IsEmpty()) TestEqual(TEXT("Selected equipment"),V->GetSelection(I).EquipmentChoice().ModelId,C.Vehicle[I]);
        if (!C.Rider[I].IsEmpty()) TestEqual(TEXT("Selected rider"),GetRidgeChoice(true,V->GetSelection(I).Rider).ModelId,C.Rider[I]);
        TestTrue(TEXT("Clock advanced"),Bike->GetSimulation().GetStepIndex()>0);
        TestFalse(TEXT("Finite state"),Bike->GetBikeState().Position.ContainsNaN());
        TestTrue(TEXT("Seat width"),Players[I]->Size.X>0 && Players[I]->Size.X<=1.01/C.Quick);
    }
    if (C.Quick && C.LabTools() && !C.World.HasDrills())
    {
        Mode->LabKey(EKeys::LeftBracket);
        TestEqual(TEXT("Portable gravity control"),Mode->GetLab().GravityIndex,1);
        Mode->LabKey(EKeys::BackSpace);
        TestEqual(TEXT("Restore normal gravity"),Mode->GetLab().GravityIndex,0);
    }
    if (C.Mode==ERideMode::ContactPractice)
    {
        Mode->CycleContactPractice();
        TestEqual(TEXT("Contact partners on current terrain"),int32(Mode->GetPracticeMode()),1);
        for (int I=0;I<3;++I) Mode->CycleContactPractice();
        TestEqual(TEXT("Restore current start"),int32(Mode->GetPracticeMode()),0);
    }
    Mode->SaveTraces(TEXT("smoke"));
    if (Mode->ShowDebug)
    {
        auto* Rider=CastChecked<ARidgeBike>(Players[0]->GetPlayerController(World)->GetPawn());
        Mode->DebugClock(EKeys::Pause);
        TestEqual(TEXT("Pause"),Mode->DebugRate(),0.);
        Mode->DebugClock(EKeys::Period);
        const uint64 Before=Rider->GetSimulation().GetStepIndex();
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([this,Mode,Rider,Before]
        {
            TestEqual(TEXT("Exactly one step while paused"),Rider->GetSimulation().GetStepIndex(),Before+1);
            Mode->DebugClock(EKeys::Comma);
            TestEqual(TEXT("Slow motion"),Mode->DebugRate(),.25);
            Mode->DebugClock(EKeys::Comma);
            TestEqual(TEXT("Resume"),Mode->DebugRate(),1.);
        }),.15f));
    }
    return true;
}
#endif
