#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "InputKeyEventArgs.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Player/Input/RidgeViewport.h"
#include "UnrealClient.h"

namespace RidgeClientInput
{
    inline void Press(URidgeViewport& Viewport, FInputDeviceId Device, const FKey& Key)
    {
        Viewport.InputKey(FInputKeyEventArgs(Viewport.Viewport, Device, Key, IE_Pressed, FPlatformTime::Cycles64()));
    }

    inline void Pedal(URidgeViewport& Viewport, FInputDeviceId Device, float Value)
    {
        Viewport.InputAxis(FInputKeyEventArgs(nullptr, Device, EKeys::Gamepad_RightTriggerAxis,
            Value, 0.0f, 1, FPlatformTime::Cycles64()));
    }

    inline void Look(URidgeViewport& Viewport, FInputDeviceId Device, float X, float Y)
    {
        const uint64 Now = FPlatformTime::Cycles64();
        Viewport.InputAxis(FInputKeyEventArgs(nullptr, Device, EKeys::Gamepad_RightX, X, 0.0f, 1, Now));
        Viewport.InputAxis(FInputKeyEventArgs(nullptr, Device, EKeys::Gamepad_RightY, Y, 0.0f, 1, Now));
    }

    inline APlayerController* PlayerAt(const URidgeViewport& Viewport, int32 Seat)
    {
        const auto& Players = Viewport.GetGameInstance()->GetLocalPlayers();
        return Players.IsValidIndex(Seat) ? Players[Seat]->GetPlayerController(Viewport.GetWorld()) : nullptr;
    }

    inline void Capture(const TCHAR* Name)
    {
        if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCapture")))
        {
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() / Name, true, false);
        }
    }
    inline bool StartKeyboardPair(URidgeViewport* View, FInputDeviceId Keys, FInputDeviceId Pad)
    {
        if (!View || !View->IsFrontEndActive()) return false;
        auto& Mapper = IPlatformInputDeviceMapper::Get();
        Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
        for (auto Key : {EKeys::Enter, EKeys::Down, EKeys::Enter, EKeys::Enter}) Press(*View, Keys, Key);
        Press(*View, Pad, EKeys::Gamepad_Special_Right);
        const int32 Steps = FRidgeSelection::HasSnowEquipment() ? 3 : 2;
        for (int32 Step = 0; Step < Steps; ++Step)
        {
            Press(*View, Keys, EKeys::Enter);
            Press(*View, Pad, EKeys::Gamepad_FaceButton_Bottom);
        }
        if (View->IsFrontEndActive()) return false;
        return PlayerAt(*View, 0) && PlayerAt(*View, 1);
    }
}
#endif
