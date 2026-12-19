#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Tests/World/RideLabFixture.h"
#include "World/Terrain/RideSurface.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Framework/RidgeGameMode.h"
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Player/Input/RidgeViewport.h"
#include "PrimitiveSceneProxy.h"
#include "Tests/Gameplay/StyleInputTest.h"
#include "UI/HUD/RidgeHUD.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabCloseViewTest, "RidgeSlopeCamera.Close",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabCloseViewTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return true;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto* PC = View ? View->GetWorld()->GetFirstPlayerController() : nullptr;
    auto* Rider = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
    if (!Rider) return false;

    // Zooming in with no vertical input should keep the tyres on screen.
    Rider->ZoomLook(5.);
    auto Check = [=, this](const TCHAR* Name)
    {
        const auto Size = View->Viewport->GetSizeXY();
        const auto& Support = Rider->GetBikeState().Support;
        for (const FVector& Point : {Support.Front, Support.Rear})
        {
            FVector2D Pixel;
            const bool InFront = PC->ProjectWorldLocationToScreen(Point, Pixel, true);
            AddInfo(FString::Printf(TEXT("%s at %.1f cm, tyre at (%.1f, %.1f) of %dx%d"),
                Name, Rider->GetLookDistance(), Pixel.X, Pixel.Y, Size.X, Size.Y));
            TestTrue(TEXT("Tyre contact stays in frame at minimum zoom"), InFront &&
                Pixel.X >= 0. && Pixel.X < Size.X && Pixel.Y >= 0. && Pixel.Y < Size.Y);
        }
        if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCapture")))
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() / Name, true, false);
    };
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Check]{ Check(TEXT("NearChase.png")); }), .8f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider]{ Rider->RotateLook(90., 0.); }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Check]{ Check(TEXT("NearSide.png")); }), .5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider]
    {
        Rider->CenterLook();
        Rider->ZoomLook(-5.);
    }), .25f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabFlightViewTest, "RidgeSlopeCamera.Flight",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabFlightViewTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return true;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto* PC = View ? View->GetWorld()->GetFirstPlayerController() : nullptr;
    auto* Rider = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
    if (!Rider) return false;
    auto* Mode = View->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    const auto* Wheel = Cast<USceneComponent>(Rider->GetDefaultSubobjectByName(TEXT("RearWheel")));
    const auto* Front = Cast<USceneComponent>(Rider->GetDefaultSubobjectByName(TEXT("FrontWheel")));
    const auto* Helmet = Cast<USceneComponent>(Rider->GetDefaultSubobjectByName(TEXT("Helmet")));
    const bool Forward = FParse::Param(FCommandLine::Get(), TEXT("RidgeFrontflip"));
    const bool Flip = Forward || FParse::Param(FCommandLine::Get(), TEXT("RidgeBackflip"));
    if (!Mode || !Wheel || !Front || !Helmet) return false;
    for (int32 I = 0; I < RideLab::JumpCount && Mode->GetLab().Jump != RideLab::JumpCount-1; ++I)
        Mode->LabKey(EKeys::F2);
    Mode->LabKey(EKeys::R);
    int32 Zoom = 5;
    FParse::Value(FCommandLine::Get(), TEXT("RidgeFlightZoom="), Zoom);
    Zoom = FMath::Clamp(Zoom, 0, 5);
    Rider->ZoomLook(Zoom);
    const auto Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::W, IE_Pressed, FPlatformTime::Cycles64()));
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=, this, Frames = 0, Lowest = 0., WorstTime = 0., Captured = false,
        HelmetMargin = MAX_dbl, FrontMargin = MAX_dbl, Inverted = false]() mutable
    {
        const auto& State = Rider->GetBikeState();
        if (!State.TakeoffStep) return false;
        const auto Height = View->Viewport->GetSizeXY().Y;
        if (State.bGrounded)
        {
            AddInfo(FString::Printf(TEXT("Flight sampled %d frames, lowest rear tyre %.1f / %d at %.3fs"),
                Frames, Lowest, Height, WorstTime));
            TestTrue(TEXT("Rear tyre stays visible from takeoff to touchdown"), Frames > 0 && Lowest < Height);
            if (Flip)
            {
                AddInfo(FString::Printf(TEXT("Flip at %.1f cm, helmet margin %.1f px, front tyre margin %.1f px, score %d"),
                    Rider->GetLookDistance(), HelmetMargin, FrontMargin, State.TrickScore));
                TestTrue(TEXT("Flip reached inversion and scored once"), Inverted && State.TrickScore == (Forward ? 270 : 250));
                TestTrue(TEXT("Helmet stays visible throughout flip"), HelmetMargin >= 0.);
                TestTrue(TEXT("Front tyre stays visible throughout flip"), FrontMargin >= 0.);
                TestTrue(TEXT("Flip preserves selected camera distance"),
                    FMath::IsNearlyEqual(Rider->GetLookDistance(), 550. - 50. * Zoom, .1));
            }
            return true;
        }
        // Pull up briefly, then let the bike settle before touchdown.
        if (++Frames == 1)
        {
            const double Now = FPlatformTime::ToSeconds64(FPlatformTime::Cycles64());
            if (Flip) StyleTest::Chord(Rider->GetSimulation(), Now, Forward ? 66 : 65);
            else
            {
                Rider->SubmitInput({Now, ERideAction::WeightBack, 1.f});
                Rider->SubmitInput({Now + .45, ERideAction::WeightBack, 0.f});
            }
        }
        const double AirTime = (Rider->GetSimulation().GetStepIndex() - State.TakeoffStep)*FBikeSimulation::Step;
        Inverted |= FMath::Abs(State.Flip) > 160. && FMath::Abs(State.Flip) < 200.;
        if (!Captured && (Flip ? Inverted : AirTime >= .25) && FParse::Param(FCommandLine::Get(), TEXT("RidgeCapture")))
        {
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() /
                (Forward ? TEXT("FlightFrontflip.png") : Flip ? TEXT("FlightBackflip.png") : TEXT("FlightLift.png")), true, false);
            Captured = true;
        }
        // Project the rendered wheel rim. Ground probes are below the bike during flight.
        const auto& Transform = Wheel->GetComponentTransform();
        for (int32 I = 0; I < 32; ++I)
        {
            const double Angle = UE_TWO_PI * I / 32.;
            const FVector Rim = FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0.) * 50.;
            const FVector P = Transform.TransformPosition(Rim);
            if (Flip)
            {
                auto Margin = [&](const FVector& Point)
                {
                    FVector2D Screen;
                    if (!PC->ProjectWorldLocationToScreen(Point, Screen, true)) return -MAX_dbl;
                    return FMath::Min(Screen.Y, Height - Screen.Y);
                };
                FrontMargin = FMath::Min(FrontMargin, Margin(Front->GetComponentTransform().TransformPosition(Rim)));
                const FVector Edge(FMath::Cos(Angle), 0., FMath::Sin(Angle));
                HelmetMargin = FMath::Min(HelmetMargin, Margin(Helmet->GetComponentLocation() + Edge*13.));
            }
            FVector2D Pixel;
            if (!PC->ProjectWorldLocationToScreen(P, Pixel, true))
            {
                AddError(TEXT("Rear wheel moved behind the camera"));
                return true;
            }
            if (Pixel.Y <= Lowest) continue;
            Lowest = Pixel.Y;
            WorstTime = AirTime;
        }
        return false;
    }), ([this]{ AddError(TEXT("No completed flight")); return true; }), 10.f));
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=]
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
        Rider->ZoomLook(-Zoom);
        Mode->LabKey(EKeys::F1);
        return true;
    })));
    return true;
}

static double LabFrameMargin(APlayerController* PC, ARidgeBike* Rider, const FVector2D& Extent,
    double* PanelClearance = nullptr)
{
    double Margin = MAX_dbl;
    for (FName Part : {FName(TEXT("RearWheel")), FName(TEXT("FrontWheel")), FName(TEXT("Helmet"))})
    {
        const auto* Mesh = CastChecked<USceneComponent>(Rider->GetDefaultSubobjectByName(Part));
        const bool IsHelmet = Part == TEXT("Helmet");
        for (int32 I = 0; I < 32; ++I)
        {
            const double T = UE_TWO_PI * I / 32.;
            const FVector Point = IsHelmet
                ? Mesh->GetComponentLocation() + FVector(FMath::Cos(T),0.,FMath::Sin(T))*13.
                : Mesh->GetComponentTransform().TransformPosition(FVector(FMath::Cos(T),FMath::Sin(T),0.)*50.);
            FVector2D P;
            if (!PC->ProjectWorldLocationToScreen(Point,P,true)) { Margin = -MAX_dbl; break; }
            Margin = FMath::Min(Margin, FMath::Min(FMath::Min(P.X,P.Y), FMath::Min(Extent.X-P.X,Extent.Y-P.Y)));
            if (PanelClearance && P.Y >= Extent.Y - 142.)
                *PanelClearance = FMath::Min(*PanelClearance, P.X - 16. - ARidgeHUD::SplitLabWidth(Extent.X));
        }
    }
    return Margin;
}

// Start with a fresh lab so that the second seat can join with a virtual pad.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabSplitOrbitTest, "RidgeSlopeCamera.SplitOrbit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabSplitOrbitTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return true;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice(), Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    auto Press = [=](FKey Button)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Button.IsGamepadKey() ? Pad : Keys,
            Button, IE_Pressed, FPlatformTime::Cycles64()));
    };
    auto Axis = [=](FKey Button, float Amount)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Button.IsGamepadKey() ? Pad : Keys,
            Button, Amount, 0.f, 1, FPlatformTime::Cycles64()));
    };
    Press(EKeys::P);
    Press(EKeys::Gamepad_Special_Right);
    if (View->GetGameInstance()->GetLocalPlayers().Num() != 2) return false;
    if (FParse::Param(FCommandLine::Get(), TEXT("RidgeSplitJump")))
    {
        for (int32 I = 0; I < RideLab::JumpCount; ++I) Press(EKeys::F2);
        int32 GravityIndex = 0;
        FParse::Value(FCommandLine::Get(), TEXT("RidgeRetryGravity="), GravityIndex);
        GravityIndex = FMath::Clamp(GravityIndex, 0, 2);
        for (int32 I = 0; I < GravityIndex; ++I) Press(EKeys::LeftBracket);
        const bool Flips = FParse::Param(FCommandLine::Get(), TEXT("RidgeSplitFlip"));
        int32 Zoom = 2;
        FParse::Value(FCommandLine::Get(), TEXT("RidgeFlightZoom="), Zoom);
        Zoom = FMath::Clamp(Zoom, -7, 5);
        Axis(EKeys::MouseWheelAxis, 5.f);
        for (int32 I = 0; I < FMath::Abs(Zoom); ++I)
            Press(Zoom > 0 ? EKeys::Gamepad_DPad_Right : EKeys::Gamepad_DPad_Left);
        Press(EKeys::W);
        Axis(EKeys::Gamepad_RightTriggerAxis, 1.f);
        if (GravityIndex)
        {
            // Retry mid-flight from the pad. Both riders must keep their own zoom.
            ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=, this]
            {
                const auto& Players = View->GetGameInstance()->GetLocalPlayers();
                for (ULocalPlayer* Player : Players)
                {
                    auto* Rider = CastChecked<ARidgeBike>(Player->GetPlayerController(View->GetWorld())->GetPawn());
                    if (Rider->AirTime() < .25 || RideLab::ReadJump(Rider->GetActorLocation().X).MetresToLip > 0.)
                        return false;
                }
                View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
                Axis(EKeys::Gamepad_RightTriggerAxis, 0.f);
                Press(EKeys::Gamepad_Special_Left);
                const auto& Lab = View->GetWorld()->GetAuthGameMode<ARidgeGameMode>()->GetLab();
                TestTrue(TEXT("Mid-air retry keeps ramp and gravity"),
                    Lab.Jump == RideLab::JumpCount-1 && Lab.GravityIndex == GravityIndex);
                for (ULocalPlayer* Player : Players)
                {
                    const auto* Rider = CastChecked<ARidgeBike>(Player->GetPlayerController(View->GetWorld())->GetPawn());
                    TestTrue(TEXT("Both seats return to the start"), !Rider->GetBikeState().TakeoffStep &&
                        FMath::IsNearlyEqual(Rider->GetBikeState().Position.X, Lab.StartX(), .1));
                }
                return true;
            }), ([this]{ AddError(TEXT("Did not reach airborne retry")); return true; }), 9.f));
            ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
            {
                Press(EKeys::W);
                Axis(EKeys::Gamepad_RightTriggerAxis, 1.f);
            }), .3f));
        }
        struct FFlight
        {
            double Margin = MAX_dbl;
            double RunoutMargin = MAX_dbl;
            double PanelClearance = MAX_dbl;
            int32 Frames = 0;
            bool Landed = false;
            bool Inverted = false;
        };
        ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=, this, Runs = TArray<FFlight>({FFlight{},FFlight{}})]() mutable
        {
            const auto Size = View->Viewport->GetSizeXY();
            for (int32 Seat : {0,1})
            {
                ULocalPlayer* Player = View->GetGameInstance()->GetLocalPlayers()[Seat];
                auto* PC = Player->GetPlayerController(View->GetWorld());
                auto* Rider = CastChecked<ARidgeBike>(PC->GetPawn());
                const auto& State = Rider->GetBikeState();
                auto& Run = Runs[Seat];
                if (Run.Landed || !State.TakeoffStep || (!Run.Frames && (State.bGrounded ||
                    (GravityIndex && RideLab::ReadJump(State.Position.X).MetresToLip > 0.)))) continue;
                if (Flips && !Run.Frames)
                {
                    if (Seat)
                    {
                        // Release the pedal before the fresh RT + down/up gesture.
                        Axis(EKeys::Gamepad_RightTriggerAxis, 0.f);
                        Axis(EKeys::Gamepad_RightTriggerAxis, 1.f);
                        Axis(EKeys::Gamepad_LeftY, -1.f);
                        Axis(EKeys::Gamepad_LeftY, 1.f);
                        Axis(EKeys::Gamepad_LeftY, 0.f);
                        Axis(EKeys::Gamepad_RightTriggerAxis, 0.f);
                    }
                    else
                    {
                        StyleTest::Chord(Rider->GetSimulation(), FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()), 65);
                    }
                }
                if (!Run.Inverted && FMath::Abs(State.Flip) >= 160.)
                {
                    Run.Inverted = true;
                    if (!Seat && FParse::Param(FCommandLine::Get(),TEXT("RidgeCapture")))
                        FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() / TEXT("SplitFlip.png"),true,false);
                }
                const FVector2D Extent(Size.X * Player->Size.X, Size.Y * Player->Size.Y);
                Run.Margin = FMath::Min(Run.Margin, LabFrameMargin(PC, Rider, Extent, &Run.PanelClearance));
                FVector Ahead = Rider->GetActorLocation() + Rider->GetActorForwardVector()*1800.;
                Ahead.Z = RideSurface::Sample(Ahead.X,Ahead.Y).Height;
                FVector2D P;
                const bool Visible = PC->ProjectWorldLocationToScreen(Ahead,P,true);
                Run.RunoutMargin = FMath::Min(Run.RunoutMargin, Visible
                    ? FMath::Min(FMath::Min(P.X,Extent.X-P.X), FMath::Min(P.Y,Extent.Y-P.Y)) : -1.);
                const auto Step = Rider->GetSimulation().GetStepIndex();
                const bool Landing = State.bGrounded && Step >= State.LandingStep + 12;
                if (!Seat && (!Run.Frames || Landing) && FParse::Param(FCommandLine::Get(),TEXT("RidgeCapture")))
                    FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() /
                        (Landing ? TEXT("SplitLanding.png") : TEXT("SplitLip.png")),true,false);
                ++Run.Frames;
                if (!Landing) continue;
                Run.Landed = true;
                if (Flips)
                    TestTrue(TEXT("Both flips complete before landing"), Run.Inverted && State.TrickScore == (Seat ? 270 : 250));
                AddInfo(FString::Printf(TEXT("Jump seat %d at %.1f cm, %d frames, rider margin %.1f px, 18m runout margin %.1f px"),
                    Seat,Rider->GetLookDistance(),Run.Frames,Run.Margin,Run.RunoutMargin));
                TestTrue(TEXT("Independent zoom survives touchdown"),
                    FMath::IsNearlyEqual(Rider->GetLookDistance(),Seat ? 550.-Zoom*50. : 300.,.1));
                TestTrue(TEXT("Helmet and wheels remain in frame through touchdown"),Run.Frames > 1 && Run.Margin >= 0.);
                TestTrue(TEXT("Lab panels stay clear of the wheels during the jump"),Run.PanelClearance > 0.);
                TestTrue(TEXT("Runout stays on screen through touchdown"),Run.RunoutMargin > 0.);
            }
            return Runs[0].Landed && Runs[1].Landed;
        }), ([this]{ AddError(TEXT("Both riders must land")); return true; }), 12.f));
        // Inspect the rendered scene after both pawns have completed their flight.
        if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCheckNanite")))
        {
            ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([View, this]
            {
                int32 Visible = 0, Nanite = 0, Fallback = 0;
                for (TActorIterator<AActor> Actor(View->GetWorld()); Actor; ++Actor)
                {
                    TInlineComponentArray<UStaticMeshComponent*> Parts(*Actor);
                    for (const auto* Part : Parts)
                    {
                        const UStaticMesh* Mesh = Part->GetStaticMesh();
                        const auto* Proxy = Part->GetSceneProxy();
                        if (!Mesh || !Part->IsVisible() || !Proxy) continue;
                        ++Visible;
                        if (!Mesh->HasValidNaniteData()) continue;
                        ++Nanite;
                        if (!Proxy->IsNaniteMesh())
                        {
                            ++Fallback;
                            AddError(FString::Printf(TEXT("Nanite fallback on %s"), *Mesh->GetPathName()));
                        }
                    }
                }
                AddInfo(FString::Printf(TEXT("RideLab mesh components: %d visible, %d with Nanite data, %d fallback"),
                    Visible, Nanite, Fallback));
                TestTrue(TEXT("Split-screen scene has rendered mesh components"), Visible > 0);
                return true;
            })));
        }
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .25f));
        return true;
    }
    for (int32 I = 0; I < 3; ++I) Press(EKeys::F1);
    Axis(EKeys::MouseWheelAxis, 5.f);
    for (int32 I = 0; I < 5; ++I) Press(EKeys::Gamepad_DPad_Right);
    auto Check = [=, this](const TCHAR* Name, double LeftYaw, double RightYaw)
    {
        for (int32 Seat : {0,1})
        {
            ULocalPlayer* Player = View->GetGameInstance()->GetLocalPlayers()[Seat];
            auto* PC = Player->GetPlayerController(View->GetWorld());
            auto* Rider = CastChecked<ARidgeBike>(PC->GetPawn());
            const auto Size = View->Viewport->GetSizeXY();
            const FVector2D Extent(Size.X * Player->Size.X, Size.Y * Player->Size.Y);
            const double Yaw = Rider->GetLookOffset().X;
            TestTrue(TEXT("Each rider keeps their selected view"), Rider->GetLookDistance() < 301. &&
                FMath::Abs(FMath::FindDeltaAngleDegrees(Yaw, Seat ? RightYaw : LeftYaw)) < 15.);
            const double Margin = LabFrameMargin(PC, Rider, Extent);
            AddInfo(FString::Printf(TEXT("%s seat %d yaw %.1f, %.0fx%.0f, margin %.1f px"),
                Name, Seat, Yaw, Extent.X, Extent.Y, Margin));
            TestTrue(TEXT("Both wheel rims and helmet stay in the player's viewport"), Margin >= 0.);
        }
        if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCapture")))
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() / Name, true, false);
    };
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Press(EKeys::RightMouseButton);
        Axis(EKeys::MouseX, -600.f);
        Axis(EKeys::Gamepad_RightX, 1.f);
    }), 1.4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Axis(EKeys::Gamepad_RightX, 0.f);
    }), .675f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Check(TEXT("SplitSide.png"), -90., 135.);
    }), .6f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Axis(EKeys::MouseX, -600.f);
        Press(EKeys::Gamepad_RightThumbstick);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Check(TEXT("SplitBehind.png"), 180., 0.);
        View->InputKey(FInputKeyEventArgs(View->Viewport, Keys, EKeys::RightMouseButton, IE_Released, FPlatformTime::Cycles64()));
    }), .7f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .25f));
    return true;
}
#endif
