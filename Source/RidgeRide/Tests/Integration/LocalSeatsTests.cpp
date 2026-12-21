#if WITH_DEV_AUTOMATION_TESTS
#include "PreviewFixture.h"
#include "RidgeClientInput.h"
#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRewindSeatsTest, "RidgeRewind.Local",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRewindSeatsTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    if (!TestTrue(TEXT("Both seats ready"), RidgeClientInput::StartKeyboardPair(View, Keys, Pad))) return false;
    const auto* Left = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View, 0)->GetPawn());
    const auto* Right = Cast<ARidgeBike>(RidgeClientInput::PlayerAt(*View, 1)->GetPawn());
    if (!Left || !Right) return false;
    RidgeClientInput::Press(*View, Keys, EKeys::W);
    RidgeClientInput::Pedal(*View, Pad, 1.f);
    auto Release = [View](FInputDeviceId Device, const FKey& Key)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Device, Key, IE_Released, FPlatformTime::Cycles64()));
    };
    const auto Distance = [](const ARidgeBike* Bike)
    {
        return FVector::Dist2D(Bike->GetSimulation().GetSpawnPosition(), Bike->GetBikeState().Position);
    };
    const auto Before = MakeShared<FVector2D>();
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        *Before = FVector2D(Distance(Left), Distance(Right));
        RidgeClientInput::Press(*View, Pad, EKeys::Gamepad_DPad_Down);
    }), 1.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("D-pad rewinds right while left keeps riding"),
            Right->GetSimulation().IsRewinding() && Distance(Right) < Before->Y && Distance(Left) > Before->X);
        RidgeClientInput::Capture(TEXT("RidgeRide-Rewind.png"));
        *Before = FVector2D(Distance(Left), Distance(Right));
        Release(Pad, EKeys::Gamepad_DPad_Down);
        RidgeClientInput::Press(*View, Keys, EKeys::Down);
    }), .35f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Keyboard rewinds left while right resumes"),
            Left->GetSimulation().IsRewinding() && !Right->GetSimulation().IsRewinding()
            && Distance(Left) < Before->X && Distance(Right) > Before->Y);
        Release(Keys, EKeys::Down);
        Before->X = Distance(Left);
    }), .35f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Held pedal continues after release"), !Left->GetSimulation().IsRewinding()
            && Distance(Left) > Before->X);
    }), .3f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeLocalSeatsTest, "RidgeRide.Local.SplitScreen",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeLocalSeatsTest::RunTest(const FString& Parameters)
{
    URidgeViewport* Viewport = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestNotNull(TEXT("Ridge viewport in a standalone game"), Viewport))
    {
        return false;
    }
    if (!TestEqual(TEXT("Fresh launch starts with one local player"), Viewport->GetGameInstance()->GetLocalPlayers().Num(), 1))
    {
        return false;
    }

    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const FInputDeviceId First = Mapper.AllocateNewInputDeviceId();
    const FInputDeviceId Second = Mapper.AllocateNewInputDeviceId();
    const FInputDeviceId Replacement = Mapper.AllocateNewInputDeviceId();
    const FPlatformUserId User = Mapper.GetPrimaryPlatformUser();
    for (const FInputDeviceId Device : {First, Second, Replacement})
    {
        Mapper.Internal_MapInputDeviceToUser(Device, User, EInputDeviceConnectionState::Connected);
    }
    if (!TestTrue(TEXT("Fresh launch shows start page"), Viewport->IsFrontEndActive() && Viewport->GetMenuPage() == ERidgeMenuPage::Title))
    {
        return false;
    }
    FPreviewFixture::Complete(*Viewport, 0);
    TestNotNull(TEXT("Cooked turntable is available at launch"), Viewport->GetPreviewTexture(0, false));
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    TestTrue(TEXT("Start opens player count"), Viewport->GetMenuPage() == ERidgeMenuPage::Players);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_DPad_Down);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    TestTrue(TEXT("Two players reach mode selection"), Viewport->IsDualRide() && Viewport->GetMenuPage() == ERidgeMenuPage::Mode);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_DPad_Down);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    TestTrue(TEXT("Free mode is reserved for a later slice"), Viewport->GetMenuPage() == ERidgeMenuPage::Mode);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_DPad_Up);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    TestTrue(TEXT("Race opens rider and equipment choices"), Viewport->GetMenuPage() == ERidgeMenuPage::Selection);
    TestFalse(TEXT("Second device must join before the ride"), Viewport->CanStartRide());
    RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_Special_Right);
    TestTrue(TEXT("Second controller is reserved before gameplay"), Viewport->IsSeatConnected(1));
    FPreviewFixture::Complete(*Viewport, 1);
    TestNotNull(TEXT("Second seat has an independent rider preview"), Viewport->GetPreviewTexture(1, true));
    TestNotNull(TEXT("Second seat has a live rider render target"), Viewport->GetLivePreview(1, true));
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_DPad_Right);
    TestTrue(TEXT("First rider choice does not change second rider choice"),
        Viewport->GetSelection(0).Rider == 1 && Viewport->GetSelection(1).Rider == 0);
    RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_FaceButton_Bottom);
    TestTrue(TEXT("Each player advances selection independently"),
        Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Rider
        && Viewport->GetSelection(1).Stage == ERidgeSelectionStage::Bike);
    RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_DPad_Right);
    TestTrue(TEXT("Second bike choice does not change first bike choice"),
        Viewport->GetSelection(1).Bike == 1 && Viewport->GetSelection(0).Bike == 0);
    const int32 FirstFrame = Viewport->GetPreviewFrame(0);
    const int32 SecondFrame = Viewport->GetPreviewFrame(1);
    const float FirstPitch = Viewport->GetPreviewPitch(0);
    const float SecondPitch = Viewport->GetPreviewPitch(1);
    RidgeClientInput::Look(*Viewport, Second, 1.0f, .8f);
    RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_RightShoulder);
    TestTrue(TEXT("Second preview rotates independently"),
        Viewport->GetPreviewFrame(0) == FirstFrame && Viewport->GetPreviewFrame(1) != SecondFrame);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    if (FRidgeSelection::HasSnowEquipment()) RidgeClientInput::Press(*Viewport, First, EKeys::Gamepad_FaceButton_Bottom);
    FPreviewFixture::Complete(*Viewport, 0);
    TestTrue(TEXT("Ready player keeps a combined preview while the other chooses"),
        Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Ready && Viewport->GetLivePreview(0, true)
        && Viewport->GetLivePreview(0, false) && Viewport->GetSelection(1).Stage == ERidgeSelectionStage::Bike);
    TestFalse(TEXT("First player's readiness cannot launch both players"), Viewport->CanStartRide());
    RidgeClientInput::Capture(TEXT("RidgeRide-DualSelection.png"));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Right stick changes only the second selection camera pitch"),
            Viewport->GetPreviewPitch(0) == FirstPitch && Viewport->GetPreviewPitch(1) > SecondPitch);
        RidgeClientInput::Look(*Viewport, Second, 0.f, 0.f);
        RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_FaceButton_Bottom);
        if (FRidgeSelection::HasSnowEquipment())
        {
            RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_FaceButton_Right);
            TestTrue(TEXT("Second player can revise without clearing first player's readiness"),
                Viewport->GetSelection(0).Stage == ERidgeSelectionStage::Ready
                && Viewport->GetSelection(1).Stage == ERidgeSelectionStage::Bike);
            RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_FaceButton_Bottom);
            RidgeClientInput::Press(*Viewport, Second, EKeys::Gamepad_FaceButton_Bottom);
        }
        TestFalse(TEXT("Start closes the front end"), Viewport->IsFrontEndActive());
        Viewport->LayoutPlayers();
        TestTrue(TEXT("Two side-by-side views"), Viewport->GetCurrentSplitscreenConfiguration() == ESplitScreenType::TwoPlayer_Vertical);
        const auto& Players = Viewport->GetGameInstance()->GetLocalPlayers();
        if (TestEqual(TEXT("Two local players"), Players.Num(), 2))
        {
            TestTrue(TEXT("Rider one is on the left, rider two on the right"),
                Players[0]->Origin == FVector2D(0.0, 0.0) && Players[0]->Size == FVector2D(0.5, 1.0)
                && Players[1]->Origin == FVector2D(0.5, 0.0) && Players[1]->Size == FVector2D(0.5, 1.0));
        }
        APlayerController* FirstPlayer = RidgeClientInput::PlayerAt(*Viewport, 0);
        APlayerController* SecondPlayer = RidgeClientInput::PlayerAt(*Viewport, 1);
        const ARidgeBike* FirstBike = FirstPlayer ? Cast<ARidgeBike>(FirstPlayer->GetPawn()) : nullptr;
        const ARidgeBike* SecondBike = SecondPlayer ? Cast<ARidgeBike>(SecondPlayer->GetPawn()) : nullptr;
        if (!TestNotNull(TEXT("First player bike"), FirstBike) || !TestNotNull(TEXT("Second player bike"), SecondBike))
        {
            return;
        }
        TestTrue(TEXT("Distinct owned camera targets and HUDs"),
            FirstPlayer->GetViewTarget() == FirstBike && SecondPlayer->GetViewTarget() == SecondBike
            && FirstBike != SecondBike && FirstPlayer->GetHUD() && SecondPlayer->GetHUD()
            && FirstPlayer->GetHUD() != SecondPlayer->GetHUD());
        TestTrue(TEXT("Independent rider stamina and signature profiles"),
            FirstBike->GetBikeState().CoastRate==.15 && FirstBike->GetBikeState().bAlternateSignature &&
            SecondBike->GetBikeState().CoastRate==.12 && !SecondBike->GetBikeState().bAlternateSignature);
        TestEqual(TEXT("Selected rider persists into gameplay"), FirstBike->GetSelectedRiderName(), FString(TEXT("尽墨for车")));
        TestEqual(TEXT("Selected bike persists into gameplay"), SecondBike->GetSelectedBikeName(), FString(TEXT("Santa Cruz V10")));

        // The moving seat follows the terrain. Its pitch remains between
        // the initial and current forward grades while the filter catches up.
        const double StartPitch = RideCamera::FollowPitch(RideCamera::TerrainGrade(FirstBike->GetBikeState().Position, 0.));
        RidgeClientInput::Pedal(*Viewport, First, 1.0f);
        RidgeClientInput::Look(*Viewport, Second, .55f, .55f);
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("First pad moves only rider one"), FirstBike->GetBikeState().Speed > 0.0 && SecondBike->GetBikeState().Speed == 0.0);
            const UCameraComponent* LeftCamera = FirstBike->FindComponentByClass<UCameraComponent>();
            const UCameraComponent* RightCamera = SecondBike->FindComponentByClass<UCameraComponent>();
            const double TargetPitch = RideCamera::FollowPitch(RideCamera::TerrainGrade(FirstBike->GetBikeState().Position, 0.));
            const FRotator Left = LeftCamera ? LeftCamera->GetRelativeRotation() : FRotator::ZeroRotator;
            TestTrue(TEXT("Right stick changes only the assigned camera's yaw and pitch"),
                FirstBike->GetLookOffset().IsNearlyZero() && SecondBike->GetLookOffset().X > 5.0
                && SecondBike->GetLookOffset().Y > 3.0 && FMath::IsNearlyZero(SecondBike->GetBikeState().Yaw)
                && LeftCamera && RightCamera && FMath::IsNearlyZero(Left.Yaw) && FMath::IsNearlyZero(Left.Roll)
                && Left.Pitch >= FMath::Min(StartPitch, TargetPitch) - .001
                && Left.Pitch <= FMath::Max(StartPitch, TargetPitch) + .001
                && RightCamera->GetRelativeRotation().Yaw > 5.0 && RightCamera->GetRelativeRotation().Pitch > StartPitch + 3.0);
            TestTrue(TEXT("RT seated with no stamina cost"),FirstBike->GetBikeState().Energy==1. && FirstBike->GetBikeState().Stand==0.);
            RidgeClientInput::Look(*Viewport, Second, 0.0f, 0.0f);
            auto& DeviceMapper = IPlatformInputDeviceMapper::Get();
            DeviceMapper.Internal_SetInputDeviceConnectionState(Second, EInputDeviceConnectionState::Disconnected);
            TestTrue(TEXT("Second seat reports disconnect"), Viewport->DescribeSeat(1).Contains(TEXT("DISCONNECTED")));
            DeviceMapper.Internal_SetInputDeviceConnectionState(Second, EInputDeviceConnectionState::Connected);
            TestFalse(TEXT("Original pad resumes its seat"), Viewport->DescribeSeat(1).Contains(TEXT("DISCONNECTED")));
            DeviceMapper.Internal_SetInputDeviceConnectionState(Second, EInputDeviceConnectionState::Disconnected);
            RidgeClientInput::Press(*Viewport, Replacement, EKeys::Gamepad_Special_Right);
            TestTrue(TEXT("Replacement keeps both players and pawns"), RidgeClientInput::PlayerAt(*Viewport, 0) == FirstPlayer
                && RidgeClientInput::PlayerAt(*Viewport, 1) == SecondPlayer && SecondPlayer->GetPawn() == SecondBike);
            RidgeClientInput::Press(*Viewport, Replacement, EKeys::Gamepad_FaceButton_Bottom);
        }), .30f));

        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("A alone stands and drives the replacement seat"), SecondBike->GetBikeState().Speed>0.
                && SecondBike->GetBikeState().Stand>.6 && SecondBike->GetBikeState().Energy<1.);
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport, Replacement, EKeys::Gamepad_FaceButton_Bottom,IE_Released,FPlatformTime::Cycles64()));
            RidgeClientInput::Pedal(*Viewport,Replacement,1.f);
            RidgeClientInput::Press(*Viewport,Replacement,EKeys::Gamepad_FaceButton_Top);
            const FInputDeviceId Keyboard = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::P);
            RidgeClientInput::Press(*Viewport, Keyboard, EKeys::W);
        }), .30f));

        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("Keyboard plus pad preserves both views"), Viewport->DescribeSeat(0).StartsWith(TEXT("KEYBOARD"))
                && Viewport->DescribeSeat(1).StartsWith(TEXT("GAMEPAD  ")) && FirstBike->GetBikeState().Speed > 0.0
                && SecondBike->GetBikeState().Speed > 0.0);
            TestTrue(TEXT("Ground Y overrides RT without jumping"),SecondBike->GetBikeState().bTucked &&
                !SecondBike->GetBikeState().bDriving && !SecondBike->GetBikeState().TakeoffStep);
            Viewport->InputKey(FInputKeyEventArgs(Viewport->Viewport,Replacement,EKeys::Gamepad_FaceButton_Top,IE_Released,FPlatformTime::Cycles64()));
            RidgeClientInput::Capture(TEXT("RidgeRide-SplitScreen.png"));
        }), .30f));

        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            const FInputDeviceId Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
            RidgeClientInput::Press(*Viewport, Keys, EKeys::F9);
            RidgeClientInput::Press(*Viewport, Keys, EKeys::X);
            RidgeClientInput::Press(*Viewport, Replacement, EKeys::Gamepad_FaceButton_Left);
        }), .25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-Duel.png"));
        }), .17f));
        // Screenshot readback can occupy the entire wall-clock delay before
        // the simulation advances. Check the original 0.29 s window in steps.
        ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=]
        {
            return FirstBike->GetSimulation().GetStepIndex() >= 35 && SecondBike->GetSimulation().GetStepIndex() >= 35;
        }), ([this]{ AddError(TEXT("Split-screen simulation did not advance")); return true; }), 2.f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("Two human seats trade a single hit each"),
                FirstBike->GetBikeState().Hits == 1 && SecondBike->GetBikeState().Hits == 1);
            RidgeClientInput::Capture(TEXT("RidgeRide-DuelResult.png"));
        }), 0.f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            const FInputDeviceId Keys = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
            RidgeClientInput::Press(*Viewport, Keys, EKeys::F9);
            RidgeClientInput::Press(*Viewport, Keys, EKeys::F9);
            RidgeClientInput::Press(*Viewport, Keys, EKeys::W);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("Both human seats receive rear contact"), FirstBike->GetBikeState().Contacts == 1
                && SecondBike->GetBikeState().Contacts == 1);
            RidgeClientInput::Capture(TEXT("RidgeRide-Contact.png"));
        }), 1.25f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), EKeys::F9);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), EKeys::F6);
            RidgeClientInput::Press(*Viewport, Replacement, EKeys::Gamepad_RightShoulder);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            RidgeClientInput::Capture(TEXT("RidgeRide-ThrowSplit.png"));
        }), .44f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            TestTrue(TEXT("Second pad throws at the first seat"), SecondBike->GetBikeState().Toss.Phase == ETossPhase::Hit
                && FirstBike->GetBikeState().Hits == 1 && SecondBike->GetBikeState().Hits == 0);
            RidgeClientInput::Press(*Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), EKeys::F9);
        }), .5f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), EKeys::F5);
            RidgeClientInput::Pedal(*Viewport, Replacement, 1.f);
        }), .2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            TestTrue(TEXT("Rider one on foot while rider two continues"), FirstBike->GetBikeState().Recovery.Phase == ERecovery::Running
                && !SecondBike->GetBikeState().IsDown() && SecondBike->GetBikeState().Speed > 300);
            RidgeClientInput::Capture(TEXT("RidgeRide-RecoverySplit.png"));
            RidgeClientInput::Press(*Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), EKeys::W);
        }), 1.65f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            TestTrue(TEXT("Ordinary lift starts independently"), FirstBike->GetBikeState().Recovery.Phase == ERecovery::Lifting
                && SecondBike->GetBikeState().Speed > 300);
            RidgeClientInput::Capture(TEXT("RidgeRide-TwoHand.png"));
        }), 1.2f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            TestTrue(TEXT("Both can continue after remount"), FirstBike->GetBikeState().Recovery.MountedStep > 0
                && FirstBike->GetBikeState().Speed > 0 && SecondBike->GetBikeState().Speed > 300);
        }), 1.85f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport,IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(),EKeys::F2);
            RidgeClientInput::Press(*Viewport,Replacement,EKeys::Gamepad_DPad_Up);
        }), .18f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport,Replacement,EKeys::Gamepad_RightThumbstick);
            RidgeClientInput::Pedal(*Viewport,Replacement,1.f);
            RidgeClientInput::Press(*Viewport,IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(),EKeys::W);
        }), .17f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            const auto& A = FirstBike->GetBikeState();
            const auto& B = SecondBike->GetBikeState();
            TestTrue(TEXT("Independent gear and stance"),A.Rig==ERideRig::Bike && B.Rig==ERideRig::Board && B.bGoofy
                && A.Speed>0 && B.Speed>0 && A.bSnow && B.bSnow);
            RidgeClientInput::Capture(TEXT("RidgeRide-Mixed.png"));
        }),2.55f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            RidgeClientInput::Press(*Viewport,Replacement,EKeys::Gamepad_DPad_Up);
        }),.18f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
        {
            const auto& A = FirstBike->GetBikeState();
            const auto& B = SecondBike->GetBikeState();
            TestTrue(TEXT("Moving pad swap leaves rider one alone"), A.Rig==ERideRig::Bike && !A.SwapStep &&
                B.Rig==ERideRig::Skis && B.Speed>600 && B.Position.X>1000 && B.Energy<.7 && B.bGoofy);
            RidgeClientInput::Capture(TEXT("RidgeRide-BoomSplit.png"));
        }),.11f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]{}),.42f));
    }), .25f));
    return true;
}

#endif
