#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/TextureRenderTarget2D.h"
#include "ImageUtils.h"
#include "Loadout/RidgeCatalog.h"
#include "Engine/StreamableManager.h"
#include "Engine/AssetManager.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "UI/Menu/RidgeFrontEnd.h"
#include "UI/Selection/RidgeModelPreview.h"

// Run on a cooked catalog to avoid loading dozens of live scenes when flipping through cards.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeCardAtlas, "RidgeTools.RenderCards",
                                 EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeCardAtlas::RunTest(const FString& Parameters)
{
    if (!FRidgeSelection::HasSnowEquipment()) return false;
    constexpr int32 W = 320, H = 180, Columns = 8, Stride = Columns * W;
    TArray<FColor> Sheet;
    Sheet.SetNumZeroed(Stride * 9 * H);
    TArray<FRidgeSelection> Catalog;
    auto Append = [&Catalog](ERidgeSelectionStage Stage, ERideRig Rig) {
        FRidgeSelection Choice;
        Choice.Stage = Stage;
        Choice.Rig = Rig;
        for (int32 I = 0; I < Choice.Count(); ++I)
        {
            Choice.SetIndex(I);
            Catalog.Add(Choice);
        }
    };
    Append(ERidgeSelectionStage::Rider, ERideRig::Bike);
    Append(ERidgeSelectionStage::Bike, ERideRig::Bike);
    Append(ERidgeSelectionStage::Snow, ERideRig::Board);
    Append(ERidgeSelectionStage::Snow, ERideRig::Skis);
    for (const auto& S : Catalog)
    {
        const int32 Slot = S.CardSlot();
        if (!TestTrue(TEXT("Card fits atlas"), Slot >= 0 && Slot < Columns * 9)) return false;
        const bool Rider = S.Stage == ERidgeSelectionStage::Rider;
        const bool Snow = S.Stage == ERidgeSelectionStage::Snow;
        const FString Id = S.CurrentChoice().ModelId;
        // The offline atlas generator explicitly owns its single-model inputs.
        const auto& Item = *RidgeCatalog::Find(Id);
        TArray<FSoftObjectPath> Sources{FSoftObjectPath(Item.Mesh)};
        if (Rider)
        {
            Sources.Emplace(Item.Idle);
            Sources.Emplace(Item.IdleAccent);
        }
        auto Inputs = UAssetManager::GetStreamableManager().RequestSyncLoad(Sources);
        if (!TestTrue(TEXT("Atlas sources"), Inputs.IsValid())) return false;
        FRidgeModelPreview Preview;
        if (!TestTrue(Id, Preview.SetModel(Id, Rider))) return false;
        auto* RT = Preview.GetTexture();
        TArray<FLinearColor> Pixels;
        FIntRect Bounds;
        for (int32 Pass = 0; Pass < 30; ++Pass)
        {
            Preview.Render(Rider ? 84 : Snow ? 0 : 11, Snow ? 83 : 6, .82f, 0.f);
            if (!UKismetRenderingLibrary::ReadRenderTargetRaw(RT, RT, Pixels, false)) return false;
            Bounds = FIntRect(RT->SizeX, RT->SizeY, 0, 0);
            for (int32 Pixel = 0; Pixel < Pixels.Num(); ++Pixel)
            {
                if (Pixels[Pixel].A >= .5f) continue;
                const FIntPoint P(Pixel % RT->SizeX, Pixel / RT->SizeX);
                Bounds.Min = Bounds.Min.ComponentMin(P);
                Bounds.Max = Bounds.Max.ComponentMax(P);
            }
            if (Bounds.Width() > 5 && Bounds.Height() > 5 && Pass >= 2) break;
            FPlatformProcess::Sleep(.01f);
        }
        if (!TestTrue(Id, Bounds.Width() > 5 && Bounds.Height() > 5)) return false;
        const double Scale = FMath::Max(Bounds.Width() / double(W - 12), Bounds.Height() / double(H - 12));
        const FIntPoint Center = (Bounds.Min + Bounds.Max) / 2;
        for (int32 Y = 0; Y < H; ++Y)
            for (int32 X = 0; X < W; ++X)
            {
                FLinearColor Sum(0, 0, 0, 0);
                for (int32 J = 0; J < 4; ++J)
                    for (int32 I = 0; I < 4; ++I)
                    {
                        const int32 U = FMath::FloorToInt(Center.X + (X - W / 2 + (I + .5) * .25) * Scale);
                        const int32 V = FMath::FloorToInt(Center.Y + (Y - H / 2 + (J + .5) * .25) * Scale);
                        if (U < 0 || V < 0 || U >= RT->SizeX || V >= RT->SizeY) continue;
                        FLinearColor Sample = Pixels[V * RT->SizeX + U];
                        if (Sample.A > .5f) continue;
                        Sample.A = 1;
                        Sum += Sample;
                    }
                if (Sum.A > 0)
                {
                    const float Alpha = Sum.A / 16;
                    Sum /= Sum.A;
                    Sum.A = Alpha;
                    Sheet[(Slot / Columns * H + Y) * Stride + Slot % Columns * W + X] = Sum.ToFColorSRGB();
                }
            }
        AddInfo(FString::Printf(TEXT("Card %d %s"), Slot, *Id));
        if (Slot % 5 == 4) CollectGarbage(RF_NoFlags);
    }
    TArray64<uint8> Bytes;
    FImageUtils::PNGCompressImageArray(Stride, H * 9, Sheet, Bytes);
    const FString Dir = FPaths::ProjectSavedDir() / TEXT("SelectionAtlases");
    IFileManager::Get().MakeDirectory(*Dir, true);
    return FFileHelper::SaveArrayToFile(Bytes, *(Dir / TEXT("T_LoadoutCards.png")));
}
#endif
