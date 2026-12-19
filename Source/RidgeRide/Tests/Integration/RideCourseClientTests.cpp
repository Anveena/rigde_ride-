#if WITH_DEV_AUTOMATION_TESTS
#include "RidgeClientInput.h"
#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"
#include "Tests/World/StyleParkFixture.h"
#include "Player/Camera/RideCamera.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStyleParkClientTest,"RidgePark.Client",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStyleParkClientTest::RunTest(const FString& Parameters)
{
    auto* View=Cast<URidgeViewport>(GEngine->GameViewport);
    if (!StylePark::Active() || !View || !View->IsFrontEndActive()) return false;
    auto& Mapper=IPlatformInputDeviceMapper::Get();
    const auto Key=Mapper.GetDefaultInputDevice();
    const auto Pad=Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad,Mapper.GetPrimaryPlatformUser(),EInputDeviceConnectionState::Connected);
    for (auto K : {EKeys::Enter,EKeys::Down,EKeys::Enter,EKeys::Enter}) RidgeClientInput::Press(*View,Key,K);
    RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_Special_Right);
    const int32 Steps = FRidgeSelection::HasSnowEquipment() ? 3 : 2;
    for (int32 Step = 0; Step < Steps; ++Step)
    {
        RidgeClientInput::Press(*View,Key,EKeys::Enter);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_FaceButton_Bottom);
    }
    if (View->IsFrontEndActive()) return false;
    if (!TestEqual(TEXT("Park split"),View->GetGameInstance()->GetLocalPlayers().Num(),2)) return false;
    auto* Left=Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View,0)->GetPawn());
    auto* Right=Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View,1)->GetPawn());
    if (!Left || !Right) return false;
    RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_DPad_Up);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_Special_Left);
        RidgeClientInput::Press(*View,Key,EKeys::W);
        RidgeClientInput::Pedal(*View,Pad,1.f);
    }),.22f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        TestTrue(TEXT("Snow retry vs dirt"),!Left->GetBikeState().bSnow && Right->GetBikeState().bSnow
            && Right->GetBikeState().Rig==ERideRig::Board &&
            FMath::Abs(Left->GetBikeState().Position.Y+840.)<1. && FMath::Abs(Right->GetBikeState().Position.Y-840.)<1.);
        RidgeClientInput::Capture(TEXT("StylePark-Line.png"));
    }),1.f));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=]
    {
        if (Left->GetBikeState().bGrounded) return false;
        RidgeClientInput::Press(*View,Key,EKeys::J);
        View->InputKey(FInputKeyEventArgs(View->Viewport,Key,EKeys::J,IE_Released,FPlatformTime::Cycles64()));
        return true;
    }),([this]{ AddError(TEXT("No bike flight")); return true; }),6.f));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=]
    {
        if (Right->GetBikeState().bGrounded) return false;
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_RightShoulder);
        View->InputKey(FInputKeyEventArgs(View->Viewport,Pad,EKeys::Gamepad_RightShoulder,IE_Released,FPlatformTime::Cycles64()));
        return true;
    }),([this]{ AddError(TEXT("No board flight")); return true; }),2.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        TestTrue(TEXT("Live recording captured"),Left->Review.Last.Contact>0 && Right->Review.Last.Contact>0);
        TestTrue(TEXT("Both input routes score"),Left->GetBikeState().TrickScore==60 && Right->GetBikeState().TrickScore==100);
        RidgeClientInput::Press(*View,Key,EKeys::Tab);
        RidgeClientInput::Press(*View,Key,EKeys::F3);
        TestTrue(TEXT("Independent playback"),Left->Review.Playing && !Right->Review.Playing);
    }),1.12f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Capture(TEXT("StylePark-Action.png"));
    }),.70f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        RidgeClientInput::Press(*View,Key,EKeys::End);
        TestTrue(TEXT("Seek final air frame"),Left->Review.Paused && !Left->GetBikeState().bGrounded);
        TestTrue(TEXT("Only reviewing player suspends"),Left->Review.Skipped>25 && !Right->Review.Skipped);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_Special_Right);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_FaceButton_Left);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_FaceButton_Left);
    }),.12f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        TestTrue(TEXT("Independent views"),Right->Review.Playing && Right->Review.Camera==2 && Left->Review.Camera==1);
        RidgeClientInput::Capture(TEXT("StylePark-Replay.png"));
        RidgeClientInput::Press(*View,Key,EKeys::Period);
        TestTrue(TEXT("Step to contact"),Left->GetBikeState().bGrounded);
    }),.36f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*View,Key,EKeys::Tab);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_FaceButton_Right);
        RidgeClientInput::Press(*View,Key,EKeys::F2);
        RidgeClientInput::Press(*View,Pad,EKeys::Gamepad_FaceButton_Left);
        RidgeClientInput::Press(*View,Key,EKeys::W);
        RidgeClientInput::Pedal(*View,Pad,1.f);
    }),.24f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        for (const auto* Bike : {Left,Right})
            TestTrue(TEXT("Resume and change station"),!Bike->Review.Playing && Bike->GetBikeState().ParkStation==1 &&
                Bike->GetBikeState().Position.X>StylePark::Starts[1] && Bike->GetBikeState().Speed>20);
        RidgeClientInput::Capture(TEXT("StylePark-Station.png"));
    }),.75f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}),.24f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeCrestClientTest, "RidgeCrest.Client",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeCrestClientTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || !View->IsFrontEndActive()) return false;
    const auto Key = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    for (int32 I=0; I < (FRidgeSelection::HasSnowEquipment() ? 6 : 5); ++I) RidgeClientInput::Press(*View, Key, EKeys::Enter);
    if (!TestFalse(TEXT("Solo on training lane"), View->IsFrontEndActive())) return false;
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*View, Key, EKeys::W);
    }), .3f));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=,this]
    {
        const auto* Player = RidgeClientInput::PlayerAt(*View,0);
        const auto* Bike = Player ? Cast<ARidgeBike>(Player->GetPawn()) : nullptr;
        if (!TestNotNull(TEXT("Bike"), Bike)) return true;
        const auto& S = Bike->GetBikeState();
        if (S.Position.X < 14600.) return false;
        AddInfo(FString::Printf(TEXT("Live crest X %.2f m speed %.2f km/h gap %.2f m"), S.Position.X*.01,S.Speed*.036,(S.Position.Z-S.Support.Height)*.01));
        TestTrue(TEXT("Live W-only crest"), !S.bGrounded && S.Position.Z-S.Support.Height > 100.);
        RidgeClientInput::Capture(TEXT("RidgeRide-Crest.png"));
        return true;
    }), ([this]{ AddError(TEXT("Crest not reached")); return true; }), 16.f));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View,0)->GetPawn());
        if (!TestNotNull(TEXT("Bike at touchdown"), Bike)) return true;
        const auto& S = Bike->GetBikeState();
        if (!S.bGrounded) return false;
        TestTrue(TEXT("Touchdown bonus in game"), S.PerfectStep == S.LandingStep && S.LandingBoost > 0.);
        RidgeClientInput::Capture(TEXT("RidgeRide-Clean.png"));
        return true;
    }),([this]{ AddError(TEXT("No landing")); return true; }),5.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Key, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View,0)->GetPawn());
        if (!TestNotNull(TEXT("Bike after landing"), Bike)) return;
        const auto& S = Bike->GetBikeState();
        TestTrue(TEXT("Ride away"), S.LandingStep > S.TakeoffStep && S.bGrounded && !S.IsDown() && S.Speed > 0.);
    }), 3.f));
    return true;
}

#endif
