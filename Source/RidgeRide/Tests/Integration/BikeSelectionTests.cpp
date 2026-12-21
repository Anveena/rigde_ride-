#if WITH_DEV_AUTOMATION_TESTS
#include "PreviewFixture.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Misc/AutomationTest.h"
#include "Player/Input/RidgeViewport.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

namespace
{
    bool HasBikeImage(URidgeViewport* View, int32 Seat)
    {
        auto* Target = View->GetLivePreview(Seat, false);
        TArray<FLinearColor> Pixels;
        if (!Target || !UKismetRenderingLibrary::ReadRenderTargetRaw(Target, Target, Pixels, false))
        {
            return false;
        }
        int32 Visible = 0;
        for (const FLinearColor& Pixel : Pixels)
        {
            Visible += Pixel.A < .5f && Pixel.GetLuminance() > .16f;
        }
        return Visible > Pixels.Num() / 1500;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBikeSelectionCatalogTest, "RidgeBikes.Selection.Catalog",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FBikeSelectionCatalogTest::RunTest(const FString& Parameters)
{
    const FRidgeRating Standard = GetRidgeChoice(true, 0).Stats;
    const FRidgeRating Special = GetRidgeChoice(true, 1).Stats;
    TestEqual(TEXT("Standard rider"), Standard.Score, 82);
    TestEqual(TEXT("Promoter"), Special.Score, 100);
    for (const auto& Pair : TArray<TPair<int32, FColor>>{
        {100, FColor(255, 128, 0)}, {80, FColor(163, 53, 238)}, {68, FColor(0, 112, 221)},
        {56, FColor(30, 255, 0)}, {55, FColor::White}})
    {
        TestEqual(TEXT("Rank color"), FRidgeRating{Pair.Key}.Color().ToFColorSRGB(), Pair.Value);
    }
    FRidgeSelection Item;
    TestEqual(TEXT("All reviewed models"), Item.BikeCount(), 40);
    for (int32 Index = 1; Index <= 40; ++Index)
    {
        const FString Id = FString::Printf(TEXT("Bike%02d"), Index);
        const FRidgeChoice Choice = Item.EquipmentChoice();
        TestEqual(TEXT("Only complete bikes have scores"), Choice.Stats.Score > 0, Index != 14);
        TestEqual(TEXT("Order"), Choice.ModelId, Id);
        TestEqual(TEXT("Frameset is display-only"), Choice.bDisplayOnly, Index == 14);
        TestTrue(TEXT("Home always has an atlas"), !Item.HomeBike().PreviewPath.IsEmpty());
        const FString Path = TEXT("/Game/RidgeRide/Vehicles/Bikes/") + Id + TEXT("/") + Id + TEXT(".") + Id;
        TestNotNull(Id, LoadObject<UStaticMesh>(nullptr, *Path));
        Item.AdjustBike(1);
    }
    TestEqual(TEXT("Forward wrap"), Item.Bike, 0);
    Item.AdjustBike(-1);
    TestEqual(TEXT("Backward wrap"), Item.Bike, 39);
    Item.AdjustBike(1);
    TestEqual(TEXT("One step wraps"), Item.Bike, 0);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBikeSelectionLocalTest, "RidgeBikes.Selection.Local",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FBikeSelectionLocalTest::RunTest(const FString& Parameters)
{
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestTrue(TEXT("Fresh launch"), View && View->IsFrontEndActive() && View->GetMenuPage() == ERidgeMenuPage::Title))
    {
        return false;
    }
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const FInputDeviceId Keyboard = Mapper.GetDefaultInputDevice();
    const FInputDeviceId Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    auto Press = [View](FInputDeviceId Device, const FKey& Key)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Device, Key, IE_Pressed, FPlatformTime::Cycles64()));
    };
    auto Capture = [](const TCHAR* Name)
    {
        if (FParse::Param(FCommandLine::Get(), TEXT("BikeScreenshots")))
        {
            const FString Dir = FPaths::ProjectSavedDir() / TEXT("Reports/Assets/BikeSelection");
            IFileManager::Get().MakeDirectory(*Dir, true);
            FScreenshotRequest::RequestScreenshot(Dir / Name, true, false);
        }
    };
    const FKey Confirm = EKeys::Gamepad_FaceButton_Bottom;
    for (int32 Step = 0; Step < 4; ++Step)
    {
        Press(Keyboard, EKeys::Enter);
    }
    Press(Keyboard, EKeys::Right);
    Press(Keyboard, EKeys::Right);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestEqual(TEXT("Single player chose Commencal"), View->GetSelection(0).Bike, 2);
        TestTrue(TEXT("Single player mesh visible"), HasBikeImage(View, 0));
        Capture(TEXT("Single.png"));
    }), 1.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        View->RotatePreview(0, 34, -4);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("Angle.png")); }), .55f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        View->RotatePreview(0, 105, 10);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("Rear.png")); }), .55f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        Press(Keyboard,EKeys::Home);
        Press(Keyboard,EKeys::X);
        Press(Keyboard,EKeys::Right);
        TestEqual(TEXT("Cards move focus only"),View->GetSelection(0).CardFocus,3);
        TestEqual(TEXT("Bike not changed yet"),View->GetSelection(0).Bike,2);
    }), .25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("Cards.png")); }), .45f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        Press(Keyboard, EKeys::Escape);
        TestEqual(TEXT("Cancel preserves bike"),View->GetSelection(0).Bike,2);
        Press(Keyboard, EKeys::Escape);
        Press(Keyboard, EKeys::Escape);
        FPreviewFixture::Complete(*View, 0);
        TestTrue(TEXT("Back to mode with cover bike"), View->GetMenuPage() == ERidgeMenuPage::Mode
            && View->GetPreviewTexture(0, false));
        Press(Keyboard, EKeys::Escape);
        Press(Keyboard, EKeys::Down);
        Press(Keyboard, EKeys::Enter);
        Press(Keyboard, EKeys::Enter);
        Press(Pad, EKeys::Gamepad_Special_Right);
        Press(Keyboard, EKeys::Enter);
        Press(Pad, EKeys::Gamepad_DPad_Right);
        Press(Pad, Confirm);
        Press(Pad, EKeys::Gamepad_DPad_Left);
        TestEqual(TEXT("P1 bike remembered after page change"), View->GetSelection(0).Bike, 2);
        Press(Pad,EKeys::Gamepad_RightTrigger);
        TestEqual(TEXT("RT advances one and wraps"),View->GetSelection(1).Bike,0);
        Press(Pad,EKeys::Gamepad_LeftTrigger);
        TestEqual(TEXT("LT keeps zoom"),View->GetPreviewZoom(1),1.f);
        Press(Keyboard,EKeys::X);
        for (int32 I=0; I<11; ++I) Press(Keyboard, EKeys::Right);
        Press(Keyboard,EKeys::Enter);
        TestTrue(TEXT("Accept card stays on preview"),View->GetSelection(0).Stage==ERidgeSelectionStage::Bike);
        Press(Keyboard,EKeys::Enter);
        TestTrue(TEXT("Frameset cannot ready"), View->GetSelection(0).Bike == 13
            && View->GetSelection(0).Stage == ERidgeSelectionStage::Bike && !View->CanStartRide());
        TestEqual(TEXT("Other seat wrapped to last bike"), View->GetSelection(1).Bike, 39);
    }), .4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("Frameset.png")); }), 1.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        Press(Keyboard,EKeys::X);
        Press(Pad,EKeys::Gamepad_FaceButton_Left);
        for (int32 I=0; I<10; ++I)
        {
            Press(Keyboard,EKeys::Left);
            Press(Pad,EKeys::Gamepad_LeftShoulder);
        }
    }), .4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("DualCards.png")); }), .35f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=,this]
    {
        Press(Keyboard,EKeys::Enter);
        Press(Pad,Confirm);
        TestEqual(TEXT("P1 Session"), View->GetSelection(0).EquipmentChoice().ModelId, FString(TEXT("Bike04")));
        TestEqual(TEXT("P2 Roscoe"), View->GetSelection(1).EquipmentChoice().ModelId, FString(TEXT("Bike30")));
        Press(Pad, EKeys::Gamepad_RightShoulder);
        Press(Keyboard, EKeys::Equals);
        TestTrue(TEXT("Independent cameras"), View->GetPreviewFrame(1) != View->GetPreviewFrame(0)
            && View->GetPreviewZoom(0) > View->GetPreviewZoom(1));
        Press(Keyboard, EKeys::Home);
    }), .4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        TestTrue(TEXT("Independent live targets"), View->GetLivePreview(0, false) && View->GetLivePreview(1, false)
            && View->GetLivePreview(0, false) != View->GetLivePreview(1, false));
        TestTrue(TEXT("P1 mesh visible"), HasBikeImage(View, 0));
        TestTrue(TEXT("P2 mesh visible"), HasBikeImage(View, 1));
        Capture(TEXT("Dual.png"));
    }), 1.2f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        Press(Keyboard, EKeys::Enter);
        if (FRidgeSelection::HasSnowEquipment())
        {
            TestTrue(TEXT("Bike confirmed before snow"), View->GetSelection(0).Stage == ERidgeSelectionStage::Snow);
            Press(Keyboard, EKeys::Enter);
        }
        TestTrue(TEXT("First player waits"), View->GetSelection(0).Stage == ERidgeSelectionStage::Ready);
        Press(Keyboard, EKeys::Escape);
        TestTrue(TEXT("Can revise before last confirmation"), View->GetSelection(0).Stage != ERidgeSelectionStage::Ready);
        Press(Keyboard, EKeys::Enter);
    }), .4f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Capture]{ Capture(TEXT("Ready.png")); }), .8f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        Press(Pad, Confirm);
        if (FRidgeSelection::HasSnowEquipment()) Press(Pad, Confirm);
        TestFalse(TEXT("Menu closed"), View->IsFrontEndActive());
        const auto& Players = View->GetGameInstance()->GetLocalPlayers();
        if (TestEqual(TEXT("Local players"), Players.Num(), 2))
        {
            for (int32 Seat = 0; Seat < 2; ++Seat)
            {
                const APlayerController* PC = Players[Seat]->GetPlayerController(View->GetWorld());
                const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
                if (TestNotNull(TEXT("Player bike"), Bike))
                {
                    TestEqual(TEXT("Selection passed to player"), Bike->GetSelectedBikeName(),
                        GetBikeChoice(Seat ? 29 : 3).Name);
                }
            }
        }
    }), .5f));
    return true;
}
#endif
