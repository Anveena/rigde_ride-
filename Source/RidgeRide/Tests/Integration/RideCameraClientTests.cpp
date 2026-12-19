#if WITH_DEV_AUTOMATION_TESTS
#include "Launch/RidgeLaunch.h"
#include "RidgeClientInput.h"
#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"
#include "Tests/World/RideLabFixture.h"
#include "Tests/World/StyleParkFixture.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideCameraSeatsTest, "RidgeCamera.Local",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideCameraSeatsTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    if (!TestTrue(TEXT("Both seats ready"), RidgeClientInput::StartKeyboardPair(View, Keys, Pad))) return false;
    const auto* Left = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View, 0)->GetPawn());
    const auto* Right = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View, 1)->GetPawn());
    if (!Left || !Right) return false;
    const bool Mountain = RideSurface::Mountain() && !StylePark::Active();
    const double StartDistance = Mountain ? 700. : 550.;
    const auto Mouse = [=](FKey Key, float Value)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Keys, Key, Value, 0.f, 1, FPlatformTime::Cycles64()));
    };
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto Size = View->Viewport->GetSizeXY();
        for (int32 Seat : {0, 1})
        {
            auto* PC = RidgeClientInput::PlayerAt(*View, Seat);
            const FVector2D Pixels(Size.X * PC->GetLocalPlayer()->Size.X, Size.Y * PC->GetLocalPlayer()->Size.Y);
            FVector Eye;
            FRotator ViewAngle;
            PC->GetPlayerViewPoint(Eye, ViewAngle);
            FVector2D Screen;
            const FVector Edge = Eye + ViewAngle.RotateVector(FVector(1000., 500., 0.));
            if (!TestTrue(TEXT("Project into this seat"), PC->ProjectWorldLocationToScreen(Edge, Screen, true))) continue;
            const double Fov = 2. * FMath::RadiansToDegrees(FMath::Atan2(.25 * Pixels.X, Screen.X - Pixels.X * .5));
            AddInfo(FString::Printf(TEXT("Seat %d, %.0fx%.0f horizontal FOV %.2f"), Seat, Pixels.X, Pixels.Y, Fov));
            if (FMath::IsNearlyEqual(Pixels.X / Pixels.Y, 8. / 9., .01))
                TestTrue(TEXT("16:9 split shows the intended horizontal angle per seat"),
                    FMath::IsNearlyEqual(Fov, Mountain ? 84. : 76., .5));
            const APawn* Bike = PC->GetPawn();
            FVector Road = Bike->GetActorLocation() + Bike->GetActorForwardVector() * 1500.;
            Road.Z = RideSurface::Sample(Road.X, Road.Y).Height;
            TestTrue(TEXT("Terrain 15m ahead is in frame"), PC->ProjectWorldLocationToScreen(Road, Screen, true)
                && Screen.Y > 0. && Screen.Y < Pixels.Y && Screen.X > 0. && Screen.X < Pixels.X);
        }
        RidgeClientInput::Capture(TEXT("CameraForward.png"));
    }), .7f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Mouse(EKeys::MouseX, -600.f);
        Mouse(EKeys::MouseY, -110.f);
        Mouse(EKeys::MouseWheelAxis, -7.f);
        RidgeClientInput::Look(*View, Pad, 1.f, .4f);
        RidgeClientInput::Press(*View, Pad, EKeys::Gamepad_DPad_Right);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        RidgeClientInput::Look(*View, Pad, 0.f, 0.f);
        TestTrue(TEXT("Mouse and pad orbit independently"), Left->GetLookOffset().X == -90.
            && Left->GetLookOffset().Y < -15. && Right->GetLookOffset().X > 45. && Right->GetLookOffset().Y > 4.);
        TestTrue(TEXT("Independent zoom"), Left->GetLookDistance() > StartDistance+340. && Right->GetLookDistance() < StartDistance-40.);
        RidgeClientInput::Capture(TEXT("CameraOrbit.png"));
    }), .45f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Still looking after one second"), Left->GetLookOffset().X == -90.);
        RidgeClientInput::Press(*View, Keys, EKeys::MiddleMouseButton);
        TestTrue(TEXT("Only keyboard view centres"), Left->GetLookOffset().IsNearlyZero() && Right->GetLookOffset().X > 45.);
        RidgeClientInput::Press(*View, Pad, EKeys::Gamepad_RightThumbstick);
        TestTrue(TEXT("R3 centres without zoom reset"), Right->GetLookOffset().IsNearlyZero() && Right->GetLookDistance() < StartDistance-40.);
        Mouse(EKeys::MouseX, 300.f);
    }), .58f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Camera returns after idle"), Left->GetLookOffset().Size() < 1.);
        RidgeClientInput::Capture(TEXT("CameraReturn.png"));
    }), 2.35f));
    if (Mountain)
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            RidgeClientInput::Press(*View, Keys, EKeys::N);
            TestFalse(TEXT("Trail hints can be hidden"), View->ShowTrailGuide());
            RidgeClientInput::Press(*View, Keys, EKeys::N);
            TestTrue(TEXT("Trail hints can be restored"), View->ShowTrailGuide());
            RidgeClientInput::Press(*View, Keys, EKeys::MiddleMouseButton);
            RidgeClientInput::Press(*View, Keys, EKeys::RightMouseButton);
            Mouse(EKeys::MouseX, 1120.f);
            Mouse(EKeys::MouseWheelAxis, -10.f);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("Manual rear view survives idle without affecting the other seat"),
                FMath::IsNearlyEqual(Left->GetLookOffset().X, 168., .1) && Right->GetLookOffset().IsNearlyZero());
            TestTrue(TEXT("Mountain zoom extends to 13 m"), Left->GetLookDistance() > 1299.);
            FVector Eye;
            FRotator Angle;
            RidgeClientInput::PlayerAt(*View, 0)->GetPlayerViewPoint(Eye, Angle);
            TestTrue(TEXT("The actual view can turn behind the bike"),
                FVector::DotProduct(Angle.Vector().GetSafeNormal2D(), Left->GetActorForwardVector()) < -.75);
            RidgeClientInput::Capture(TEXT("CameraBehind.png"));
        }), 1.85f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::RightMouseButton, IE_Released, FPlatformTime::Cycles64()));
            RidgeClientInput::Press(*View, Keys, EKeys::Home);
            TestTrue(TEXT("Home restores chase view"), Left->GetLookOffset().IsNearlyZero());
        }), .2f));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .2f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FLabCoastLookTest, "RidgeFreeLook.Coast",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FLabCoastLookTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return true;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto* PC = View ? RidgeClientInput::PlayerAt(*View, 0) : nullptr;
    auto* Rider = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
    if (!Rider || View->IsSeatConnected(0)) return false;
    const auto Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    auto Mouse = [=](FKey Key, float Value)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Keys, Key, Value, 0.f, 1, FPlatformTime::Cycles64()));
    };
    // Start rolling on gravity alone, before W or P claims the keyboard.
    RidgeClientInput::Press(*View, Keys, EKeys::F1);
    RidgeClientInput::Press(*View, Keys, EKeys::RightMouseButton);
    Mouse(EKeys::MouseX, 300.f);
    Mouse(EKeys::MouseY, 30.f);
    Mouse(EKeys::MouseWheelAxis, 1.f);
    const FVector2D Held = Rider->GetLookOffset();
    TestTrue(TEXT("Unclaimed rider can look around during a coast"), Held.X > 30. && Held.Y > 2.);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Coasting with no pedal input"), Rider->GetBikeState().Speed > 0. && !Rider->GetBikeState().bDriving);
        TestTrue(TEXT("Right mouse holds past the return timer"), Rider->GetLookOffset().Equals(Held));
        TestTrue(TEXT("Wheel zooms while coasting"), Rider->GetLookDistance() < 510.);
        View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::RightMouseButton, IE_Released, FPlatformTime::Cycles64()));
        RidgeClientInput::Press(*View, Keys, EKeys::Home);
        TestTrue(TEXT("Home recentres the unclaimed camera"), Rider->GetLookOffset().IsNearlyZero());
        TestFalse(TEXT("Looking around does not claim a seat"), View->IsSeatConnected(0));
        auto& Mapper = IPlatformInputDeviceMapper::Get();
        const auto Pad = Mapper.AllocateNewInputDeviceId();
        Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
        RidgeClientInput::Press(*View, Pad, EKeys::Gamepad_Special_Right);
        Mouse(EKeys::MouseX, 300.f);
        TestTrue(TEXT("First pad owns rider one and ignores the mouse"),
            View->IsSeatConnected(0) && !RidgeClientInput::PlayerAt(*View, 1) && Rider->GetLookOffset().IsNearlyZero());
    }), 1.9f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSlopeCameraTest, "RidgeSlopeCamera.Live",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FSlopeCameraTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires RideLab stations"),RideLab::Active())) return false;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto* PC = View ? RidgeClientInput::PlayerAt(*View, 0) : nullptr;
    auto* Rider = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
    if (!Rider) return false;
    const auto Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    for (int32 I = 0; I < 3; ++I) RidgeClientInput::Press(*View, Keys, EKeys::F1);
    if (FParse::Param(FCommandLine::Get(), TEXT("RidgeClose"))) Rider->ZoomLook(5.);
    // Coast down the 45% lane and turn back up it without touching the camera.
    const double Now = FPlatformTime::ToSeconds64(FPlatformTime::Cycles64());
    Rider->SubmitInput({Now + 2.7, ERideAction::SteerLeft, 1.f});
    Rider->SubmitInput({Now + 3.15, ERideAction::SteerLeft, 0.f});
    Rider->SubmitInput({Now + 3.9, ERideAction::SteerRight, 1.f});
    Rider->SubmitInput({Now + 6.25, ERideAction::SteerRight, 0.f});
    auto Check = [=, this](bool Down)
    {
        FVector Eye;
        FRotator Angle;
        PC->GetPlayerViewPoint(Eye, Angle);
        const FVector Here = Rider->GetActorLocation();
        FVector Ahead = Here + Rider->GetActorForwardVector() * 1500.;
        Ahead.Z = RideSurface::Sample(Ahead.X, Ahead.Y).Height;
        FVector2D Screen;
        const bool Visible = PC->ProjectWorldLocationToScreen(Ahead, Screen, true);
        const auto Size = View->Viewport->GetSizeXY();
        AddInfo(FString::Printf(TEXT("Slope view: yaw %.1f pitch %.1f height %.2f m, 15 m ahead at %.1f, %.1f"),
            Angle.Yaw, Angle.Pitch, (Eye.Z-Here.Z)*.01, Screen.X, Screen.Y));
        TestTrue(TEXT("Travelling on the steep lane"), (Ahead.Z-Here.Z)*(Down ? -1. : 1.) > 600.);
        TestTrue(TEXT("Automatic pitch stays near the horizon on steep grades"),
            Down ? Angle.Pitch > -30. && Angle.Pitch < -20. : Angle.Pitch >= -8. && Angle.Pitch <= 3.);
        TestTrue(TEXT("Road remains framed ahead of the rider"), Visible && Screen.X > Size.X*.25
            && Screen.X < Size.X*.75 && Screen.Y > Size.Y*.19 && Screen.Y < Size.Y*.65);
        const auto* Helmet = Cast<USceneComponent>(Rider->GetDefaultSubobjectByName(TEXT("Helmet")));
        FVector2D Top = FVector2D::ZeroVector, Rear = FVector2D::ZeroVector;
        const bool HelmetVisible = Helmet && PC->ProjectWorldLocationToScreen(
            Helmet->GetComponentLocation() + FVector(0., 0., 13.), Top, true);
        const bool RearVisible = PC->ProjectWorldLocationToScreen(Rider->GetBikeState().Support.Rear, Rear, true);
        AddInfo(FString::Printf(TEXT("Helmet top %.1f, rear tyre %.1f"), Top.Y, Rear.Y));
        TestTrue(TEXT("The helmet clears the road ahead and the rear tyre stays in frame"),
            HelmetVisible && RearVisible && Top.Y > Screen.Y && Rear.Y < Size.Y);
        RidgeClientInput::Capture(Down ? TEXT("Downhill.png") : TEXT("Uphill.png"));
    };
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Check]{ Check(true); }), 2.4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Check]{ Check(false); }), 4.55f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        for (int32 I = 0; I < 3; ++I) RidgeClientInput::Press(*View, Keys, EKeys::F2);
        RidgeClientInput::Press(*View, Keys, EKeys::W);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=, this]
    {
        const auto& State = Rider->GetBikeState();
        if (State.bGrounded || (Rider->GetSimulation().GetStepIndex()-State.TakeoffStep)*FBikeSimulation::Step < .2)
            return false;
        FVector Eye;
        FRotator Angle;
        PC->GetPlayerViewPoint(Eye, Angle);
        const FVector Here = Rider->GetActorLocation();
        FVector Landing = Here + Rider->GetActorForwardVector() * 1800.;
        Landing.Z = RideSurface::Sample(Landing.X, Landing.Y).Height;
        FVector2D Screen;
        const bool Visible = PC->ProjectWorldLocationToScreen(Landing, Screen, true);
        AddInfo(FString::Printf(TEXT("Crest pitch %.1f, runout at %.1f, %.1f"), Angle.Pitch, Screen.X, Screen.Y));
        TestTrue(TEXT("Crossing the lip preserves the view of the runout"), Angle.Pitch > -32.
            && Visible && Screen.Y > View->Viewport->GetSizeXY().Y*.18 && Screen.Y < View->Viewport->GetSizeXY().Y*.65);
        RidgeClientInput::Capture(TEXT("Crest.png"));
        return true;
    }), ([this]{ AddError(TEXT("Did not cross the ramp")); return true; }), 8.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .25f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainCameraSolo, "Alpes.CameraSolo",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainCameraSolo::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || !View->IsFrontEndActive() || !RideSurface::Mountain()) return false;
    auto Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    for (int32 I = 0; I < (FRidgeSelection::HasSnowEquipment() ? 6 : 5); ++I) RidgeClientInput::Press(*View, Keys, EKeys::Enter);
    auto* PC = RidgeClientInput::PlayerAt(*View, 0);
    auto* Rider = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
    if (!Rider || View->IsFrontEndActive() || View->IsDualRide()) return false;
    RidgeClientInput::Press(*View, Keys, EKeys::W);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto& Trail = Rider->GetTrailView();
        const FVector2D P = Trail.Ahead;
        const auto Pixels = View->Viewport->GetSizeXY();
        FVector2D Screen;
        const bool Visible = PC->ProjectWorldLocationToScreen(
            FVector(P, RideSurface::Sample(P.X,P.Y).Height), Screen, true);
        AddInfo(FString::Printf(TEXT("Trail %.1f m ahead, projected at %.1f, %.1f of %d x %d"),
            (P-Trail.Closest).Size()*.01,Screen.X,Screen.Y,Pixels.X,Pixels.Y));
        TestTrue(TEXT("Moving rider sees the upcoming route away from the top HUD and the bottom edge"),
            Trail.Segment != INDEX_NONE && Rider->GetBikeState().Speed > 0. && Visible &&
            Screen.X > Pixels.X*.15 && Screen.X < Pixels.X*.85 && Screen.Y > 155. && Screen.Y < Pixels.Y*.78);
        RidgeClientInput::Capture(TEXT("CameraSolo.png"));
    }), 2.2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .25f));
    return true;
}

#endif
