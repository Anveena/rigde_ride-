#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "PrimitiveSceneProxy.h"
#include "UnrealClient.h"
#include "Framework/RidgeGameMode.h"
#include "Simulation/Common/RideUnits.h"
#include "World/Terrain/WorldDefinition.h"
#include "Debug/RideBaseline.h"

namespace
{
    // A controlled simulation on the same immutable world as the live viewport.
    // Time only the actual fixed steps, including the full pairwise solver.
    class FScaleReplay final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TArray<FBikeSimulation> Riders;
        TArray<FBikeSimulation*> Bikes;
        TArray<FRideCapsule> Nearby;
        FRideTuning Tuning;
        FString Steps=TEXT("step,us,support,candidates,triangles,malloc,realloc,free,hits,misses,parse,mesh\n");
        FString States=TEXT("step,seat,x,y,z,speed,vz,yaw,grounded,down,body\n");
        FString Frames=TEXT("step,draw_ms,working_set\n");
        // Sample the endpoints outside the timed region. Equal CPUs do not rule out preemption.
        struct FPlacement { uint32 First, Last; uint64 Begin, Duration; };
        FPlacement Placement[480];
        FDelegateHandle Draw;
        int32 Index=0;
        static constexpr double Origin=90000.;
        static constexpr double Dt=FBikeSimulation::Step;
    public:
        FScaleReplay(FAutomationTestBase& Owner,int32 Count,bool Spread) : Test(Owner)
        {
            Riders.SetNum(Count);
            Steps.Reserve(480*128);
            States.Reserve(480*Count*192);
            Frames.Reserve(16384);
            for (int32 I=0;I<Count;++I)
            {
                auto& Sim=Riders[I];
                Bikes.Add(&Sim);
                const double Spacing=Spread ? 480. : (Count==2 ? 380. : 65.);
                const FVector P(0.,Spacing*(I-(Count-1)*.5),0.);
                Sim.Start(Origin,P);
                Sim.SetIdentity({101u + I, 201u + I, 1u + I, 1});
                Sim.ApplyStart(ERideRig::Bike,P,0.,RideUnits::FromKmh(55.),0.);
                Sim.Enqueue({Origin+(.5+I)*Dt,ERideAction::Pedal,1});
                Sim.Enqueue({Origin+(259.5+I)*Dt,ERideAction::Jump,1});
                Sim.Enqueue({Origin+(299.5+I)*Dt,ERideAction::Jump,0});
                Sim.Enqueue({Origin+(399.5+I)*Dt,ERideAction::Pedal,0});
                Sim.ReplayInput=true;
            }
            if (FApp::CanEverRender())
            {
                Draw=GEngine->GameViewport->OnEndDraw().AddLambda([this]()
                {
                    Frames+=FString::Printf(TEXT("%d,%.6f,%llu\n"),Index,(FPlatformTime::Seconds()-GStartTime)*1000.,
                        Index%60==0 ? uint64(FPlatformMemory::GetStats().UsedPhysical) : 0ull);
                });
            }
        }
        ~FScaleReplay()
        {
            if (Draw.IsValid() && GEngine && GEngine->GameViewport) GEngine->GameViewport->OnEndDraw().Remove(Draw);
        }
        bool Update() override
        {
            const int32 End=FMath::Min(480,Index+(Draw.IsValid()?4:480));
            if (Draw.IsValid() && Index==40)
                FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/TEXT("Scale.png"),true,false);
            const auto& Scene=FRideWorld::Get().Contacts;
            while (Index<End)
            {
                ++Index;
                RideBaseline::FQueries Q;
                const uint32 FirstCPU=FPlatformProcess::GetCurrentCoreNumber();
                RideBaseline::Current=&Q;
                const uint64 Begin=FPlatformTime::Cycles64();
                for (auto& Sim : Riders) Sim.AdvanceTo(Origin+(Index+.25)*Dt,Tuning);
                Nearby.Reset();
                for (auto& Sim : Riders) RideSurface::Nearby(Sim.GetState().Position,Nearby);
                FBikeInteractions::Resolve(Bikes,Nearby);
                const uint64 Duration=FPlatformTime::Cycles64()-Begin;
                RideBaseline::Current=nullptr;
                Placement[Index-1]={FirstCPU,FPlatformProcess::GetCurrentCoreNumber(),Begin,Duration};
                Steps+=FString::Printf(TEXT("%d,%.4f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n"),
                    Index,FPlatformTime::ToSeconds64(Duration)*1.e6,Q.Support,Q.Candidates,Q.Triangles,
                    Q.Malloc,Q.Realloc,Q.Free,Q.CacheHits,Q.CacheMisses,Q.Parses,Q.MeshLoads);
                int32 Seat=0;
                for (const auto& Sim : Riders)
                {
                    const auto& S=Sim.GetState();
                    const auto& H=S.WorldHit;
                    const int32 Body=H.Step==uint64(Index) ? H.Body : INDEX_NONE;
                    if (Sim.GetStepIndex()!=uint64(Index) || S.Position.ContainsNaN() ||
                        (Body!=INDEX_NONE && !Scene.Bodies.IsValidIndex(Body))) Test.AddError(TEXT("Invalid step or contact"));
                    States+=FString::Printf(TEXT("%d,%d,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%d,%d\n"),
                        Index,++Seat,S.Position.X,S.Position.Y,S.Position.Z,S.Speed,S.VerticalSpeed,
                        S.TravelYaw,int32(S.bGrounded),int32(S.IsDown()),Body);
                }
            }
            if (Index<480) return false;
            if (Draw.IsValid()) GEngine->GameViewport->OnEndDraw().Remove(Draw);
            Draw.Reset();
            // The live viewport runs on its own display clock. Retain the same complete
            // local replay window even on machines that submit 120 frames in under 4 s.
            if (FApp::CanEverRender() && RideBaseline::CapturedSteps()<480) return false;
            auto Save=[&](const TCHAR* File,const FString& Data)
            {
                Test.TestTrue(File,FFileHelper::SaveStringToFile(Data,*(RidgeTestOutput::Directory()/File),
                    FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM));
            };
            Save(TEXT("scale-steps.csv"),Steps);
            Save(TEXT("scale-states.csv"),States);
            Save(TEXT("scale-frames.csv"),Frames);
            FString Cores=TEXT("step,first_cpu,last_cpu,begin_ticks,duration_ticks,us\n");
            for (int32 I=0;I<Index;++I)
            {
                const auto& Row=Placement[I];
                Cores+=FString::Printf(TEXT("%d,%u,%u,%llu,%llu,%.4f\n"),I+1,Row.First,Row.Last,
                    Row.Begin,Row.Duration,FPlatformTime::ToSeconds64(Row.Duration)*1.e6);
            }
            Save(TEXT("scale-cores.csv"),Cores);
            // Automation's forced process exit can bypass AGameMode::EndPlay.
            RideBaseline::Finish();
            return true;
        }
    };
}

IMPLEMENT_COMPLEX_AUTOMATION_TEST(FWorldScaleTest,"RidgeRide.Scale",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
void FWorldScaleTest::GetTests(TArray<FString>& Names,TArray<FString>& Commands) const
{
    for (const TCHAR* Name : {TEXT("Solo"),TEXT("Duo"),TEXT("Cluster"),TEXT("Spread")})
    {
        Names.Add(Name);
        Commands.Add(Name);
    }
}
bool FWorldScaleTest::RunTest(const FString& Case)
{
    auto* View=GEngine->GameViewport.Get();
    auto* Mode=View ? View->GetWorld()->GetAuthGameMode<ARidgeGameMode>() : nullptr;
    if (!TestNotNull(TEXT("Active session"),Mode) ||
        !TestTrue(TEXT("Allocation hook calibrated"),RideBaseline::PrepareCounters())) return false;
    const auto& World=FRideWorld::Get();
    const int32 Views=View->GetGameInstance()->GetLocalPlayers().Num();
    if (Views==2) TestTrue(TEXT("Left/right"),View->GetCurrentSplitscreenConfiguration()==ESplitScreenType::TwoPlayer_Vertical);
    const int32 Count=Case==TEXT("Solo") ? 1 : (Case==TEXT("Duo") ? 2 : 16);
    int32 Loaded=0;
    for (const auto& Actor : Mode->ObjectActors)
    {
        const auto* Batch=Actor.IsValid()?Cast<UInstancedStaticMeshComponent>(Actor->GetRootComponent()):nullptr;
        if (!TestNotNull(TEXT("Static batch"),Batch)) return false;
        TestFalse(TEXT("No static tick"),Actor->IsActorTickEnabled() || Batch->IsComponentTickEnabled());
        Loaded+=Batch->GetInstanceCount();
        if (FApp::CanEverRender())
        {
            const auto* Proxy=Batch->GetSceneProxy();
            const UStaticMesh* Mesh=Batch->GetStaticMesh();
            if (!TestNotNull(TEXT("Loaded mesh"),Mesh)) return false;
            const bool Nanite=Proxy && Proxy->IsNaniteMesh();
            AddInfo(FString::Printf(TEXT("ScaleMesh %s instances=%d nanite=%d cooked=%d"),
                *Mesh->GetName(),Batch->GetInstanceCount(),int32(Nanite),int32(Mesh->HasValidNaniteData())));
            int32 Fade,End;
            Batch->GetCullDistances(Fade,End);
            AddInfo(FString::Printf(TEXT("ScaleDistance %s start_cm=%d end_cm=%d"),
                *Mesh->GetName(),Fade,End));
            TestTrue(TEXT("Rendered proxy"),Proxy && (!Mesh->HasValidNaniteData() || Nanite));
        }
    }
    AddInfo(FString::Printf(TEXT("ScaleWorld render=%d views=%d seats=%d bodies=%d visuals=%d loaded=%d models=%d"),
        int32(FApp::CanEverRender()),Views,Count,World.Contacts.Bodies.Num(),World.Visuals.Num(),Loaded,Mode->ObjectActors.Num()));
    for (const TCHAR* Name : {TEXT("sg.ShadowQuality"),TEXT("sg.TextureQuality"),TEXT("sg.EffectsQuality"),TEXT("sg.ViewDistanceQuality")})
        if (auto* Var=IConsoleManager::Get().FindConsoleVariable(Name))
            AddInfo(FString::Printf(TEXT("ScaleQuality %s=%d"),Name,Var->GetInt()));
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FScaleReplay>(*this,Count,Case==TEXT("Spread")));
    return true;
}
#endif
