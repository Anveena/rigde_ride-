#if WITH_EDITOR && WITH_DEV_AUTOMATION_TESTS
#include "AssetCompilingManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "ImageUtils.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Materials/MaterialInterface.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "UI/Selection/RidgeModelPreview.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBikePreviewTest, "RidgeRide.Assets.BikePreview",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter | EAutomationTestFlags::NonNullRHI)

bool FBikePreviewTest::RunTest(const FString& Parameters)
{
    const FString Output = FPaths::ProjectSavedDir() / TEXT("Reports/Assets/BikeImport");
    IFileManager::Get().MakeDirectory(*Output, true);
    FString Requested;
    FParse::Value(FCommandLine::Get(), TEXT("RidgeBikePreview="), Requested);
    FRidgeModelPreview Preview;
    TArray<TStrongObjectPtr<UStaticMesh>> Meshes;
    for (int32 Index = 1; Index <= 40; ++Index)
    {
        const FString Id = FString::Printf(TEXT("Bike%02d"), Index);
        if (!Requested.IsEmpty() && Id != Requested)
        {
            continue;
        }
        const FString Folder = TEXT("/Game/RidgeRide/Vehicles/Bikes/") + Id + TEXT("/");
        UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *(Folder + Id + TEXT(".") + Id));
        if (!TestNotNull(Id + TEXT(" static mesh"), Mesh))
        {
            continue;
        }
        Meshes.Emplace(Mesh);
    }

    // Queue the shader maps together so cold-cache runs can use all available workers.
    FAssetCompilingManager::Get().FinishAllCompilation();
    for (const auto& Mesh : Meshes)
    {
        for (const FStaticMaterial& Slot : Mesh->GetStaticMaterials())
        {
            if (Slot.MaterialInterface && !Slot.MaterialInterface->IsComplete())
            {
                Slot.MaterialInterface->CacheShaders();
            }
        }
    }

    int32 Checked = 0;
    for (const auto& Mesh : Meshes)
    {
        const FString Id = Mesh->GetName();
        const FString Folder = TEXT("/Game/RidgeRide/Vehicles/Bikes/") + Id + TEXT("/");
        for (const FStaticMaterial& Slot : Mesh->GetStaticMaterials())
        {
            UMaterialInterface* Material = Slot.MaterialInterface;
            if (TestTrue(Id + TEXT(" local material ") + Slot.MaterialSlotName.ToString(),
                Material && Material->GetPathName().StartsWith(Folder)))
            {
                Material->EnsureIsComplete();
                TestTrue(Material->GetName() + TEXT(" compiled"), Material->IsComplete());
            }
        }
        if (!TestTrue(Id + TEXT(" loads in selection preview"), Preview.SetModel(Id, false)))
        {
            continue;
        }
        for (const float Yaw : {15.f, 195.f})
        {
            Preview.Render(Yaw, 8.f, 1.f, 0.f);
            UTextureRenderTarget2D* Target = Preview.GetTexture();
            TArray<FLinearColor> Pixels;
            if (!TestTrue(Id + TEXT(" capture"), UKismetRenderingLibrary::ReadRenderTargetRaw(Target, Target, Pixels, false)))
            {
                continue;
            }
            TArray<FColor> Image;
            Image.Reserve(Pixels.Num());
            int32 Visible = 0;
            int32 RedPixels = 0;
            for (FLinearColor Pixel : Pixels)
            {
                // SceneColorHDR stores inverse opacity. Convert to PNG opacity for review.
                Pixel.A = 1.f - Pixel.A;
                Visible += Pixel.A > .5f;
                RedPixels += Pixel.A > .5f && Pixel.R > .1f && Pixel.R > 3.f * FMath::Max(Pixel.G, Pixel.B);
                Image.Add(Pixel.ToFColorSRGB());
            }
            TestTrue(Id + TEXT(" visible silhouette"), Visible > Pixels.Num() / 100 && Visible < Pixels.Num() / 2);
            if (Id == TEXT("Bike04"))
            {
                TestTrue(TEXT("Session red fork visible"), RedPixels > 500);
            }
            TArray64<uint8> Bytes;
            FImageUtils::PNGCompressImageArray(Target->SizeX, Target->SizeY, Image, Bytes);
            TestTrue(Id + TEXT(" save"), FFileHelper::SaveArrayToFile(Bytes, *(Output / (Id + (Yaw == 15.f ? TEXT(".png") : TEXT("-Drive.png"))))));
            AddInfo(FString::Printf(TEXT("%s visible pixels %d"), *Id, Visible));
        }
        ++Checked;
    }
    return TestEqual(TEXT("Preview count"), Checked, Requested.IsEmpty() ? 40 : 1);
}
#endif
