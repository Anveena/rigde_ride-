#if WITH_DEV_AUTOMATION_TESTS
#include "PreviewFixture.h"
#include "RidgeClientInput.h"
#include "Engine/Engine.h"
#include "Loadout/RidgeCatalog.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeLoadoutMenuTest, "RidgeLoadout.Menu.Wrap",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeLoadoutMenuTest::RunTest(const FString&)
{
    using namespace RidgeClientInput;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!TestTrue(TEXT("Fresh menu"), View && View->GetMenuPage() == ERidgeMenuPage::Title)) return false;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
    for (auto Key : {EKeys::Enter, EKeys::Down, EKeys::Enter, EKeys::Enter}) Press(*View, Keys, Key);
    Press(*View, Pad, EKeys::Gamepad_Special_Right);
    const auto Confirm = EKeys::Gamepad_FaceButton_Bottom;
    // The fixture appends one entry to each group, then reverses every group.
    // Exercise the same card wrap in both directions without embedding new IDs.
    auto Wrap = [&](int32 Seat, ERidgeKind Kind)
    {
        const auto& Choice = View->GetSelection(Seat);
        const int32 Initial = RidgeCatalog::DefaultIndex(Kind);
        TestEqual(TEXT("Stable default"), Choice.Index(), Initial);
        const auto Device = Seat ? Pad : Keys;
        Press(*View, Device, Seat ? EKeys::Gamepad_FaceButton_Left : EKeys::X);
        Press(*View, Device, Seat ? (Initial ? EKeys::Gamepad_DPad_Right : EKeys::Gamepad_DPad_Left)
                                 : (Initial ? EKeys::Right : EKeys::Left));
        TestEqual(TEXT("Focus is independent"), Choice.Index(), Initial);
        Press(*View, Device, Seat ? Confirm : EKeys::Enter);
        const auto& Item = RidgeCatalog::At(Kind, Initial ? 0 : RidgeCatalog::Count(Kind)-1);
        TestEqual(TEXT("Wrapped ID"), Choice.CurrentChoice().ModelId, Item.Id);
        TestEqual(TEXT("Card belongs to the appearance"), Choice.CardSlot(), Item.CardSlot);
        FPreviewFixture::Complete(*View, Seat);
        TestNotNull(TEXT("Live preview"), View->GetLivePreview(Seat, Kind == ERidgeKind::Rider));
    };
    Wrap(0, ERidgeKind::Rider);
    Press(*View, Keys, EKeys::Enter);
    Press(*View, Pad, Confirm);
    Wrap(0, ERidgeKind::Bike);
    Press(*View, Keys, EKeys::Enter);
    Press(*View, Pad, Confirm);
    Press(*View, Pad, EKeys::Gamepad_DPad_Up);
    Wrap(0, ERidgeKind::Board);
    Wrap(1, ERidgeKind::Skis);
    Press(*View, Pad, Confirm);
    TestTrue(TEXT("Waiting for other seat"), View->GetSelection(1).Stage == ERidgeSelectionStage::Ready);
    Press(*View, Keys, EKeys::Enter);
    if (!TestFalse(TEXT("Both seats started"), View->IsFrontEndActive())) return false;
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        for (int32 Seat = 0; Seat < 2; ++Seat)
        {
            const auto* PC = PlayerAt(*View, Seat);
            const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
            if (!TestNotNull(TEXT("Independent pawn"), Bike)) continue;
            const auto& Choice = View->GetSelection(Seat);
            const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Choice.Rider);
            TestEqual(TEXT("Name"), Bike->GetSelectedRiderName(), Rider.Name);
            TestEqual(TEXT("Bike"), Bike->GetSelectedBikeName(), GetBikeChoice(Choice.Bike).Name);
            TestEqual(TEXT("Coasting"), Bike->GetBikeState().CoastRate, Rider.CoastRate);
            TestEqual(TEXT("Signature"), Bike->GetBikeState().bAlternateSignature, Rider.bSpecial);
        }
        Press(*View, Keys, EKeys::V);
    }), .3f));
    for (int32 Pass = 0; Pass < 2; ++Pass)
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
        {
            for (int32 Seat = 0; Seat < 2; ++Seat)
            {
                const auto* PC = PlayerAt(*View, Seat);
                const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
                if (!TestNotNull(TEXT("Pawn after swap"), Bike)) continue;
                const auto& Choice = View->GetSelection(Seat);
                const bool Swapped = Seat <= Pass;
                TestTrue(TEXT("Independent swap"), Bike->GetBikeState().Rig == (Swapped ? Choice.Rig : ERideRig::Bike));
                TestEqual(TEXT("Active name"), Bike->GetActiveEquipmentName(),
                    Swapped ? Choice.EquipmentChoice().Name : GetBikeChoice(Choice.Bike).Name);
            }
            if (!Pass) Press(*View, Pad, EKeys::Gamepad_DPad_Up);
        }), .4f));
    }
    return true;
}
#endif
