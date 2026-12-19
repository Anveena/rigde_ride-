#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "EngineUtils.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Framework/RidgeGameMode.h"
#include "HAL/IConsoleManager.h"
#include "Misc/AutomationTest.h"
#include "Misc/CoreDelegates.h"
#include "Player/Input/RidgeViewport.h"
#include "PrimitiveSceneProxy.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRenderRideTest, "RidgeRide.World.RenderRide",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRenderRideTest::RunTest(const FString& Parameters)
{
    FString Output;
    if (!FParse::Value(FCommandLine::Get(), TEXT("RidgeRenderReport="), Output)) return true;
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || View->IsFrontEndActive()) return false;
    auto* Mode = View->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!Mode) return false;
    const bool Split = FParse::Param(FCommandLine::Get(), TEXT("RidgeRenderPair"));
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto Keys = Mapper.GetDefaultInputDevice();
    const auto Pad = Mapper.AllocateNewInputDeviceId();
    auto Key = [View](FInputDeviceId Device, FKey Button, EInputEvent Input)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport, Device, Button, Input, FPlatformTime::Cycles64()));
    };
    Key(Keys, EKeys::P, IE_Pressed);
    Key(Keys, EKeys::P, IE_Released);
    if (Split)
    {
        Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
        Key(Pad, EKeys::Gamepad_Special_Right, IE_Pressed);
        Key(Pad, EKeys::Gamepad_Special_Right, IE_Released);
    }

    struct FTiming
    {
        FDelegateHandle EndFrame;
        double Last = 0.;
        TArray<double> Frames;
    };
    auto Timing = MakeShared<FTiming>();
    // Warm both viewports before applying identical continuous pedal input.
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        const auto& Players = View->GetGameInstance()->GetLocalPlayers();
        TestEqual(TEXT("Local views"), Players.Num(), Split ? 2 : 1);
        if (Split) TestTrue(TEXT("Left and right"), View->GetCurrentSplitscreenConfiguration() == ESplitScreenType::TwoPlayer_Vertical);
        int32 Groups = 0, Active = 0;
        for (TActorIterator<AActor> It(View->GetWorld()); It; ++It)
        {
            TInlineComponentArray<UInstancedStaticMeshComponent*> Components(*It);
            for (auto* Part : Components)
            {
                const UStaticMesh* Mesh = Part->GetStaticMesh();
                if (!Mesh || !Mesh->GetPathName().StartsWith(TEXT("/Game/RidgeRide/Environment/"))) continue;
                const auto* Proxy = Part->GetSceneProxy();
                const bool Nanite = Proxy && Proxy->IsNaniteMesh();
                AddInfo(FString::Printf(TEXT("Render mesh %s instances=%d nanite=%d cooked=%d"),
                    *Mesh->GetName(), Part->GetInstanceCount(), Nanite, Mesh->HasValidNaniteData()));
                if (!Mesh->HasValidNaniteData()) continue;
                ++Groups;
                if (Nanite) ++Active;
            }
        }
        if (FParse::Param(FCommandLine::Get(), TEXT("RidgeCheckNanite")))
        {
            TestTrue(TEXT("Nanite active on all enabled shared environment groups"), Groups > 0 && Groups == Active);
        }
        for (const TCHAR* Name : {TEXT("r.Nanite"), TEXT("r.Shadow.Virtual.Enable"),
            TEXT("r.DynamicGlobalIlluminationMethod"), TEXT("r.ReflectionMethod"), TEXT("r.ScreenPercentage")})
        {
            if (auto* Var = IConsoleManager::Get().FindConsoleVariable(Name))
                AddInfo(FString::Printf(TEXT("Render setting %s=%s"), Name, *Var->GetString()));
        }
        Key(Keys, EKeys::W, IE_Pressed);
        if (Split) View->InputAxis(FInputKeyEventArgs(nullptr, Pad, EKeys::Gamepad_RightTriggerAxis,
            1.f, 0.f, 1, FPlatformTime::Cycles64()));
    }), 2.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Timing, Mode]
    {
        Mode->MeasuredCycles = Mode->MeasuredSteps = 0;
        Mode->bMeasureRideSteps = true;
        Timing->EndFrame = FCoreDelegates::OnEndFrame.AddLambda([Timing]
        {
            const double Now = FPlatformTime::Seconds();
            if (Timing->Last > 0.) Timing->Frames.Add((Now - Timing->Last) * 1000.);
            Timing->Last = Now;
        });
    }), .5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=, this]
    {
        FCoreDelegates::OnEndFrame.Remove(Timing->EndFrame);
        Mode->bMeasureRideSteps = false;
        auto& Frames = Timing->Frames;
        const int32 N = Frames.Num();
        if (!TestTrue(TEXT("Frame and step samples"), N > 5 && Mode->MeasuredSteps > 0)) return;
        FString Csv = TEXT("frame_ms\n");
        double Total = 0.;
        for (double Ms : Frames)
        {
            Total += Ms;
            Csv += FString::Printf(TEXT("%.5f\n"), Ms);
        }
        TestTrue(TEXT("Save frames"), FFileHelper::SaveStringToFile(Csv, *(Output + TEXT(".csv"))));
        Frames.Sort();
        AddInfo(FString::Printf(TEXT("Render frames=%d mean_ms=%.3f median_ms=%.3f p95_ms=%.3f steps=%llu step_us=%.3f"),
            N, Total / N, Frames[N / 2], Frames[FMath::CeilToInt(.95*N)-1], Mode->MeasuredSteps,
            1.e6 * FPlatformTime::ToSeconds64(Mode->MeasuredCycles) / Mode->MeasuredSteps));
        for (auto* Player : View->GetGameInstance()->GetLocalPlayers())
        {
            const auto* PC = Player->GetPlayerController(View->GetWorld());
            const auto* Bike = PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
            if (!TestNotNull(TEXT("Visible rider"), Bike)) continue;
            const auto& State = Bike->GetBikeState();
            AddInfo(FString::Printf(TEXT("Render speed=%.1f km/h at %s"), State.Speed*.036, *State.Position.ToString()));
            TestTrue(TEXT("Moving view"), State.Speed > 500.);
        }
        FScreenshotRequest::RequestScreenshot(Output + TEXT(".png"), true, false);
    }), 3.5f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([=]
    {
        Key(Keys, EKeys::W, IE_Released);
        if (Split) View->InputAxis(FInputKeyEventArgs(nullptr, Pad, EKeys::Gamepad_RightTriggerAxis,
            0.f, 0.f, 1, FPlatformTime::Cycles64()));
    }), .5f));
    return true;
}
#endif
