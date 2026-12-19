#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/World/RideLabFixture.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"
#include "Misc/AutomationTest.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RidgeBike.h"

// Run in a fresh training client so the simulated pad can join the second seat.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabSeatFocusTest, "RidgeSeatInputs.Lab",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabSeatFocusTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!RideLab::Active() || !View || View->IsFrontEndActive()) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    auto Key = [View](FInputDeviceId Device, FKey Button, EInputEvent Event = IE_Pressed)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Device, Button, Event, FPlatformTime::Cycles64()));
    };
    auto Axis = [View, Pad](FKey Button, float Value)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Pad, Button, Value, 0.f, 1, FPlatformTime::Cycles64()));
    };
    Key(Keys, EKeys::P);
    Key(Pad, EKeys::Gamepad_Special_Right);
    const auto& Players = View->GetGameInstance()->GetLocalPlayers();
    if (!TestEqual(TEXT("Keyboard and pad joined"), Players.Num(), 2)) return false;
    const auto* Left = Cast<ARidgeBike>(Players[0]->GetPlayerController(View->GetWorld())->GetPawn());
    const auto* Right = Cast<ARidgeBike>(Players[1]->GetPlayerController(View->GetWorld())->GetPawn());
    if (!Left || !Right) return false;
    Key(Keys, EKeys::W);
    Axis(EKeys::Gamepad_RightTriggerAxis, 1.f);
    const auto Split = MakeShared<double>(0.);
    ADD_LATENT_AUTOMATION_COMMAND(FUntilCommand(([=]
    {
        if (!Left->LabRun.ToSixty || !Right->LabRun.ToSixty) return false;
        *Split = Right->LabRun.ToSixty;
        Key(Keys, EKeys::Down);
        Key(Pad, EKeys::Gamepad_LeftShoulder);
        Axis(EKeys::Gamepad_RightX, 1.f);
        return true;
    }), ([this]{ AddError(TEXT("Both seats should reach 60 km/h")); return true; }), 8.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        AddInfo(FString::Printf(TEXT("During rewind: %.3fs / %.3fs, elapsed %llu / %llu"),
            Left->LabRun.ToSixty, Right->LabRun.ToSixty, Left->LabRun.ElapsedSteps, Right->LabRun.ElapsedSteps));
        TestTrue(TEXT("Only the keyboard rider loses the split"), Left->GetSimulation().IsRewinding() &&
            !Left->LabRun.ToSixty && Right->LabRun.ToSixty == *Split && Left->LabRun.ElapsedSteps < Right->LabRun.ElapsedSteps);
        TestTrue(TEXT("Other seat can charge a jump while pedalling"), Right->GetBikeState().bDriving &&
            Right->GetBikeState().JumpCharge > .5 && !Right->GetSimulation().IsRewinding());
        View->LostFocus(View->Viewport);
    }), .4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Focus loss clears rewind, pedals, camera stick and jump"),
            !Left->GetSimulation().IsRewinding() && !Left->GetBikeState().bDriving && !Right->GetBikeState().bDriving &&
            !Right->GetBikeState().JumpCharge && Right->GetLookOffset().IsNearlyZero());
        View->ReceivedFocus(View->Viewport);
        Key(Pad, EKeys::Gamepad_LeftShoulder, IE_Released);
        Key(Keys, EKeys::Down, IE_Released);
        Key(Keys, EKeys::W);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Late release does not launch a stale jump or resume the pad"),
            !Right->GetBikeState().TakeoffStep && !Right->GetBikeState().bDriving &&
            Right->LabRun.ToSixty == *Split && Left->GetBikeState().bDriving);
        Key(Keys, EKeys::W, IE_Released);
    }), .25f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabReconnectTest, "RidgeSeatReconnect.Lab",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabReconnectTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!RideLab::Active() || !View || View->IsFrontEndActive()) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    const auto Spare = Mapper.AllocateNewInputDeviceId();
    for (auto Id : {Pad, Spare})
        Mapper.Internal_MapInputDeviceToUser(Id, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    auto Press = [View](FInputDeviceId Id, FKey Button, uint64 Stamp = 0)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Id, Button, IE_Pressed, Stamp ? Stamp : FPlatformTime::Cycles64()));
    };
    auto Axis = [View](FInputDeviceId Id, FKey Stick, float Value, uint64 Stamp = 0)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Id, Stick, Value, 0.f, 1, Stamp ? Stamp : FPlatformTime::Cycles64()));
    };
    auto Connect = [](FInputDeviceId Id, bool Connected)
    {
        IPlatformInputDeviceMapper::Get().Internal_SetInputDeviceConnectionState(Id,
            Connected ? EInputDeviceConnectionState::Connected : EInputDeviceConnectionState::Disconnected);
    };
    Press(Keys, EKeys::P);
    Press(Pad, EKeys::Gamepad_Special_Right);
    const auto& Players = View->GetGameInstance()->GetLocalPlayers();
    if (!TestEqual(TEXT("Second pad seat joined"), Players.Num(), 2)) return false;
    const auto* Left = Cast<ARidgeBike>(Players[0]->GetPlayerController(View->GetWorld())->GetPawn());
    const auto* PC = Players[1]->GetPlayerController(View->GetWorld());
    const auto* Right = Cast<ARidgeBike>(PC->GetPawn());
    if (!Left || !Right) return false;
    Press(Keys, EKeys::W);
    Axis(Pad, EKeys::Gamepad_RightTriggerAxis, 1.f);
    Axis(Pad, EKeys::Gamepad_LeftX, .6f);
    Axis(Pad, EKeys::Gamepad_RightX, .6f);
    const auto Old = MakeShared<uint64>();
    const auto Yaw = MakeShared<double>();
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Pad turns and looks right before unplugging"), Right->GetBikeState().Yaw > 3.
            && Right->GetLookOffset().X > 5. && Right->GetBikeState().bDriving);
        *Old = FPlatformTime::Cycles64();
        Connect(Pad, false);
    }), .85f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Disconnect clears throttle and camera"), !View->IsSeatConnected(1)
            && !Right->GetBikeState().bDriving && Right->GetLookOffset().IsNearlyZero());
        Connect(Pad, true);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        // Events sampled before unplugging arrive after the input clear has been consumed.
        *Yaw = Right->GetBikeState().Yaw;
        Axis(Pad, EKeys::Gamepad_LeftX, 1.f, *Old);
        Axis(Pad, EKeys::Gamepad_RightX, 1.f, *Old);
        Axis(Pad, EKeys::Gamepad_RightTriggerAxis, 1.f, *Old);
    }), .15f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        AddInfo(FString::Printf(TEXT("Delayed input: yaw %.2f -> %.2f, look %.2f, driving %d"),
            *Yaw, Right->GetBikeState().Yaw, Right->GetLookOffset().X, int32(Right->GetBikeState().bDriving)));
        TestTrue(TEXT("Old axes cannot resume a turn after reconnect"), View->IsSeatConnected(1)
            && Right->GetBikeState().Yaw == *Yaw && Right->GetLookOffset().IsNearlyZero() && !Right->GetBikeState().bDriving);
        *Yaw = Right->GetBikeState().Yaw;
        Connect(Pad, false);
        Press(Spare, EKeys::Gamepad_Special_Right);
        Connect(Pad, true);
        Axis(Spare, EKeys::Gamepad_RightTriggerAxis, 1.f);
        Axis(Spare, EKeys::Gamepad_LeftX, -1.f);
        Axis(Pad, EKeys::Gamepad_LeftX, 1.f);
        Press(Pad, EKeys::Gamepad_Special_Left);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Only replacement controls seat two and original rider keeps riding"),
            PC->GetPawn() == Right && Right->GetBikeState().bDriving && Right->GetBikeState().Yaw < *Yaw-3.
            && Left->GetBikeState().bDriving && Left->GetBikeState().Yaw == 0.);
        const uint64 Before = FPlatformTime::Cycles64();
        Connect(Spare, false);
        Connect(Spare, true);
        const auto Steps = Left->LabRun.ElapsedSteps;
        Press(Spare, EKeys::Gamepad_Special_Left, Before);
        AddInfo(FString::Printf(TEXT("Delayed View: keyboard elapsed %llu -> %llu"), Steps, Left->LabRun.ElapsedSteps));
        TestTrue(TEXT("Stale View after replug cannot restart the field"), Steps && Left->LabRun.ElapsedSteps == Steps);
        Press(Spare, EKeys::Gamepad_Special_Left);
        TestTrue(TEXT("Fresh View still restarts the field"), !Left->LabRun.ElapsedSteps);
    }), .3f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabRewindDisconnectTest, "RidgeSeatRewindDisconnect.Lab",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabRewindDisconnectTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!RideLab::Active() || !View || View->IsFrontEndActive()) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto First = Mapper.AllocateNewInputDeviceId();
    const auto Second = Mapper.AllocateNewInputDeviceId();
    for (auto Id : {First, Second})
    {
        Mapper.Internal_MapInputDeviceToUser(Id, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
        View->InputKey(FInputKeyEventArgs(View->Viewport, Id, EKeys::Gamepad_Special_Right, IE_Pressed, FPlatformTime::Cycles64()));
    }
    const auto& Players = View->GetGameInstance()->GetLocalPlayers();
    if (!TestEqual(TEXT("Two controllers joined"), Players.Num(), 2)) return false;
    const auto* Left = Cast<ARidgeBike>(Players[0]->GetPlayerController(View->GetWorld())->GetPawn());
    const auto* Right = Cast<ARidgeBike>(Players[1]->GetPlayerController(View->GetWorld())->GetPawn());
    if (!Left || !Right) return false;
    auto Pedal = [View](FInputDeviceId Id)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Id, EKeys::Gamepad_RightTriggerAxis, 1.f, 0.f, 1, FPlatformTime::Cycles64()));
    };
    auto Key = [View, Second](FKey Button, EInputEvent Event, uint64 Stamp = 0)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Second, Button, Event, Stamp ? Stamp : FPlatformTime::Cycles64()));
    };
    Pedal(First);
    Pedal(Second);
    Key(EKeys::Gamepad_LeftShoulder, IE_Pressed);
    const auto Before = MakeShared<uint64>();
    const auto OldStamp = MakeShared<uint64>();
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        *Before = Right->LabRun.ElapsedSteps;
        TestTrue(TEXT("Second seat pedals and holds a full jump charge"),
            Right->GetBikeState().bDriving && Right->GetBikeState().JumpCharge == 1.);
        Key(EKeys::Gamepad_DPad_Down, IE_Pressed);
    }), 1.8f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        AddInfo(FString::Printf(TEXT("Before unplug: right timer %llu -> %llu, left %llu"),
            *Before, Right->LabRun.ElapsedSteps, Left->LabRun.ElapsedSteps));
        TestTrue(TEXT("Only second seat rewinds"), Right->GetSimulation().IsRewinding()
            && Right->LabRun.ElapsedSteps < *Before && Left->LabRun.ElapsedSteps > *Before);
        *OldStamp = FPlatformTime::Cycles64();
        IPlatformInputDeviceMapper::Get().Internal_SetInputDeviceConnectionState(Second, EInputDeviceConnectionState::Disconnected);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Unplug stops rewind and clears held inputs"), !View->IsSeatConnected(1)
            && !Right->GetSimulation().IsRewinding() && !Right->GetBikeState().bDriving && !Right->GetBikeState().JumpCharge);
        *Before = Right->LabRun.ElapsedSteps;
        IPlatformInputDeviceMapper::Get().Internal_SetInputDeviceConnectionState(Second, EInputDeviceConnectionState::Connected);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Key(EKeys::Gamepad_DPad_Down, IE_Pressed, *OldStamp);
        Key(EKeys::Gamepad_LeftShoulder, IE_Released);
    }), .15f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto& S = Right->GetBikeState();
        AddInfo(FString::Printf(TEXT("Reconnected: timer %llu -> %llu, rewind %d, throttle %d, takeoff %llu"),
            *Before, Right->LabRun.ElapsedSteps, int32(Right->GetSimulation().IsRewinding()), int32(S.bDriving), S.TakeoffStep));
        TestTrue(TEXT("Reconnected rider coasts forward without rewinding or jumping"), View->IsSeatConnected(1)
            && Right->LabRun.ElapsedSteps > *Before && !Right->GetSimulation().IsRewinding() && !S.bDriving && !S.TakeoffStep);
        Pedal(Second);
        Key(EKeys::Gamepad_LeftShoulder, IE_Pressed);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("New inputs recharge the jump"), Right->GetBikeState().JumpCharge > .5 && Right->GetBikeState().bDriving);
        Key(EKeys::Gamepad_LeftShoulder, IE_Released);
    }), .3f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Only second rider launches, first keeps riding"), Right->GetBikeState().TakeoffStep
            && !Left->GetBikeState().TakeoffStep && Left->GetBikeState().bDriving && !Left->GetSimulation().IsRewinding());
    }), .15f));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabStationInputsTest, "RidgeSeatStationInputs.Lab",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabStationInputsTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!RideLab::Active() || !View || View->IsFrontEndActive()) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    auto Key = [View, Keys, Pad](FKey Button, EInputEvent Event = IE_Pressed, uint64 Stamp = 0)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Button.IsGamepadKey() ? Pad : Keys, Button, Event,
            Stamp ? Stamp : FPlatformTime::Cycles64()));
    };
    auto Pedal = [View, Pad](float Value, uint64 Stamp = 0)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Pad, EKeys::Gamepad_RightTriggerAxis, Value, 0.f, 1,
            Stamp ? Stamp : FPlatformTime::Cycles64()));
    };
    Key(EKeys::P);
    Key(EKeys::Gamepad_Special_Right);
    const auto& Players = View->GetGameInstance()->GetLocalPlayers();
    if (!TestEqual(TEXT("Two seats joined"), Players.Num(), 2)) return false;
    const auto* Left = Cast<ARidgeBike>(Players[0]->GetPlayerController(View->GetWorld())->GetPawn());
    const auto* Right = Cast<ARidgeBike>(Players[1]->GetPlayerController(View->GetWorld())->GetPawn());
    if (!Left || !Right) return false;
    Key(EKeys::F2);
    const uint64 Old = FPlatformTime::Cycles64();
    // Back on the flat sprint, no gravity-driven motion can mask a stale pedal press.
    Key(EKeys::F1);
    if (!TestEqual(TEXT("Changed from ramp to flat sprint"), Left->GetBikeState().Position.X, RideLab::FirstStraight))
        return false;
    Key(EKeys::W, IE_Pressed, Old);
    Pedal(1.f, Old);
    Key(EKeys::SpaceBar, IE_Pressed, Old);
    Key(EKeys::Gamepad_LeftShoulder, IE_Pressed, Old);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        AddInfo(FString::Printf(TEXT("After station switch: elapsed %llu / %llu, charge %.2f / %.2f"),
            Left->LabRun.ElapsedSteps, Right->LabRun.ElapsedSteps, Left->GetBikeState().JumpCharge, Right->GetBikeState().JumpCharge));
        TestTrue(TEXT("Inputs from the ramp cannot start either timer or charge a jump"),
            !Left->LabRun.ElapsedSteps && !Right->LabRun.ElapsedSteps &&
            !Left->GetBikeState().JumpCharge && !Right->GetBikeState().JumpCharge);
        Key(EKeys::SpaceBar, IE_Released);
        Key(EKeys::Gamepad_LeftShoulder, IE_Released);
    }), .5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        AddInfo(FString::Printf(TEXT("Release after switch: takeoff steps %llu / %llu"),
            Left->GetBikeState().TakeoffStep, Right->GetBikeState().TakeoffStep));
        TestTrue(TEXT("Release after switching cannot launch either rider"),
            !Left->GetBikeState().TakeoffStep && !Right->GetBikeState().TakeoffStep);
        Key(EKeys::R);
        Key(EKeys::W);
        Pedal(1.f);
    }), .2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto Steps = Left->LabRun.ElapsedSteps;
        TestTrue(TEXT("New inputs after retry start both timers"), Steps && Right->LabRun.ElapsedSteps);
        Key(EKeys::Gamepad_Special_Left, IE_Pressed, Old);
        AddInfo(FString::Printf(TEXT("Delayed retry: keyboard timer %llu -> %llu"), Steps, Left->LabRun.ElapsedSteps));
        TestTrue(TEXT("Old View event cannot restart the new session"), Left->LabRun.ElapsedSteps == Steps);
        Key(EKeys::Gamepad_Special_Left);
        TestTrue(TEXT("Fresh View restarts both riders"), !Left->LabRun.ElapsedSteps && !Right->LabRun.ElapsedSteps);
    }), .3f));
    return true;
}
#endif
