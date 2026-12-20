#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "World/Environment/StreamDisplay.h"
#include "World/Terrain/WorldDefinition.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamDisplayTest,"RidgeRide.Stream.Display",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamDisplayTest::RunTest(const FString&)
{
    auto* World=GEngine->GameViewport->GetWorld();
    auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    if (!TestTrue(TEXT("Real render world"),World && Material && FApp::CanEverRender())) return false;
    auto View=MakeShared<FStreamDisplay>();
    auto Items=MakeShared<TArray<FWorldVisual>>();
    for (int32 I=0;I<3;++I)
    {
        auto& V=Items->AddDefaulted_GetRef();
        V.Id=I+1;
        V.Part=17;
        V.Origin=FVector(1800.,240.*I,40.);
        V.Color=FVector(.32,.48,.12);
        V.Size=FVector(100.,100.,100.);
        V.Mesh=TEXT("/Engine/BasicShapes/Cube.Cube");
        for (const int32 Z : {0,100})
        for (const int32 Y : {-50,50})
        for (const int32 X : {-50,50}) V.Panel.Points.Add(V.Origin+FVector(X,Y,Z));
        V.Panel.Indices={0,2,1,2,3,1,4,5,6,6,5,7,0,1,4,4,1,5,2,6,3,6,7,3,0,4,2,4,6,2,1,3,5,5,3,7};
    }
    View->Stage(*World,Material,MakeArrayView(Items->GetData(),2));
    View->Pump(1,1);
    TestTrue(TEXT("Partial batch not ready"),!View->Ready() && View->Stats().Staged==1 && View->Stats().Queued==1);
    View->Cancel();
    TestTrue(TEXT("No stale mapping"),!View->Visible(1,17) && View->Stats().Retiring==1);
    View->Stage(*World,Material,MakeArrayView(Items->GetData(),2));
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this,Phase=0,Start=FPlatformTime::Seconds()]() mutable
    {
        View->Pump(1,1);
        const auto& Stats=View->Stats();
        if (View->Failed() || FPlatformTime::Seconds()-Start>12.)
        {
            AddError(FString::Printf(TEXT("Display phase=%d staged=%d queue=%d failed=%d requests=%d models=%d"),
                Phase,Stats.Staged,Stats.Queued,int32(View->Failed()),Stats.Requests,Stats.Models));
            return true;
        }
        TestTrue(TEXT("Per-frame limits"),Stats.Released<=1 && Stats.Submitted<=1);
        if (Phase==0)
        {
            if (!View->Ready()) return false;
            View->Publish();
            TestTrue(TEXT("Both silhouettes precede detail"),View->Visible(1,17) && View->Visible(2,17) &&
                Stats.Active==2 && Stats.Models==0);
            View->Detail(MakeArrayView(Items->GetData()+2,1));
            ++Phase;
        }
        else if (Phase==1)
        {
            TestTrue(TEXT("No gap while replacing geometry"),View->Visible(1,17) && View->Visible(2,17));
            if (Stats.Queued) return false;
            AddInfo(FString::Printf(TEXT("StreamModels requests=%d models=%d decor=%d"),
                Stats.Requests,Stats.Models,Stats.Details));
            TestTrue(TEXT("Shared mesh, one decoration"),Stats.Requests==1 && Stats.Models==2 && Stats.Details==1);
            View->Stage(*World,Material,MakeArrayView(Items->GetData()+1,1));
            ++Phase;
        }
        else if (Phase==2)
        {
            if (!View->Ready()) return false;
            View->Publish();
            TestTrue(TEXT("Overlapping placement survives"),Stats.Shared==1 && Stats.Active==1 &&
                Stats.Models==1 && Stats.Details==0 && View->Visible(2,17) && !View->Visible(1,17));
            View->Stage(*World,Material,{});
            ++Phase;
        }
        else if (Phase==3)
        {
            if (!View->Ready()) return false;
            View->Publish();
            ++Phase;
        }
        else
        {
            if (Stats.Retiring) return false;
            TestTrue(TEXT("All mappings and actors reclaimed"),Stats.Active==0 && Stats.Queued==0 &&
                Stats.PendingAssets==0 && Stats.Models==0 && !View->Visible(2,17));
            AddInfo(FString::Printf(TEXT("StreamDisplay requests=%d shared=1 models=2 decor=1 empty=1"),
                Stats.Requests));
            return true;
        }
        return false;
    })));
    return true;
}
#endif
