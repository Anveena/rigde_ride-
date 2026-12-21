#include "RidgeViewport.h"
#include "Launch/RidgeLaunch.h"
#include "Loadout/RidgeCatalog.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "HAL/IConsoleManager.h"
#include "InputKeyEventArgs.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Vehicles/Bike/RideDisplay.h"
#include "Framework/RidgeGameMode.h"
#include "UI/Selection/RidgeModelPreview.h"

namespace
{
    struct FDigitalBinding
    {
        FKey Key;
        ERideAction Action;
    };

    const FDigitalBinding DigitalBindings[] = {
        {EKeys::A, ERideAction::SteerLeft},
        {EKeys::D, ERideAction::SteerRight},
        {EKeys::W, ERideAction::Pedal},
        {EKeys::S, ERideAction::Brake},
        {EKeys::Q, ERideAction::WeightForward},
        {EKeys::E, ERideAction::WeightBack},
        {EKeys::LeftShift, ERideAction::Sprint},
        {EKeys::LeftControl, ERideAction::Drift},
        {EKeys::J, ERideAction::AirLB},
        {EKeys::K, ERideAction::AirLT},
        {EKeys::U, ERideAction::AirRB},
        {EKeys::I, ERideAction::AirRT},
        {EKeys::F, ERideAction::AirY},
        {EKeys::H, ERideAction::AirX},
        {EKeys::T, ERideAction::Tuck},
        {EKeys::V, ERideAction::NextRig},
        {EKeys::Gamepad_DPad_Up, ERideAction::NextRig},
        {EKeys::G, ERideAction::SwitchStance},
        {EKeys::Gamepad_RightThumbstick, ERideAction::SwitchStance},
        {EKeys::Z, ERideAction::AttackLeft},
        {EKeys::X, ERideAction::AttackRight},
        {EKeys::C, ERideAction::Toss},
        {EKeys::Gamepad_RightShoulder, ERideAction::PadThrow},
        {EKeys::SpaceBar, ERideAction::Jump},
        {EKeys::Down, ERideAction::Rewind},
        {EKeys::Gamepad_DPad_Down, ERideAction::Rewind},
        {EKeys::R, ERideAction::Reset},
        {EKeys::Gamepad_FaceButton_Bottom, ERideAction::PadBottom},
        {EKeys::Gamepad_FaceButton_Top, ERideAction::PadTop},
        {EKeys::Gamepad_LeftShoulder, ERideAction::PadJump},
        {EKeys::Gamepad_FaceButton_Left, ERideAction::PadLeft},
        {EKeys::Gamepad_LeftThumbstick, ERideAction::Drift},
        {EKeys::Gamepad_FaceButton_Right, ERideAction::PadRight},
        {EKeys::Gamepad_Special_Left, ERideAction::Reset}
    };

    float ApplyStickDeadzone(float Value)
    {
        return FMath::Sign(Value) * FMath::GetMappedRangeValueClamped(FVector2f(.15f, 1.0f),
            FVector2f(0.0f, 1.0f), FMath::Abs(Value));
    }
}

double URidgeViewport::InputTime(uint64 Timestamp) const
{
    return Seats.Elapsed(Timestamp ? Timestamp : FPlatformTime::Cycles64());
}

void URidgeViewport::Init(FWorldContext& WorldContext, UGameInstance* OwningGameInstance, bool bCreateNewAudioDevice)
{
    Super::Init(WorldContext, OwningGameInstance, bCreateNewAudioDevice);
    // Avoid reading the runtime catalog from the viewport class default object.
    const auto& Launch = FRidgeLaunch::Get();
    if (Launch.Error.IsEmpty() && Launch.Options != TEXT("help"))
    {
        for (auto& Selection : Selections) Selection.ResetToDefaults();
    }
    ConnectionHandle = IPlatformInputDeviceMapper::Get().GetOnInputDeviceConnectionChange().AddUObject(
        this, &URidgeViewport::OnDeviceConnection);
}

void URidgeViewport::DetachViewportClient()
{
    Assets.Reset();
    Travel.Shutdown();
    CloseFrontEnd();
    IPlatformInputDeviceMapper::Get().GetOnInputDeviceConnectionChange().Remove(ConnectionHandle);
    Super::DetachViewportClient();
}

void URidgeViewport::LostFocus(FViewport* InViewport)
{
    for (int32 Seat = 0; Seat < SeatCount; ++Seat)
    {
        ClearInput(Seat);
        Orbits[Seat].Stick = FVector2D::ZeroVector;
        Orbits[Seat].ZoomAxis = 0.f;
    }
    Super::LostFocus(InViewport);
}

void URidgeViewport::Draw(FViewport* InViewport, FCanvas* SceneCanvas)
{
    Super::Draw(InViewport, SceneCanvas);
    if (!FrontEnd && InitialDraws > 0) --InitialDraws;
}

void URidgeViewport::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    Travel.Pump(*this);
    if (Travel.Busy()) return;
    PumpAssets();
    if (!FrontEnd || Page != ERidgeMenuPage::Selection)
    {
        return;
    }

    for (int32 Seat = 0; Seat < (bDualRide ? SeatCount : 1); ++Seat)
    {
        if (!IsSeatConnected(Seat))
        {
            continue;
        }
        if (Selections[Seat].CardFocus != INDEX_NONE) continue;
        FPreviewOrbit& Orbit = Orbits[Seat];
        if (!Orbit.Stick.IsNearlyZero())
        {
            RotatePreview(Seat, Orbit.Stick.X * DeltaSeconds * 128.0, Orbit.Stick.Y * DeltaSeconds * 104.0);
        }
        if (Orbit.ZoomAxis != 0.f)
        {
            ZoomPreview(Seat, Orbit.ZoomAxis * DeltaSeconds * 5.f);
        }
        Orbit.FrameTime += DeltaSeconds;
        if (Orbit.FrameTime < 1.f / 30.f)
        {
            continue;
        }

        const auto& Preview = LivePreviews[Seat];
        if (Preview && (Orbit.bDirty || Preview->NeedsFrame()))
        {
            Preview->Render(static_cast<float>(Orbit.Yaw), Orbit.Pitch, Orbit.Zoom, Orbit.FrameTime);
        }
        Orbit.FrameTime = 0.f;
        Orbit.bDirty = false;
    }
}

bool URidgeViewport::CanUseMouseCamera() const
{
    // The lab can coast immediately after F1. Looking around must not claim
    // the keyboard or displace a pad assigned to the first rider.
    return Seats.HasKeyboard() || (FRidgeLaunch::Get().LabTools() && !Seats.Pad(0).IsValid());
}

bool URidgeViewport::InputKey(const FInputKeyEventArgs& Args)
{
    if (Travel.Busy()) return true;
    if (IsStaleInput(Args)) return true;
    if (FrontEnd) return HandleMenuKey(Args);

    // Priority is observable: lab reset overrides normal reset, review can
    // consume a station key before practice, and snowboard R3 reaches stance.
    if (HandleDebugKey(Args) || HandleCameraKey(Args) || HandleLabKey(Args) ||
        HandleReviewKey(Args) || HandlePracticeKey(Args) || HandleJoinKey(Args) ||
        HandleRideKey(Args))
    {
        return true;
    }
    return Super::InputKey(Args);
}

bool URidgeViewport::HandleDebugKey(const FInputKeyEventArgs& Args)
{
    if (Args.Key==EKeys::Insert || Args.Key==EKeys::LeftBracket ||
        Args.Key==EKeys::RightBracket || Args.Key==EKeys::Home)
    {
        if (auto* Mode=GetWorld()->GetAuthGameMode<ARidgeGameMode>(); Mode && Mode->ShowDebug &&
            !FRideWorld::Get().Contacts.Bodies.IsEmpty())
        {
            if (Args.Event==IE_Pressed) Mode->InspectObjects(Args.Key);
            return true;
        }
    }
    if (Args.Key == EKeys::Pause || Args.Key == EKeys::Period || Args.Key == EKeys::Comma)
    {
        if (auto* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>(); Mode && Mode->ShowDebug)
        {
            if (Args.Event == IE_Pressed) Mode->DebugClock(Args.Key);
            return true;
        }
    }
    if (Args.Key == EKeys::F10 || Args.Key == EKeys::PageUp || Args.Key == EKeys::PageDown)
    {
        if (auto* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>(); Mode && Args.Event == IE_Pressed)
        {
            if (Args.Key == EKeys::F10) Mode->SaveTraces(TEXT("manual"));
            else if (Args.Key == EKeys::PageUp)
            {
                if (Mode->DebugRate() != 1.) Mode->DebugClock(Mode->DebugRate() == 0. ? EKeys::Pause : EKeys::Comma);
                Mode->ShowDebug = !Mode->ShowDebug;
            }
            else
            {
                Mode->ShowDebug = true;
                Mode->DebugPage = (Mode->DebugPage + 1) % 3;
            }
        }
        return true;
    }
    if (Args.Key == EKeys::F8)
    {
        if (Args.Event == IE_Pressed)
        {
            if (IConsoleVariable* Debug = IConsoleManager::Get().FindConsoleVariable(TEXT("ridge.BikeDebug")))
            {
                Debug->Set((Debug->GetInt() + 1) % 3, ECVF_SetByConsole);
            }
        }
        return true;
    }
    return false;
}

bool URidgeViewport::HandleCameraKey(const FInputKeyEventArgs& Args)
{
    if (Args.Key == EKeys::RightMouseButton && CanUseMouseCamera())
    {
        if (auto* Rider = FindBike(0)) Rider->HoldLook(Args.Event != IE_Released);
        return true;
    }
    if (Args.Key == EKeys::N && RideSurface::HasGuide())
    {
        if (Args.Event == IE_Pressed) bShowTrailGuide = !bShowTrailGuide;
        return true;
    }
    const bool ZoomIn = Args.Key == EKeys::Gamepad_DPad_Right;
    const bool ZoomOut = Args.Key == EKeys::Gamepad_DPad_Left;
    const bool Center = Args.Key == EKeys::MiddleMouseButton || Args.Key == EKeys::Home
        || Args.Key == EKeys::Gamepad_RightThumbstick;
    if (!ZoomIn && !ZoomOut && !Center) return false;

    const int32 Seat = Args.Key.IsGamepadKey() ? Seats.ConnectedPadSeat(Args.InputDevice)
        : (CanUseMouseCamera() ? 0 : INDEX_NONE);
    if (Seat == INDEX_NONE) return false;
    ARidgeBike* Bike = FindBike(Seat);
    if (!Bike) return false;
    if (Args.Key == EKeys::Gamepad_RightThumbstick && Bike->GetBikeState().Rig == ERideRig::Board)
        return false;

    if (Center && Args.Event == IE_Pressed) Bike->CenterLook();
    if (!Center && (Args.Event == IE_Pressed || Args.Event == IE_Repeat))
        Bike->ZoomLook(ZoomIn ? 1. : -1.);
    return true;
}

bool URidgeViewport::HandleLabKey(const FInputKeyEventArgs& Args)
{
    if (!FRidgeLaunch::Get().LabTools()) return false;
    const FKey& Key = Args.Key;
    const bool LabKey = Key == EKeys::F1 || Key == EKeys::F2 || Key == EKeys::F3 || Key == EKeys::R
        || Key == EKeys::LeftBracket || Key == EKeys::RightBracket || Key == EKeys::BackSpace
        || Key == EKeys::Gamepad_Special_Left;
    if (!LabKey) return false;
    if (Key == EKeys::Gamepad_Special_Left && Seats.ConnectedPadSeat(Args.InputDevice) == INDEX_NONE) return true;
    if (Args.Event == IE_Pressed)
    {
        if (auto* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>()) Mode->LabKey(Key);
    }
    return true;
}

bool URidgeViewport::HandleReviewKey(const FInputKeyEventArgs& Args)
{
    if (!FRidgeLaunch::Get().Review()) return false;
    const int32 Seat = Args.Key.IsGamepadKey() ? Seats.ConnectedPadSeat(Args.InputDevice)
        : (Seats.Pad(0).IsValid() ? INDEX_NONE : 0);
    if (Seat == INDEX_NONE) return false;
    ARidgeBike* Rider = FindBike(Seat);
    if (!Rider) return false;

    auto& Review = Rider->Review;
    const bool WasPlaying = Review.Playing;
    const bool Press = Args.Event == IE_Pressed;
    if (Review.Key(Args.Key, Press))
    {
        if (WasPlaying != Review.Playing) Rider->GetSimulation().SuspendInput(InputTime(Args.EventTimestamp));
        return true;
    }

    const bool NextStation = Args.Key == EKeys::F2 ||
        (Args.Key == EKeys::Gamepad_FaceButton_Left && Rider->GetBikeState().bGrounded);
    if (!NextStation || RideSurface::Course().Stations.IsEmpty()) return false;
    if (Press) Rider->SubmitInput({InputTime(Args.EventTimestamp), ERideAction::NextStation, 1});
    return true;
}

bool URidgeViewport::HandlePracticeKey(const FInputKeyEventArgs& Args)
{
    const auto& Launch = FRidgeLaunch::Get();
    if (!Launch.PracticeTools() && !RideSurface::Course().HasDrills()) return false;

    const FKey& Key = Args.Key;
    const bool PracticeKey = Key == EKeys::F2 || Key == EKeys::F4 || Key == EKeys::F5 ||
        Key == EKeys::F6 || Key == EKeys::F7 || Key == EKeys::F9;
    if (!PracticeKey) return false;
    if (Args.Event != IE_Pressed) return true;

    if (auto* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>())
    {
        if (Key == EKeys::F2) Mode->CycleStylePractice();
        else if (Key == EKeys::F4) Mode->CycleImpactPractice();
        else if (Key == EKeys::F5) Mode->CycleRecoveryPractice();
        else if (Key == EKeys::F7) Mode->CuePracticePartner(InputTime(Args.EventTimestamp));
        else Mode->CycleContactPractice(Key == EKeys::F6);
    }
    return true;
}

bool URidgeViewport::HandleJoinKey(const FInputKeyEventArgs& Args)
{
    if (Args.Key == EKeys::P)
    {
        if (Args.Event == IE_Pressed)
        {
            ClaimKeyboard(Args.EventTimestamp);
        }
        return true;
    }
    if (Args.Key == EKeys::Gamepad_Special_Right)
    {
        if (Args.Event == IE_Pressed)
        {
            JoinPad(Args.InputDevice, Args.EventTimestamp);
        }
        return true;
    }
    return false;
}

bool URidgeViewport::HandleRideKey(const FInputKeyEventArgs& Args)
{
    for (const FDigitalBinding& Binding : DigitalBindings)
    {
        if (Binding.Key != Args.Key)
        {
            continue;
        }
        if (Args.Event != IE_Pressed && Args.Event != IE_Released)
        {
            return true;
        }
        if (!Args.Key.IsGamepadKey() && !Seats.Pad(0).IsValid() && Args.Event == IE_Pressed)
        {
            ClaimKeyboard(Args.EventTimestamp);
        }
        const int32 Seat = Args.Key.IsGamepadKey() ? Seats.ConnectedPadSeat(Args.InputDevice) : (Seats.HasKeyboard() ? 0 : INDEX_NONE);
        if (Seat != INDEX_NONE)
        {
            Submit(Seat, {InputTime(Args.EventTimestamp), Binding.Action, Args.Event == IE_Pressed ? 1.0f : 0.0f});
        }
        return true;
    }
    return false;
}

bool URidgeViewport::InputAxis(const FInputKeyEventArgs& Args)
{
    if (Travel.Busy()) return true;
    if (IsStaleInput(Args)) return true;
    if (FrontEnd)
    {
        const int32 Seat = Seats.FindPad(Args.InputDevice);
        if (Page == ERidgeMenuPage::Selection && Seat != INDEX_NONE && IsSeatConnected(Seat)
            && Selections[Seat].CardFocus == INDEX_NONE)
        {
            if (Args.Key == EKeys::Gamepad_LeftY)
            {
                Orbits[Seat].ZoomAxis = ApplyStickDeadzone(Args.AmountDepressed);
            }
            else if (Args.Key == EKeys::Gamepad_RightX)
            {
                Orbits[Seat].Stick.X = ApplyStickDeadzone(Args.AmountDepressed);
            }
            else if (Args.Key == EKeys::Gamepad_RightY)
            {
                Orbits[Seat].Stick.Y = ApplyStickDeadzone(Args.AmountDepressed);
            }
        }
        return true;
    }
    if (Args.Key == EKeys::MouseX || Args.Key == EKeys::MouseY || Args.Key == EKeys::MouseWheelAxis)
    {
        if (CanUseMouseCamera() && Args.AmountDepressed != 0.f)
        {
            if (ARidgeBike* Bike = FindBike(0))
            {
                // Mouse deltas already accumulate all samples in this frame.
                const double Degrees = Args.AmountDepressed * .15;
                if (Args.Key == EKeys::MouseWheelAxis) Bike->ZoomLook(Args.AmountDepressed);
                else if (Args.Key == EKeys::MouseX) Bike->RotateLook(Degrees, 0.);
                else Bike->RotateLook(0., Degrees);
            }
        }
        return true;
    }
    const int32 Seat = Seats.ConnectedPadSeat(Args.InputDevice);
    if (Args.Key == EKeys::Gamepad_RightX || Args.Key == EKeys::Gamepad_RightY)
    {
        if (Seat != INDEX_NONE)
        {
            if (ARidgeBike* Bike = FindBike(Seat))
            {
                Bike->SetLookAxis(Args.Key == EKeys::Gamepad_RightX, ApplyStickDeadzone(Args.AmountDepressed));
            }
        }
        return true;
    }

    ERideAction Action;
    float Value = Args.AmountDepressed;
    if (Args.Key == EKeys::Gamepad_LeftX)
    {
        Action = ERideAction::Steer;
        Value = ApplyStickDeadzone(Value);
    }
    else if (Args.Key == EKeys::Gamepad_LeftY)
    {
        Action = ERideAction::Weight;
        Value = -ApplyStickDeadzone(Value);
    }
    else if (Args.Key == EKeys::Gamepad_RightTriggerAxis)
    {
        Action = ERideAction::PadPedal;
    }
    else if (Args.Key == EKeys::Gamepad_LeftTriggerAxis)
    {
        Action = ERideAction::PadBrake;
    }
    else
    {
        return Super::InputAxis(Args);
    }
    if (Seat != INDEX_NONE)
    {
        Submit(Seat, {InputTime(Args.EventTimestamp), Action, Value});
    }
    return true;
}

bool URidgeViewport::IsStaleInput(const FInputKeyEventArgs& Args) const
{
    const auto Pad = Args.Key.IsGamepadKey() ? Args.InputDevice : INPUTDEVICEID_NONE;
    return Seats.IsStale(Args.EventTimestamp, Pad, FrontEnd.IsValid());
}

void URidgeViewport::JoinPad(FInputDeviceId Device, uint64 Timestamp)
{
    UGameInstance* Instance = GetGameInstance();
    if (!Device.IsValid() || !Instance || Instance->GetLocalPlayers().IsEmpty())
    {
        return;
    }
    // A queued Start can arrive after unplugging, even after another pad took the seat.
    if (IPlatformInputDeviceMapper::Get().GetInputDeviceConnectionState(Device) == EInputDeviceConnectionState::Disconnected)
    {
        return;
    }
    const int32 Seat = Seats.SeatForJoin(Device, bDualRide);
    if (Seat == INDEX_NONE) return;
    const bool NewDevice = Seats.Pad(Seat) != Device;
    if (NewDevice)
    {
        if (!FrontEnd && !Instance->GetLocalPlayers().IsValidIndex(Seat))
        {
            FString Error;
            if (!Instance->CreateLocalPlayer(-1, Error, true))
            {
                UE_LOG(LogTemp, Warning, TEXT("Could not join rider %d: %s"), Seat + 1, *Error);
                return;
            }
        }
        ClearInput(Seat, Timestamp);
        UE_LOG(LogTemp, Display, TEXT("Ridge Ride: device %d joined rider %d"), Device.GetId(), Seat + 1);
    }
    Seats.Bind(Seat, Device);
    if (FrontEnd) UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::ClaimKeyboard(uint64 Timestamp)
{
    if (!Seats.HasKeyboard())
    {
        if (Seats.Pad(0).IsValid())
        {
            ClearInput(0, Timestamp);
        }
        Seats.ClaimKeyboard();
        if (FrontEnd)
        {
            Orbits[0].Stick = FVector2D::ZeroVector;
            Orbits[0].ZoomAxis = 0.f;
            UpdatePreview(0);
        }
        RefreshFrontEnd();
    }
}

ARidgeBike* URidgeViewport::FindBike(int32 Seat) const
{
    const UGameInstance* Instance = GetGameInstance();
    if (!Instance || !Instance->GetLocalPlayers().IsValidIndex(Seat))
    {
        return nullptr;
    }
    const ULocalPlayer* Player = Instance->GetLocalPlayers()[Seat];
    if (const APlayerController* Controller = Player->GetPlayerController(GetWorld()))
    {
        return Cast<ARidgeBike>(Controller->GetPawn());
    }
    return nullptr;
}

void URidgeViewport::Submit(int32 Seat, const FRideInputEvent& Event) const
{
    if (ARidgeBike* Bike = FindBike(Seat))
    {
        const auto* Mode=GetWorld()->GetAuthGameMode<ARidgeGameMode>();
        if (Mode && Mode->HasInputSource(Seat)) return;
        Bike->SubmitInput(Event);
    }
}

void URidgeViewport::ClearInput(int32 Seat, uint64 Timestamp) const
{
    Submit(Seat, {InputTime(Timestamp), ERideAction::Clear, 0.0f});
}

void URidgeViewport::OnDeviceConnection(EInputDeviceConnectionState State, FPlatformUserId User, FInputDeviceId Device)
{
    const int32 Seat = Seats.FindPad(Device);
    if (Seat != INDEX_NONE)
    {
        Orbits[Seat].Stick = FVector2D::ZeroVector;
        Orbits[Seat].ZoomAxis = 0.f;
        Selections[Seat].CardFocus = INDEX_NONE;
        Seats.ConnectionChanged(Seat, State == EInputDeviceConnectionState::Connected, FPlatformTime::Cycles64());
        if (!Seats.PadConnected(Seat) && Selections[Seat].Stage == ERidgeSelectionStage::Ready)
        {
            Selections[Seat].Stage = Selections[Seat].Rig == ERideRig::Bike ? ERidgeSelectionStage::Bike : ERidgeSelectionStage::Snow;
        }
        ClearInput(Seat);
        if (FrontEnd)
        {
            UpdatePreview(Seat);
        }
        RefreshFrontEnd();
    }
}

void URidgeViewport::BeginLab()
{
    bDualRide = true;
    SetMouseCaptureMode(EMouseCaptureMode::CapturePermanently_IncludingInitialMouseDown);
    if (FSlateApplication::IsInitialized()) FSlateApplication::Get().SetAllUserFocusToGameViewport();
}

void URidgeViewport::BeginFrontEnd()
{
    if (FrontEnd || !FSlateApplication::IsInitialized())
    {
        return;
    }
    if (!Assets || Assets->Epoch() != FRideTravel::WorldId()) BeginAssets(FRideTravel::WorldId(), false);
    Page = ERidgeMenuPage::Title;
    SetMouseCaptureMode(EMouseCaptureMode::NoCapture);
    if (APlayerController* Controller = GetWorld()->GetFirstPlayerController())
    {
        Controller->SetShowMouseCursor(true);
    }
    UpdatePreview(0);
    Assets->Pump();
    FrontEnd = SNew(SRidgeFrontEnd, this);
    AddViewportWidgetContent(FrontEnd.ToSharedRef(), 20);
    FSlateApplication::Get().SetAllUserFocusToGameViewport();
}

void URidgeViewport::CloseFrontEnd()
{
    if (FrontEnd)
    {
        RemoveViewportWidgetContent(FrontEnd.ToSharedRef());
        FrontEnd.Reset();
    }
    for (int32 Seat = 0; Seat < SeatCount; ++Seat) PreviewReady[Seat] = PreviewFailed[Seat] = false;
    for (auto& Texture : PreviewTextures)
    {
        Texture = nullptr;
    }
    for (auto& Preview : LivePreviews)
    {
        Preview.Reset();
    }
}

bool URidgeViewport::IsSeatConnected(int32 Seat) const
{
    return Seats.Connected(Seat);
}

bool URidgeViewport::CanStartRide() const
{
    return IsSeatConnected(0) && Selections[0].Stage == ERidgeSelectionStage::Ready
        && (!bDualRide || (IsSeatConnected(1) && Selections[1].Stage == ERidgeSelectionStage::Ready));
}

UTexture2D* URidgeViewport::GetPreviewTexture(int32 Seat, bool bRider) const
{
    return PreviewTextures[Seat * 2 + (bRider ? 0 : 1)];
}

int32 URidgeViewport::GetPreviewFrame(int32 Seat) const
{
    return FMath::RoundToInt32((FMath::UnwindDegrees(Orbits[Seat].Yaw) + 360.0) / 15.0) % 24;
}

UTextureRenderTarget2D* URidgeViewport::GetLivePreview(int32 Seat, bool bRider) const
{
    const TSharedPtr<FRidgeModelPreview>& Preview = LivePreviews[Seat];
    return Page == ERidgeMenuPage::Selection && Preview && (bRider || Selections[Seat].Stage != ERidgeSelectionStage::Rider)
        ? Preview->GetTexture() : nullptr;
}

void URidgeViewport::RefreshFrontEnd()
{
    if (FrontEnd)
    {
        FrontEnd->Refresh();
    }
}

void URidgeViewport::BeginAssets(uint64 Epoch, bool Partition)
{
    uint64 Usage, Budget;
    const auto Limits = FRideMemoryBudget::Measure(Usage, Budget);
    Assets.Reset();
    Assets = MakeShared<RideAssets::FPool>(Epoch, Partition ? FRideMemoryBudget::GearShare(Usage, Budget) : Limits);
    for (int32 Seat = 0; Seat < SeatCount; ++Seat)
    {
        Tickets[Seat] = {};
        Applied[Seat][0] = Applied[Seat][1] = {};
    }
}

void URidgeViewport::PrimeTravelAssets(uint64 Epoch, int32 Players, bool Partition)
{
    BeginAssets(Epoch, Partition);
    if (!Players)
    {
        Page = ERidgeMenuPage::Title;
        UpdatePreview(0);
    }
    for (int32 Seat = 0; Seat < Players; ++Seat)
    {
        const auto& Choice = Selections[Seat];
        Tickets[Seat] = Assets->Ride(Seat, RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider),
            RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike), Choice.Rig == ERideRig::Bike ? nullptr : &Choice.EquipmentItem(),
            true, FVector::ZeroVector, {});
    }
    Assets->PrimeTravel();
}

void URidgeViewport::DropPreview(int32 Seat)
{
    if (Assets) Assets->Drop(Seat);
    LivePreviews[Seat].Reset();
    PreviewTextures[2*Seat] = PreviewTextures[2*Seat+1] = nullptr;
    PreviewReady[Seat] = PreviewFailed[Seat] = false;
    Tickets[Seat] = {};
}

void URidgeViewport::UpdatePreview(int32 Seat)
{
    using namespace RideAssets;
    const auto& Choice = Selections[Seat];
    const bool Room = Page == ERidgeMenuPage::Selection;
    if (!Assets || (Seat && (!Room || !bDualRide)) || (Room && !IsSeatConnected(Seat)))
    {
        DropPreview(Seat);
        return;
    }
    FRequest Request;
    Request.Room = Room;
    if (Room)
    {
        const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider);
        Request.Selection = Rider.Id;
        Request.Needs.Add({Rider.Mesh, EKind::Body});
        Request.Needs.Add({Floor, EKind::Material});
        Request.Needs.Add({Wall, EKind::Material});
        if (Choice.Stage == ERidgeSelectionStage::Rider)
        {
            Request.Needs.Add({Rider.Idle, EKind::Animation});
            Request.Needs.Add({Rider.IdleAccent, EKind::Animation});
            Request.Needs.Add({Rider.Atlas, EKind::Texture});
        }
        else
        {
            const auto& Equipment = Choice.EquipmentItem();
            Request.Selection += TEXT("/") + Equipment.Id;
            Request.Bike = RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike).Id;
            Request.Needs.Add({Equipment.Mesh, EKind::Equipment});
            if (!Equipment.Atlas.IsEmpty()) Request.Needs.Add({Equipment.Atlas, EKind::Texture});
            // Retain the confirmed bike while browsing the reserve rig.
            if (Choice.Rig != ERideRig::Bike)
                Request.Needs.Add({RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike).Mesh, EKind::Equipment, true});
        }
        if (Choice.CardFocus != INDEX_NONE) Request.Needs.Add({Cards, EKind::Texture});
    }
    else
    {
        const auto Cover = Choice.HomeBike();
        Request.Selection = Cover.ModelId;
        Request.Needs.Add({Cover.PreviewPath, EKind::Texture});
    }
    const auto Ticket = Assets->Select(Seat, MoveTemp(Request));
    if (Tickets[Seat] == Ticket) return;
    Tickets[Seat] = Ticket;
    PreviewReady[Seat] = PreviewFailed[Seat] = false;
    PreviewTextures[2*Seat] = PreviewTextures[2*Seat+1] = nullptr;
    // Card focus changes the texture demand, not the scene or the orbit.
    if (LivePreviews[Seat] && (!Room || !LivePreviews[Seat]->MatchesLoadout(
        RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider).Id,
        Choice.Stage == ERidgeSelectionStage::Rider ? FString() : Choice.EquipmentItem().Id, bDualRide)))
        LivePreviews[Seat].Reset();
    Orbits[Seat].bDirty = true;
}

UTexture2D* URidgeViewport::CardSheet(int32 Seat) const
{
    return Assets ? Cast<UTexture2D>(Assets->Get(Tickets[Seat], RideAssets::Cards)) : nullptr;
}

UObject* URidgeViewport::RideMesh(int32 Seat, const FRidgeItem& Item) const
{
    return !FrontEnd && Assets && Seat >= 0 && Seat < SeatCount && Tickets[Seat].World == FRideTravel::WorldId()
        ? Assets->Get(Tickets[Seat], Item.Mesh) : nullptr;
}

void URidgeViewport::PumpAssets()
{
    if (!Assets) return;
    // Let the preassembled proxies draw first. Keep optional imports out of
    // the initial render allocations, then expand only one root at a time.
    // Already prefetched assets are polled immediately, even with a zero limit.
    Assets->Pump(FrontEnd ? 12 : (InitialDraws ? 0 : 1));
    bool Changed = false;
    for (int32 Seat = 0; Seat < (bDualRide ? SeatCount : 1); ++Seat)
    {
        const auto Ticket = Tickets[Seat];
        if (!Ticket.Generation || Ticket.World != FRideTravel::WorldId()) continue;
        const auto& Choice = Selections[Seat];
        if (!FrontEnd)
        {
            auto* Bike = FindBike(Seat);
            if (!Bike) continue;
            const bool Held = RideDisplay::Defer(*Bike);
            const auto Rig = Bike->GetBikeState().Rig;
            const auto* Equipment = Rig == ERideRig::Bike ? &RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike)
                : Rig == Choice.Rig ? &Choice.EquipmentItem() : nullptr;
            const FRidgeItem* Items[] = {&RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider), Equipment};
            for (int32 I = 0; I < 2; ++I)
            {
                auto& Last = Applied[Seat][I];
                const auto* Item = Items[I];
                if (!Item) { Last = {}; continue; }
                UObject* Mesh = Held ? nullptr : RideMesh(Seat, *Item);
                if (Last.Item == Item && Last.Mesh.Get() == Mesh) continue;
                if (RideDisplay::Apply(*Bike, *Item, Mesh) && I == 1)
                {
                    FVector2D Size;
                    GetViewportSize(Size);
                    UE_LOG(LogTemp, Display, TEXT("GearView seat=%d step=%llu width=%.0f height=%.0f"),
                        Seat+1, Bike->DisplayStep(), Size.X, Size.Y);
                }
                Last.Item = Item;
                Last.Mesh = Mesh;
            }
            continue;
        }
        if (PreviewFailed[Seat] || PreviewReady[Seat]) continue;
        const bool Room = Page == ERidgeMenuPage::Selection;
        const bool Solo = Room && Choice.Stage == ERidgeSelectionStage::Rider;
        const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider);
        const auto Atlas = Room ? Choice.CurrentChoice().PreviewPath : Choice.HomeBike().PreviewPath;
        auto& Texture = PreviewTextures[Seat*2 + (Solo ? 0 : 1)];
        if (!Atlas.IsEmpty() && !Texture)
        {
            Texture = Cast<UTexture2D>(Assets->Get(Ticket, Atlas));
            Changed |= Texture != nullptr;
        }
        const auto Status = Assets->Status(Ticket);
        if (Status == RideAssets::EStatus::Pending || Status == RideAssets::EStatus::Expired) continue;
        bool Ok = Status == RideAssets::EStatus::Ready;
        if (Ok && Room && !LivePreviews[Seat])
        {
            auto Preview = MakeShared<FRidgeModelPreview>();
            Ok = Preview->SetLoadout(Rider.Id, Solo ? FString() : Choice.EquipmentItem().Id, bDualRide);
            if (Ok)
            {
                LivePreviews[Seat] = MoveTemp(Preview);
                Orbits[Seat].bDirty = true;
            }
        }
        PreviewFailed[Seat] = !Ok;
        PreviewReady[Seat] = Ok;
        Changed = true;
        UE_LOG(LogTemp, Display, TEXT("GearPreview world=%llu seat=%d gen=%llu ready=%d room=%d"),
            Ticket.World, Seat+1, Ticket.Generation, int32(Ok), int32(Room));
    }
    if (Changed) RefreshFrontEnd();
}

void URidgeViewport::RotatePreview(int32 Seat, double YawDelta, double PitchDelta)
{
    if (FrontEnd && IsSeatConnected(Seat))
    {
        FPreviewOrbit& Orbit = Orbits[Seat];
        Orbit.Yaw = FMath::UnwindDegrees(Orbit.Yaw + YawDelta);
        Orbit.Pitch = FMath::Clamp(Orbit.Pitch + static_cast<float>(PitchDelta), -4.f, 68.f);
        Orbit.bDirty = true;
        FrontEnd->UpdatePreviewBrushes();
    }
}

void URidgeViewport::ZoomPreview(int32 Seat, float Steps)
{
    if (FrontEnd && Page == ERidgeMenuPage::Selection && IsSeatConnected(Seat))
    {
        FPreviewOrbit& Orbit = Orbits[Seat];
        Orbit.Zoom = FMath::Clamp(Orbit.Zoom * FMath::Pow(1.17f, Steps), .76f, 2.15f);
        Orbit.bDirty = true;
    }
}

void URidgeViewport::ShowPage(ERidgeMenuPage NewPage)
{
    Page = NewPage;
    FocusOption = 0;
    StartError = FText::GetEmpty();
    if (Page == ERidgeMenuPage::Selection)
    {
        for (int32 Seat = 0; Seat < SeatCount; ++Seat)
        {
            Selections[Seat].CardFocus = INDEX_NONE;
            Selections[Seat].Stage = ERidgeSelectionStage::Rider;
            Selections[Seat].Rig = ERideRig::Bike;
            Orbits[Seat] = FPreviewOrbit();
        }
    }
    else
    {
        DropPreview(1);
    }
    UpdatePreview(0);
    if (bDualRide && Page == ERidgeMenuPage::Selection)
    {
        UpdatePreview(1);
    }
    RefreshFrontEnd();
}

void URidgeViewport::ChoosePlayers(bool bDual)
{
    bDualRide = bDual;
    if (!bDual)
    {
        Seats.ReleaseSecond();
    }
    ShowPage(ERidgeMenuPage::Mode);
}

void URidgeViewport::MenuSelect()
{
    switch (Page)
    {
    case ERidgeMenuPage::Title: ShowPage(ERidgeMenuPage::Players); break;
    case ERidgeMenuPage::Players: ChoosePlayers(FocusOption == 1); break;
    case ERidgeMenuPage::Mode:
        if (FocusOption == 0)
        {
            ShowPage(ERidgeMenuPage::Selection);
        }
        break;
    case ERidgeMenuPage::Selection: break;
    }
}

void URidgeViewport::MenuBack()
{
    switch (Page)
    {
    case ERidgeMenuPage::Title: break;
    case ERidgeMenuPage::Players: ShowPage(ERidgeMenuPage::Title); break;
    case ERidgeMenuPage::Mode: ShowPage(ERidgeMenuPage::Players); break;
    case ERidgeMenuPage::Selection: ShowPage(ERidgeMenuPage::Mode); break;
    }
}

void URidgeViewport::SelectRig(int32 Seat, ERideRig Rig)
{
    if (Page != ERidgeMenuPage::Selection || !IsSeatConnected(Seat) || (Seat == 1 && !bDualRide)
        || Selections[Seat].Stage != ERidgeSelectionStage::Snow || Rig == ERideRig::Bike)
    {
        return;
    }
    Selections[Seat].Rig = Selections[Seat].SnowRig = Rig;
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::ToggleCards(int32 Seat)
{
    auto& Choice = Selections[Seat];
    if (Choice.Stage == ERidgeSelectionStage::Ready || !IsSeatConnected(Seat)) return;
    Choice.CardFocus = Choice.CardFocus == INDEX_NONE ? Choice.Index() : INDEX_NONE;
    Orbits[Seat].ZoomAxis = 0;
    Orbits[Seat].Stick = FVector2D::ZeroVector;
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::AcceptCard(int32 Seat)
{
    auto& Choice = Selections[Seat];
    if (Choice.CardFocus == INDEX_NONE || !IsSeatConnected(Seat)) return;
    Choice.SetIndex(Choice.CardFocus);
    Choice.CardFocus = INDEX_NONE;
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::MenuAdjust(int32 Seat, int32 Direction)
{
    if (Page != ERidgeMenuPage::Selection || !IsSeatConnected(Seat) || (Seat == 1 && !bDualRide))
    {
        return;
    }
    FRidgeSelection& Selection = Selections[Seat];
    if (Selection.Stage == ERidgeSelectionStage::Ready)
    {
        return;
    }
    const int32 Step = Direction > 0 ? 1 : -1;
    const int32 Count = Selection.Count();
    if (Selection.CardFocus != INDEX_NONE)
    {
        Selection.CardFocus = (Selection.CardFocus + Step + Count) % Count;
        return;
    }
    Selection.SetIndex((Selection.Index() + Step + Count) % Count);
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::AdvanceSelection(int32 Seat)
{
    if (Page != ERidgeMenuPage::Selection || !IsSeatConnected(Seat) || (Seat == 1 && !bDualRide))
    {
        return;
    }
    auto& Selection = Selections[Seat];
    if (Selection.Stage == ERidgeSelectionStage::Ready)
    {
        StartRide();
        return;
    }
    if (Selection.Stage == ERidgeSelectionStage::Rider)
    {
        if (RidgeCatalog::At(ERidgeKind::Rider, Selection.Rider).bDisplayOnly) return;
        Selection.Stage = ERidgeSelectionStage::Bike;
    }
    else if (Selection.EquipmentItem().bDisplayOnly)
    {
        return;
    }
    else if (Selection.Stage == ERidgeSelectionStage::Bike && FRidgeSelection::HasSnowEquipment())
    {
        Selection.Stage = ERidgeSelectionStage::Snow;
        Selection.Rig = Selection.SnowRig;
    }
    else
    {
        Selection.Stage = ERidgeSelectionStage::Ready;
        if (CanStartRide())
        {
            StartRide();
            return;
        }
    }
    if (Selection.Stage != ERidgeSelectionStage::Ready)
    {
        Orbits[Seat] = FPreviewOrbit();
    }
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::RetreatSelection(int32 Seat)
{
    auto& Selection = Selections[Seat];
    switch (Selection.Stage)
    {
    case ERidgeSelectionStage::Ready:
        Selection.Stage = Selection.Rig == ERideRig::Bike ? ERidgeSelectionStage::Bike : ERidgeSelectionStage::Snow;
        break;
    case ERidgeSelectionStage::Snow:
        Selection.Rig = ERideRig::Bike;
        Selection.Stage = ERidgeSelectionStage::Bike;
        break;
    case ERidgeSelectionStage::Bike: Selection.Stage = ERidgeSelectionStage::Rider; break;
    case ERidgeSelectionStage::Rider:
        if (Seat == 0)
        {
            MenuBack();
        }
        return;
    }
    StartError = FText::GetEmpty();
    Orbits[Seat] = FPreviewOrbit();
    UpdatePreview(Seat);
    RefreshFrontEnd();
}

void URidgeViewport::QuickStart()
{
    const auto& Launch=FRidgeLaunch::Get();
    bDualRide=Launch.Quick==2;
    for (int32 Seat=0; Seat<Launch.Quick; ++Seat)
    {
        auto& Choice = Selections[Seat];
        Choice.ResetToDefaults();
        // Launch already checked the requested IDs, their categories and ride capabilities.
        if (!Launch.Rider[Seat].IsEmpty())
            Choice.Rider = RidgeCatalog::Index(*RidgeCatalog::Find(Launch.Rider[Seat]));
        if (!Launch.Vehicle[Seat].IsEmpty())
        {
            const auto& Item = *RidgeCatalog::Find(Launch.Vehicle[Seat]);
            Choice.Rig = Item.Kind == ERidgeKind::Bike ? ERideRig::Bike :
                Item.Kind == ERidgeKind::Board ? ERideRig::Board : ERideRig::Skis;
            Choice.Stage = Choice.Rig == ERideRig::Bike ? ERidgeSelectionStage::Bike : ERidgeSelectionStage::Snow;
            Choice.SetIndex(RidgeCatalog::Index(Item));
        }
        Choice.Stage = ERidgeSelectionStage::Ready;
    }
    ClaimKeyboard();
    StartRide(true);
}

void URidgeViewport::ResumeRide()
{
    bDualRide=FRidgeLaunch::Get().Quick==2;
    if (!bDualRide) Seats.ReleaseSecond();
    if (!Seats.HasKeyboard() && !Seats.Pad(0).IsValid()) ClaimKeyboard();
    StartRide(true);
    if (Travel.State()==ERideTravel::Starting)
        Travel.Recover(TEXT("Cannot initialize local riders"));
}

void URidgeViewport::StartRide(bool Quick)
{
    if (!Quick && !CanStartRide())
    {
        return;
    }
    UGameInstance* Instance = GetGameInstance();
    ARidgeGameMode* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!Instance || !Mode)
    {
        return;
    }
    if (FRidgeLaunch::Get().MenuOnly)
    {
        auto Target=Travel.Home;
        Target.Players=bDualRide ? 2 : 1;
        Travel.Load(Target);
        return;
    }
    if (bDualRide && Instance->GetLocalPlayers().Num() == 1)
    {
        FString Error;
        if (!Instance->CreateLocalPlayer(-1, Error, true))
        {
            if (Travel.State()==ERideTravel::Starting) Travel.Recover(Error);
            else if (Quick) FPlatformMisc::RequestExitWithStatus(false,4);
            StartError = FText::FromString(TEXT("第二位玩家加入失败，请重试。"));
            UE_LOG(LogTemp, Warning, TEXT("Ridge menu could not start rider 2: %s"), *Error);
            RefreshFrontEnd();
            return;
        }
    }
    // Validate the whole grid before applying any seat's profile. Detailed display
    // meshes never determine the active rig, the start clock or a swap step.
    for (int32 Seat = 0; Seat < (bDualRide ? 2 : 1); ++Seat)
    {
        const auto& Choice = Selections[Seat];
        const auto* Bike = FindBike(Seat);
        const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider);
        const auto& Cycle = RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike);
        if (!Bike || !RideDisplay::HasProxy(*Bike) || Rider.bDisplayOnly || Cycle.bDisplayOnly ||
            Choice.EquipmentItem().bDisplayOnly)
        {
            const FString Error = FString::Printf(TEXT("Required loadout proxy or capability missing for seat %d"), Seat+1);
            UE_LOG(LogTemp, Error, TEXT("%s"), *Error);
            if (Travel.State() == ERideTravel::Starting) Travel.Recover(Error);
            else if (Quick) FPlatformMisc::RequestExitWithStatus(false, 4);
            StartError = FText::FromString(TEXT("缺少骑行所需的装备或动作，无法出发。"));
            RefreshFrontEnd();
            return;
        }
    }
    const bool Partition = FRideWorld::Get().Partition.IsValid();
    if (!Assets || Assets->Epoch() != FRideTravel::WorldId() || (FrontEnd && Partition))
        BeginAssets(FRideTravel::WorldId(), Partition);
    for (int32 Seat = 0; Seat < (bDualRide ? 2 : 1); ++Seat)
    {
        if (ARidgeBike* Bike = FindBike(Seat))
        {
            const auto& Selection = Selections[Seat];
            const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Selection.Rider);
            const auto& Cycle = RidgeCatalog::At(ERidgeKind::Bike, Selection.Bike);
            const auto& Equipment = Selection.EquipmentItem();
            Tickets[Seat] = Assets->Ride(Seat, Rider, Cycle, Selection.Rig == ERideRig::Bike ? nullptr : &Equipment,
                true, Bike->GetActorLocation(), {});
            Bike->GetSimulation().SetRiderProfile(Rider.CoastRate, Rider.bSpecial);
            Bike->SetCombatModifiers(Rider.Attack, Rider.Defense);
            Bike->SetLoadoutNames(Rider.Name, Cycle.Name,
                Selection.Rig == ERideRig::Bike ? FString() : Equipment.Name, Selection.Rig);
            UE_LOG(LogTemp, Display, TEXT("RidgeLoadout seat=%d rider=%s bike=%s equipment=%s coast=%g special=%d attack=%d defense=%d"),
                Seat + 1, *Rider.Id, *Cycle.Id, *Equipment.Id, Rider.CoastRate, int32(Rider.bSpecial), Rider.Attack, Rider.Defense);
            UE_LOG(LogTemp, Display, TEXT("RidgeLoadoutNames seat=%d rider=\"%s\" bike=\"%s\" equipment=\"%s\""),
                Seat + 1, *Rider.Name, *Cycle.Name, *Equipment.Name);
        }
        else if (Travel.State()==ERideTravel::Starting)
        {
            Travel.Recover(TEXT("Missing local rider"));
            return;
        }
        if (const ULocalPlayer* Player = Instance->GetLocalPlayers()[Seat])
        {
            if (APlayerController* Controller = Player->GetPlayerController(GetWorld()))
            {
                Controller->SetShowMouseCursor(false);
            }
        }
    }
    InitialDraws = FApp::CanEverRender() ? 3 : 0;
    Assets->Pump(0);
    CloseFrontEnd();
    SetMouseCaptureMode(EMouseCaptureMode::CapturePermanently_IncludingInitialMouseDown);
    LayoutPlayers();
    FSlateApplication::Get().SetAllUserFocusToGameViewport();
    if (FRidgeLaunch::Get().LabTools()) Mode->LabKey(EKeys::R);
    else Mode->BeginRidePrototype();
}

bool URidgeViewport::HandleMenuKey(const FInputKeyEventArgs& Args)
{
    if (Args.Event != IE_Pressed)
    {
        return true;
    }
    const FKey& Key = Args.Key;
    const bool bConfirm = Key == EKeys::Enter || Key == EKeys::SpaceBar || Key == EKeys::Gamepad_FaceButton_Bottom;
    const bool bBack = Key == EKeys::Escape || Key == EKeys::Gamepad_FaceButton_Right;
    const bool bUp = Key == EKeys::Up || Key == EKeys::W || Key == EKeys::Gamepad_DPad_Up || Key == EKeys::Gamepad_LeftStick_Up;
    const bool bDown = Key == EKeys::Down || Key == EKeys::S || Key == EKeys::Gamepad_DPad_Down || Key == EKeys::Gamepad_LeftStick_Down;
    const bool bLeft = Key == EKeys::Left || Key == EKeys::A || Key == EKeys::Gamepad_DPad_Left || Key == EKeys::Gamepad_LeftStick_Left;
    const bool bRight = Key == EKeys::Right || Key == EKeys::D || Key == EKeys::Gamepad_DPad_Right || Key == EKeys::Gamepad_LeftStick_Right;

    if (Key == EKeys::Gamepad_Special_Right)
    {
        JoinPad(Args.InputDevice);
        return true;
    }
    if (!Key.IsGamepadKey() && (Key == EKeys::P || ((bConfirm || bUp || bDown || bLeft || bRight) && !Seats.PadConnected(0))))
    {
        ClaimKeyboard();
    }
    int32 Seat = Key.IsGamepadKey() ? Seats.FindPad(Args.InputDevice) : (Seats.HasKeyboard() ? 0 : INDEX_NONE);
    if (Seat == INDEX_NONE && bConfirm && Key.IsGamepadKey() && !IsSeatConnected(0))
    {
        JoinPad(Args.InputDevice);
        Seat = Seats.FindPad(Args.InputDevice);
    }
    if (Seat == INDEX_NONE || !IsSeatConnected(Seat))
    {
        return true;
    }
    if (Page != ERidgeMenuPage::Selection)
    {
        if (Seat == 0)
        {
            if (bConfirm)
            {
                MenuSelect();
            }
            else if (bBack)
            {
                MenuBack();
            }
            else if (Page != ERidgeMenuPage::Title && (bUp || bDown || bLeft || bRight))
            {
                FocusOption = (bDown || bRight) ? 1 : 0;
                RefreshFrontEnd();
            }
        }
        return true;
    }
    if (Seat == 1 && !bDualRide)
    {
        return true;
    }
    const bool Cards = Key == EKeys::Gamepad_FaceButton_Left || Key == EKeys::X || Key == EKeys::Tab;
    const bool Previous = bLeft || Key == EKeys::Gamepad_LeftTrigger;
    const bool Next = bRight || Key == EKeys::Gamepad_RightTrigger;
    if (Cards)
    {
        ToggleCards(Seat);
        return true;
    }
    if (Selections[Seat].CardFocus != INDEX_NONE)
    {
        if (bBack) ToggleCards(Seat);
        else if (bConfirm) AcceptCard(Seat);
        else if (Previous || Key == EKeys::Gamepad_LeftShoulder) MenuAdjust(Seat, -1);
        else if (Next || Key == EKeys::Gamepad_RightShoulder) MenuAdjust(Seat, 1);
        return true;
    }
    // In the 3D view the left stick controls only the camera distance.
    if (Key == EKeys::Gamepad_LeftStick_Up || Key == EKeys::Gamepad_LeftStick_Down
        || Key == EKeys::Gamepad_LeftStick_Left || Key == EKeys::Gamepad_LeftStick_Right)
    {
        return true;
    }
    if (bBack)
    {
        RetreatSelection(Seat);
    }
    else if (bUp || bDown)
    {
        SelectRig(Seat, Selections[Seat].Rig == ERideRig::Board ? ERideRig::Skis : ERideRig::Board);
    }
    else if (Previous || Next)
    {
        MenuAdjust(Seat, Next ? 1 : -1);
    }
    else if (Key == EKeys::Q || Key == EKeys::E || Key == EKeys::Gamepad_LeftShoulder || Key == EKeys::Gamepad_RightShoulder)
    {
        RotatePreview(Seat, (Key == EKeys::Q || Key == EKeys::Gamepad_LeftShoulder) ? -18.0 : 18.0);
    }
    else if (Key == EKeys::PageUp || Key == EKeys::PageDown)
    {
        RotatePreview(Seat, 0.0, Key == EKeys::PageUp ? 14.0 : -14.0);
    }
    else if (Key == EKeys::Add || Key == EKeys::Subtract || Key == EKeys::Equals || Key == EKeys::Hyphen)
    {
        const bool bZoomIn = Key == EKeys::Add || Key == EKeys::Equals;
        ZoomPreview(Seat, bZoomIn ? 1.f : -1.f);
    }
    else if (Key == EKeys::Gamepad_RightThumbstick || Key == EKeys::Home)
    {
        Orbits[Seat] = FPreviewOrbit();
        FrontEnd->UpdatePreviewBrushes();
    }
    else if (bConfirm)
    {
        AdvanceSelection(Seat);
    }
    return true;
}

FString URidgeViewport::DescribeSeat(int32 Seat) const
{
    if (Seat == 0 && Seats.HasKeyboard())
    {
        return TEXT("KEYBOARD  W pedal  SHIFT stand  T tuck  S brake  SPACE jump");
    }
    if (Seat >= 0 && Seat < SeatCount && Seats.Pad(Seat).IsValid())
    {
        return Seats.PadConnected(Seat)
            ? TEXT("GAMEPAD  RT pedal   A stand   Y tuck   LT brake   LB jump")
            : TEXT("GAMEPAD DISCONNECTED  Reconnect or press Menu/Options on another pad");
    }
    return TEXT("W to ride with keyboard  |  Menu/Options to join with a pad");
}
