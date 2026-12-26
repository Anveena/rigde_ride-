#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "ChartCreation.h"
#include "Debug/RideBaseline.h"
#include "Engine/Engine.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"

namespace
{
    // Independent diagnostic only. Engine unit readings may lag the viewport
    // and are never substituted for the end-draw intervals used for acceptance.
    class FDisplayUnits final : public IPerformanceDataConsumer
    {
    public:
        struct FSample
        {
            int32 Steps;
            double TimeMs;
            FFrameData Units;
        };
        TArray<FSample> Samples;
        void StartCharting() override { Samples.Reserve(4096); }
        void StopCharting() override {}
        void ProcessFrame(const FFrameData& Frame) override
        {
            if (Samples.Num()<4096)
                Samples.Add(FSample{RideBaseline::CapturedSteps(),(FPlatformTime::Seconds()-GStartTime)*1000.,Frame});
        }
    };

    class FCollectDisplayUnits final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TSharedPtr<FDisplayUnits> Capture=MakeShared<FDisplayUnits>();
        double Start=FPlatformTime::Seconds();

    public:
        explicit FCollectDisplayUnits(FAutomationTestBase& InTest) : Test(InTest)
        {
            GEngine->AddPerformanceDataConsumer(Capture);
        }

        ~FCollectDisplayUnits() override
        {
            if (Capture && GEngine) GEngine->RemovePerformanceDataConsumer(Capture);
        }

        bool Update() override
        {
            const auto& Rows=Capture->Samples;
            if (Rows.Num()<4096 && (Rows.IsEmpty() || Rows.Last().Steps<=480) &&
                FPlatformTime::Seconds()-Start<30.) return false;

            GEngine->RemovePerformanceDataConsumer(Capture);
            FString Text=TEXT("steps,time_ms,delta_ms,game_ms,render_ms,rhi_ms,gpu_ms,idle_ms,flushes,sync_loads,queued\n");
            for (const auto& Row : Rows)
            {
                const auto& F=Row.Units;
                Text+=FString::Printf(TEXT("%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%u,%u,%d\n"),
                    Row.Steps,Row.TimeMs,F.TrueDeltaSeconds*1000.,F.GameThreadTimeSeconds*1000.,
                    F.RenderThreadTimeSeconds*1000.,F.RHIThreadTimeSeconds*1000.,F.GPUTimeSeconds*1000.,
                    F.IdleSeconds*1000.,F.FlushAsyncLoadingCount,F.SyncLoadCount,F.NumAsyncPackages);
            }
            Test.TestTrue(TEXT("Complete unit window"),!Rows.IsEmpty() && Rows[0].Steps<120 && Rows.Last().Steps>480);
            Test.TestTrue(TEXT("Saved unit samples"),FFileHelper::SaveStringToFile(Text,
                *(RidgeTestOutput::Directory()/TEXT("display-units.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM));
            Capture.Reset();
            return true;
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDisplayFrameTest,"RidgeRide.Performance.DisplayUnits",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FDisplayFrameTest::RunTest(const FString&)
{
    if (!TestTrue(TEXT("Live display required"),GEngine && FApp::CanEverRender())) return false;
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FCollectDisplayUnits>(*this));
    return true;
}
#endif
