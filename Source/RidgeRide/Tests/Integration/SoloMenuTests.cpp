#if WITH_DEV_AUTOMATION_TESTS
#include "RidgeClientInput.h"
#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSoloMenuTest, "RidgeSolo.Menu.Single",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeSoloMenuTest::RunTest(const FString& Parameters)
{
    URidgeViewport* Viewport = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestNotNull(TEXT("Launch a standalone game for the solo smoke test"), Viewport))
    {
        return false;
    }
    if (!TestTrue(TEXT("Fresh launch shows start page"), Viewport->IsFrontEndActive() && Viewport->GetMenuPage() == ERidgeMenuPage::Title))
    {
        return false;
    }
    const FInputDeviceId Keyboard = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
    RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
    TestTrue(TEXT("Keyboard opens single player mode"), !Viewport->IsDualRide() && Viewport->GetMenuPage() == ERidgeMenuPage::Mode);
    RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
    TestTrue(TEXT("Single player reaches loadout"), Viewport->GetMenuPage() == ERidgeMenuPage::Selection);
    TestTrue(TEXT("Rider is selected before vehicle"), Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Rider);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Viewport,this]
    {
        TestNotNull(TEXT("Cooked rider can render in real time"), Viewport->GetLivePreview(0, true));
        RidgeClientInput::Capture(TEXT("RidgeRide-Bruni.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Right);
        TestTrue(TEXT("Rider input changes only the rider"), Viewport->GetSelection(0).Rider == 1 && Viewport->GetSelection(0).Bike == 0);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Viewport,this]
    {
        TestNotNull(TEXT("Second rider can render in real time"), Viewport->GetLivePreview(0, true));
        RidgeClientInput::Capture(TEXT("RidgeRide-SelectRider.png"));
    }), .25f));
    if (FParse::Param(FCommandLine::Get(), TEXT("RidgeIdleCapture")))
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-RiderIdleAccent.png"));
        }), 9.65f));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const float Pitch = Viewport->GetPreviewPitch(0);
        const float Zoom = Viewport->GetPreviewZoom(0);
        for (int32 Step = 0; Step < 4; ++Step)
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::PageUp);
        }
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Equals);
        TestTrue(TEXT("Keyboard raises the orbit camera and zooms in"), Viewport->GetPreviewPitch(0) > Pitch
            && Viewport->GetPreviewZoom(0) > Zoom);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-RiderOverhead.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
        TestTrue(TEXT("Confirming a rider opens vehicle selection"), Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Bike);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Right);
        const int32 InitialFrame = Viewport->GetPreviewFrame(0);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Q);
        TestTrue(TEXT("Keyboard rotates the equipment preview"), Viewport->GetPreviewFrame(0) != InitialFrame);
        TestEqual(TEXT("Single player chose the second bike"), Viewport->GetSelection(0).Bike, 1);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Viewport,this]
    {
        TestNotNull(TEXT("Cooked equipment turntable is available"), Viewport->GetPreviewTexture(0, false));
        RidgeClientInput::Capture(TEXT("RidgeRide-SelectBike.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        if (FRidgeSelection::HasSnowEquipment())
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
            TestTrue(TEXT("Snow selection follows bike"), Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Snow);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Escape);
        }
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Escape);
        TestTrue(TEXT("Backing up preserves both selections"), Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Rider
            && Viewport->GetSelection(0).Rider == 1 && Viewport->GetSelection(0).Bike == 1 && !Viewport->CanStartRide());
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
        if (FRidgeSelection::HasSnowEquipment()) RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Ready.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Enter);
        TestFalse(TEXT("Solo launch closes the menu"), Viewport->IsFrontEndActive());
        TestEqual(TEXT("Solo launch keeps exactly one local player"), Viewport->GetGameInstance()->GetLocalPlayers().Num(), 1);
        const APlayerController* Player = RidgeClientInput::PlayerAt(*Viewport, 0);
        const ARidgeBike* Bike = Player ? Cast<ARidgeBike>(Player->GetPawn()) : nullptr;
        if (TestNotNull(TEXT("Rider is possessed on the test slope"), Bike))
        {
            TestEqual(TEXT("Solo equipment carried into gameplay"), Bike->GetSelectedBikeName(), FString(TEXT("Santa Cruz V10")));
        }
    }), .25f));
    if (FRidgeSelection::HasSnowEquipment())
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::V);
        }), .15f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            auto* Rider = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport, 0)->GetPawn());
            TestTrue(TEXT("Keyboard swaps to selected board"), Rider && Rider->GetBikeState().Rig == ERideRig::Board);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::R);
        }), .25f));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F9);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::X);
    }), .15f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Reach.png"));
    }), .17f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const ARidgeBike* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport, 0)->GetPawn());
        TestTrue(TEXT("Solo partner can be hit"), Bike && Bike->GetBikeState().bHitConfirmed);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F9);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F7);
    }), .20f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const ARidgeBike* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport, 0)->GetPawn());
        TestTrue(TEXT("Practice partner hits EX rider once for five"), Bike && Bike->GetBikeState().Hits == 1
            && Bike->GetBikeState().Stability == 95);
        RidgeClientInput::Capture(TEXT("RidgeRide-Stagger.png"));
    }), .24f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F9);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F9);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
        const ARidgeBike* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport, 0)->GetPawn());
        TestTrue(TEXT("Exit restores solo spawn"), Bike && Bike->GetBikeState().Position.Y == -190
            && Bike->GetBikeState().Stability == 100 && Viewport->GetGameInstance()->GetLocalPlayers().Num() == 1);
    }), .2f));
    for (const ETossPhase Expected : {ETossPhase::Hit, ETossPhase::Blocked, ETossPhase::OutOfRange})
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F6);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::C);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            if (Expected == ETossPhase::Hit) RidgeClientInput::Capture(TEXT("RidgeRide-Throw.png"));
        }), .47f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            const ARidgeBike* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport, 0)->GetPawn());
            TestTrue(TEXT("F6 layout produces its expected throw result"), Bike && Bike->GetBikeState().Toss.Phase == Expected);
            if (Expected == ETossPhase::Hit) RidgeClientInput::Capture(TEXT("RidgeRide-Helmet.png"));
            if (Expected == ETossPhase::Blocked) RidgeClientInput::Capture(TEXT("RidgeRide-Branch.png"));
            if (Expected == ETossPhase::OutOfRange) RidgeClientInput::Capture(TEXT("RidgeRide-Range.png"));
        }), .4f));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F6);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F5);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Fallen.png"));
    }), .64f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F5);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
        TestTrue(TEXT("Waiting for manual retrieval"), Bike && Bike->GetBikeState().Recovery.Phase == ERecovery::Running);
        RidgeClientInput::Capture(TEXT("RidgeRide-Head.png"));
    }), 1.6f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::W);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Run.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport, Keyboard, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
    }), .35f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
        TestTrue(TEXT("Automatic lift after approach"), Bike && Bike->GetBikeState().Recovery.Phase == ERecovery::Lifting);
        RidgeClientInput::Capture(TEXT("RidgeRide-Lift.png"));
    }), .6f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Plant.png"));
    }), .73f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Mount.png"));
    }), .35f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-Pedal.png"));
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
        TestTrue(TEXT("Seat regains bike"), Bike && !Bike->GetBikeState().IsDown());
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F5);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::W);
    }), .42f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
        TestTrue(TEXT("Visible obstacle is solid"), Bike && Bike->GetBikeState().IsDown()
            && Bike->GetBikeState().Recovery.Cause == EFallCause::Obstacle);
        RidgeClientInput::Capture(TEXT("RidgeRide-Impact.png"));
    }), 2.12f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport, Keyboard, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F5);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
        RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
    }), .15f));
    for (int32 I=0; I<6; ++I)
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F4);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::W);
        }), .18f));
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]
        {
            auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
            if (!Bike) { AddError(TEXT("Missing impact rider")); return true; }
            const auto& S = Bike->GetBikeState();
            const auto& Impact = S.Impact;
            if (Bike->GetSimulation().GetStepIndex() > 720)
            {
                AddError(FString::Printf(TEXT("No response in layout %d"), I+1));
                return true;
            }
            if (!Impact.Step) return false;
            const double Time = (Bike->GetSimulation().GetStepIndex() - Impact.Step) * FBikeSimulation::Step;
            if (Time < (I == 5 ? .47 : .38 * Impact.Duration)) return false;
            const EImpact Expected[] = {EImpact::Tap,EImpact::RearLift,EImpact::Scrape,EImpact::RearLift,EImpact::RearLift,EImpact::Ejection};
            TestTrue(FString::Printf(TEXT("Impact layout %d"),I+1),Impact.Kind == Expected[I]);
            const TCHAR* Files[] = {TEXT("RidgeRide-Tap.png"),TEXT("RidgeRide-RearLift.png"),TEXT("RidgeRide-Scrape.png"),
                TEXT("RidgeRide-Down.png"),TEXT("RidgeRide-Up.png"),TEXT("RidgeRide-Ejection.png")};
            RidgeClientInput::Capture(Files[I]);
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport, Keyboard, EKeys::W, IE_Released, FPlatformTime::Cycles64()));
            return true;
        })));
        if (I==1)
        {
            ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
            {
                RidgeClientInput::Capture(TEXT("RidgeRide-Settle.png"));
            }), .6f));
        }
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F4);
        RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F8);
    }), .25f));
    for (int32 Run=0; Run<5; ++Run)
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport,Keyboard,(Run==1 || Run==4) ? EKeys::R : EKeys::F2);
            if (Run==0 || Run==2)
            {
                RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F8);
                RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F8);
            }
            RidgeClientInput::Press(*Viewport,Keyboard,EKeys::W);
            if (Run<2) RidgeClientInput::Press(*Viewport,Keyboard,EKeys::LeftShift);
        }), .15f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
            const auto& S = Bike->GetBikeState();
            TestTrue(TEXT("Mixed course equipment and stamina"), S.bMixedCourse && int32(S.Rig)==FMath::Clamp(Run-1,0,2)
                && S.Energy<1. && S.Speed>0.);
            if (Run==0) RidgeClientInput::Capture(TEXT("RidgeRide-Drive.png"));
            RidgeClientInput::Press(*Viewport,Keyboard,EKeys::SpaceBar);
        }), 1.6f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport,Keyboard,EKeys::SpaceBar,IE_Released,FPlatformTime::Cycles64()));
        }), .55f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            const FKey Keys[] = {EKeys::J,EKeys::K,EKeys::U,EKeys::I};
            const int32 Chords[] = {9,12,1,1,3};
            for (int32 I=0; I<4; ++I) if (Chords[Run] & (1<<I)) RidgeClientInput::Press(*Viewport,Keyboard,Keys[I]);
            for (int32 I=0; I<4; ++I) if (Chords[Run] & (1<<I))
                Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport,Keyboard,Keys[I],IE_Released,FPlatformTime::Cycles64()));
        }), .075f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
            const auto& S = Bike->GetBikeState();
            TestTrue(TEXT("Air pose on snow"), S.bSnow && !S.bGrounded && S.Style>.72 && S.TrickScore==0);
            const TCHAR* Files[] = {TEXT("RidgeRide-Nac.png"),TEXT("RidgeRide-Can.png"),TEXT("RidgeRide-Indy.png"),TEXT("RidgeRide-Spread.png"),TEXT("RidgeRide-SkiCross.png")};
            RidgeClientInput::Capture(Files[Run]);
        }), .29f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
            const auto& S = Bike->GetBikeState();
            TestTrue(FString::Printf(TEXT("Landed with reward (run %d, grounded %d, points %d/%d, restore %.3f, energy %.3f)"),
                Run, int32(S.bGrounded), int32(S.TrickScore), int32(S.Move().Points), S.LastRestore, S.Energy),
                S.bGrounded && S.TrickScore==S.Move().Points && S.LastRestore>0);
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport,Keyboard,EKeys::W,IE_Released,FPlatformTime::Cycles64()));
            if (Run<2) Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport,Keyboard,EKeys::LeftShift,IE_Released,FPlatformTime::Cycles64()));
            if (Run==0 || Run==2) RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F8);
            if (Run==2) RidgeClientInput::Capture(TEXT("RidgeRide-BoardLand.png"));
        }), 1.04f));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport,Keyboard,EKeys::V);
    }),.12f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        const auto* Bike = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*Viewport,0)->GetPawn());
        const auto& S = Bike->GetBikeState();
        TestTrue(TEXT("Skis to bike in place keeps the cross score"),S.Rig==ERideRig::Bike &&
            S.TrickScore==180 && S.Position.X>1000. && S.Speed>300. && S.SwapStep>0);
        RidgeClientInput::Capture(TEXT("RidgeRide-Boom.png"));
    }),.12f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Capture(TEXT("RidgeRide-AfterSwap.png"));
    }),.46f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        RidgeClientInput::Press(*Viewport,Keyboard,EKeys::F2);
    }),.25f));
    if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCapture")))
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::F8);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::W);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::E);
        }), .25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-Wheelie.png"));
        }), 1.25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport, Keyboard, EKeys::E, IE_Released, FPlatformTime::Cycles64()));
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::Q);
        }), .25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-Tuck.png"));
        }), .9f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::S);
        }), .25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-Stoppie.png"));
        }), .35f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}), .3f));
    }
    return true;
}

#endif
