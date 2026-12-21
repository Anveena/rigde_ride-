#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/PlayerController.h"
#include "GenericPlatform/InputDeviceRegistry.h"
#include "InputKeyEventArgs.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "Player/Input/RidgeViewport.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSnowCatalogTest, "RidgeSnow.Selection.Catalog",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeSnowCatalogTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Internal snow catalog is installed"), FRidgeSelection::HasSnowEquipment()))
    {
        return false;
    }
    FRidgeSelection Item;
    for (ERideRig Type : {ERideRig::Board, ERideRig::Skis})
    {
        Item.Rig = Type;
        const bool bBoard = Type == ERideRig::Board;
        const int32 Count = bBoard ? 14 : 13;
        const FString Root = bBoard ? TEXT("/Game/RidgeRide/Vehicles/Snowboards") : TEXT("/Game/RidgeRide/Vehicles/Skis");
        const FString First = Item.EquipmentChoice().ModelId;
        for (int32 Index = 1; Index <= Count; ++Index)
        {
            const FRidgeChoice Choice = Item.EquipmentChoice();
            TestTrue(TEXT("Snow gear has a rating"), Choice.Stats.Score > 0 && Choice.Stats.Score < 100);
            const FString Id = FString::Printf(TEXT("%s%02d"), bBoard ? TEXT("Snowboard") : TEXT("Ski"), Index);
            TestEqual(TEXT("Catalog order"), Choice.ModelId, Id);
            const FString Path = Root / Id / (TEXT("SM_") + Id + TEXT(".SM_") + Id);
            const UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
            if (TestNotNull(*Id, Mesh))
            {
                const float Length = Mesh->GetBoundingBox().GetSize().Y;
                TestTrue(*Id, Choice.Rating.Contains(FString::Printf(TEXT("%g cm"), FMath::RoundToInt(Length * 10) * .1)));
            }
            Item.AdjustSnow(1);
        }
        TestEqual(TEXT("Cycle wraps"), Item.EquipmentChoice().ModelId, First);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSnowLocalTest, "RidgeSnow.Selection.Local",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeSnowLocalTest::RunTest(const FString& Parameters)
{
    URidgeViewport* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestTrue(TEXT("Fresh standalone game with snow assets"), View && View->IsFrontEndActive()
        && View->GetMenuPage() == ERidgeMenuPage::Title && FRidgeSelection::HasSnowEquipment()))
    {
        return false;
    }
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const FInputDeviceId One = Mapper.AllocateNewInputDeviceId();
    const FInputDeviceId Two = Mapper.AllocateNewInputDeviceId();
    for (const auto Device : {One, Two})
    {
        Mapper.Internal_MapInputDeviceToUser(Device, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    }
    FInputDeviceRegistry::SetSimulatedDescriptor(One, {One, TEXT("GameInput"), TEXT("XboxOne")});
    FInputDeviceRegistry::SetSimulatedDescriptor(Two, {Two, TEXT("GameInput"), TEXT("DualSense")});
    auto PressKey = [View](FInputDeviceId Device, const FKey& Key)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Device, Key, IE_Pressed, FPlatformTime::Cycles64()));
    };
    const FKey Confirm = EKeys::Gamepad_FaceButton_Bottom;
    PressKey(One, Confirm);
    PressKey(One, EKeys::Gamepad_DPad_Down);
    PressKey(One, Confirm);
    PressKey(One, Confirm);
    PressKey(Two, EKeys::Gamepad_Special_Right);
    PressKey(Two, EKeys::Gamepad_RightTrigger);
    TestEqual(TEXT("RT next rider"), View->GetSelection(1).Rider, 1);
    PressKey(Two, EKeys::Gamepad_FaceButton_Left);
    PressKey(Two, EKeys::Gamepad_LeftStick_Left);
    TestEqual(TEXT("Stick on cards"), View->GetSelection(1).CardFocus, 0);
    PressKey(Two, EKeys::Gamepad_FaceButton_Right);
    TestEqual(TEXT("Back keeps rider"), View->GetSelection(1).Rider, 1);
    PressKey(One, Confirm);
    PressKey(Two, Confirm);
    TestTrue(TEXT("Bike stage"), View->GetSelection(0).Stage == ERidgeSelectionStage::Bike);
    PressKey(One, EKeys::Gamepad_DPad_Right);
    PressKey(One, Confirm);
    PressKey(Two, Confirm);
    TestTrue(TEXT("Snow follows bike"), View->GetSelection(0).Stage == ERidgeSelectionStage::Snow);
    PressKey(Two, EKeys::Gamepad_DPad_Up);
    PressKey(One, EKeys::Gamepad_LeftTrigger);
    PressKey(Two, EKeys::Gamepad_FaceButton_Left);
    PressKey(Two, EKeys::Gamepad_RightShoulder);
    TestEqual(TEXT("Cards only on P2"),View->GetSelection(0).CardFocus,INDEX_NONE);
    PressKey(Two, Confirm);
    PressKey(One, EKeys::Gamepad_DPad_Up);
    PressKey(One, EKeys::Gamepad_DPad_Down);
    TestEqual(TEXT("Board remembered"), View->GetSelection(0).EquipmentChoice().ModelId, FString(TEXT("Snowboard14")));
    TestEqual(TEXT("Independent skis"), View->GetSelection(1).EquipmentChoice().ModelId, FString(TEXT("Ski02")));
    auto Dolly = [View, Two](float Value)
    {
        View->InputAxis(FInputKeyEventArgs(nullptr, Two, EKeys::Gamepad_LeftY, Value, 0.f, 1, FPlatformTime::Cycles64()));
    };
    PressKey(Two, EKeys::Gamepad_LeftStick_Up);
    PressKey(Two, EKeys::Gamepad_LeftStick_Left);
    Dolly(.85f);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestNotNull(TEXT("Board preview"), View->GetLivePreview(0, false));
        TestNotNull(TEXT("Ski preview"), View->GetLivePreview(1, false));
        Dolly(0.f);
        TestTrue(TEXT("Dolly moves only P2"), View->GetPreviewZoom(1) > 1.f && View->GetPreviewZoom(0) == 1.f);
        TestEqual(TEXT("Dolly keeps skis and model"), View->GetSelection(1).EquipmentChoice().ModelId, FString(TEXT("Ski02")));
        PressKey(Two, EKeys::Gamepad_RightThumbstick);
    }), .25f));
    auto Capture = [](const TCHAR* Name)
    {
        if (FParse::Param(FCommandLine::Get(), TEXT("SnowScreenshots")))
        {
            FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / TEXT("Reports/Assets/SnowCatalog") / Name, true, false);
        }
    };
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([View, Capture, this]
    {
        for (int32 Seat = 0; Seat < 2; ++Seat)
        {
            UTextureRenderTarget2D* Target = View->GetLivePreview(Seat, false);
            TArray<FLinearColor> Pixels;
            if (TestTrue(TEXT("Read preview"), Target && UKismetRenderingLibrary::ReadRenderTargetRaw(Target, Target, Pixels, false)))
            {
                int32 Visible = 0;
                for (const FLinearColor& Pixel : Pixels)
                {
                    Visible += Pixel.A < .5f && Pixel.GetLuminance() > .16f;
                }
                TestTrue(*FString::Printf(TEXT("Visible geometry for player %d"), Seat + 1), Visible > Pixels.Num() / 1500);
            }
        }
        Capture(TEXT("dual.png"));
    }), 2.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        PressKey(Two, EKeys::Gamepad_FaceButton_Left);
        PressKey(Two, EKeys::Gamepad_LeftShoulder);
        TestEqual(TEXT("L1 selects the preceding ski card"), View->GetSelection(1).CardFocus, 0);
        TestEqual(TEXT("Live snowboard on P1"), View->GetSelection(0).CardFocus, INDEX_NONE);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("cards.png")); }), .3f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        PressKey(Two, EKeys::Gamepad_FaceButton_Right);
        TestEqual(TEXT("Cancel keeps ski"), View->GetSelection(1).SkisIndex, 1);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        PressKey(Two, Confirm);
        TestTrue(TEXT("Second seat waits for first"), View->GetSelection(1).Stage == ERidgeSelectionStage::Ready);
        PressKey(Two, EKeys::Gamepad_FaceButton_Right);
        TestTrue(TEXT("Revise skis"), View->GetSelection(1).Stage == ERidgeSelectionStage::Snow);
        PressKey(Two, Confirm);
    }), .5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("ready.png")); }), .6f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        FInputDeviceRegistry::ClearSimulatedDescriptor(One);
        FInputDeviceRegistry::ClearSimulatedDescriptor(Two);
        PressKey(One, Confirm);
        TestFalse(TEXT("Menu closed"), View->IsFrontEndActive());
        const auto& Players = View->GetGameInstance()->GetLocalPlayers();
        if (TestEqual(TEXT("Split screen"), Players.Num(), 2))
        {
            for (int32 Seat = 0; Seat < 2; ++Seat)
            {
                const APlayerController* PC = Players[Seat]->GetPlayerController(View->GetWorld());
                const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
                if (TestNotNull(TEXT("Player pawn"), Bike))
                {
                    TestTrue(TEXT("Starting rig"), Bike->GetBikeState().Rig == ERideRig::Bike);
                    TestEqual(TEXT("Chosen model"), Bike->GetSelectedBikeName(), GetBikeChoice(Seat ? 0 : 1).Name);
                }
            }
        }
    }), .5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("start.png")); }), .7f));
    for (int32 Swap = 0; Swap < 2; ++Swap)
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
        {
            PressKey(One, EKeys::Gamepad_DPad_Up);
            PressKey(Two, EKeys::Gamepad_DPad_Up);
        }), .4f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            const auto& Players = View->GetGameInstance()->GetLocalPlayers();
            for (int32 Seat = 0; Seat < 2 && Players.IsValidIndex(Seat); ++Seat)
            {
                const auto* PC = Players[Seat]->GetPlayerController(View->GetWorld());
                const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
                if (TestNotNull(TEXT("Rider after swap"), Bike))
                {
                    const auto& Choice = View->GetSelection(Seat);
                    TestTrue(TEXT("Only selected rigs"), Bike->GetBikeState().Rig == (Swap ? ERideRig::Bike : Choice.Rig));
                    TestEqual(TEXT("Active model"), Bike->GetActiveEquipmentName(),
                        Swap ? GetBikeChoice(Choice.Bike).Name : Choice.EquipmentChoice().Name);
                }
            }
            if (!Swap) Capture(TEXT("swap.png"));
        }), .3f));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSoloSkiSelection, "RidgeLoadout.Solo.Skis",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeSoloSkiSelection::RunTest(const FString& Parameters)
{
    URidgeViewport* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestTrue(TEXT("Fresh standalone game with snow gear"), View && View->IsFrontEndActive()
        && View->GetMenuPage() == ERidgeMenuPage::Title && FRidgeSelection::HasSnowEquipment()))
    {
        return false;
    }
    const auto Keyboard = IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
    const auto Press = [View, Keyboard](FKey Key)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Keyboard, Key, IE_Pressed, FPlatformTime::Cycles64()));
    };
    for (int32 I = 0; I < 3; ++I) Press(EKeys::Enter);
    TestTrue(TEXT("Rider first"), View->GetSelection(0).Stage == ERidgeSelectionStage::Rider);
    TestNull(TEXT("No bike on rider screen"), View->GetLivePreview(0, false));
    Press(EKeys::Enter);
    TestEqual(TEXT("First bike score"), View->GetSelection(0).EquipmentChoice().Stats.Score, 83);
    Press(EKeys::Enter);
    TestEqual(TEXT("Default snowboard score"), View->GetSelection(0).EquipmentChoice().Stats.Score, 85);
    Press(EKeys::Down);
    for (int32 I = 0; I < 3; ++I) Press(EKeys::Right);
    const FRidgeChoice Skis = View->GetSelection(0).EquipmentChoice();
    TestEqual(TEXT("Selected ski score"), Skis.Stats.Score, 73);
    TestEqual(TEXT("Selected ski rank"), FString(Skis.Stats.Grade()), FString(TEXT("A")));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([View,this]
    {
        TestNotNull(TEXT("Selected skis visible"), View->GetLivePreview(0, false));
        if (FParse::Param(FCommandLine::Get(), TEXT("SnowScreenshots")))
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory() / TEXT("RidgeRide-SelectSkis.png"), true, false);
    }), 1.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        Press(EKeys::Enter);
        TestFalse(TEXT("Final confirm starts race"), View->IsFrontEndActive());
        const auto* Bike = Cast<ARidgeBike>(View->GetWorld()->GetFirstPlayerController()->GetPawn());
        if (TestNotNull(TEXT("Rider at start"), Bike))
        {
            TestTrue(TEXT("Solo starts on bike"), Bike->GetBikeState().Rig == ERideRig::Bike);
            Press(EKeys::V);
        }
    }), .3f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto* Bike = Cast<ARidgeBike>(View->GetWorld()->GetFirstPlayerController()->GetPawn());
        if (TestNotNull(TEXT("Rider after swap"), Bike))
        {
            TestTrue(TEXT("Keyboard swaps to skis"), Bike->GetBikeState().Rig == ERideRig::Skis);
            TestEqual(TEXT("Keeps chosen skis"), Bike->GetActiveEquipmentName(), Skis.Name);
        }
    }), .4f));
    return true;
}
#endif
