#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Engine/Texture.h"
#include "Engine/StaticMesh.h"
#include "Engine/SkeletalMesh.h"
#include "Materials/MaterialInterface.h"
#include "Components/PrimitiveComponent.h"
#include "ProfilingDebugging/ResourceSize.h"
#include "Framework/RideVideoMemory.h"
#include "World/Environment/ObjectDisplay.h"
#include "Framework/RidgeGameMode.h"
#include "Framework/RideStreaming.h"
#include "Misc/AutomationTest.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Collision/WorldQuery.h"
#include "World/Terrain/WorldDefinition.h"

namespace
{
    // Resource counters are an attribution sample. Do not add these estimates
    // to the OS totals or assume the DXGI working set equals allocated VRAM.
    void AuditResources(uint64 Step)
    {
        struct FUsage { int64 Cpu=0,Gpu=0,Unknown=0; int32 Objects=0; };
        FUsage Categories[4];
        for (TObjectIterator<UObject> It;It;++It)
        {
            auto* O=*It;
            if (O->HasAnyFlags(RF_ClassDefaultObject|RF_ArchetypeObject)) continue;
            const auto* Component=Cast<UPrimitiveComponent>(O);
            if (!Component && !O->IsA<UTexture>() && !O->IsA<UStaticMesh>() &&
                !O->IsA<USkeletalMesh>() && !O->IsA<UMaterialInterface>()) continue;
            const auto Path=O->GetOutermost()->GetName();
            const auto* Actor=Component ? Component->GetOwner() : nullptr;
            const int32 Category=(Actor && Actor->IsA<ARidgeObjectBatch>()) || Path.Contains(TEXT("/Environment/")) ? 0 :
                (Actor && Actor->IsA<ARidgeBike>()) || Path.Contains(TEXT("/Vehicles/")) || Path.Contains(TEXT("/Characters/")) ? 1 :
                Path.Contains(TEXT("/UI/")) ? 2 : 3;
            auto& Row=Categories[Category];
            FResourceSizeEx Size(EResourceSizeMode::Exclusive);
            O->GetResourceSizeEx(Size);
            Row.Cpu+=Size.GetDedicatedSystemMemoryBytes();
            Row.Gpu+=Size.GetDedicatedVideoMemoryBytes();
            Row.Unknown+=Size.GetUnknownMemoryBytes();
            ++Row.Objects;
        }
        uint64 Budget;
        const int64 Video=RideVideoMemory(Budget),Process=FPlatformMemory::GetStats().UsedPhysical;
        int64 Cpu=0,Gpu=0;
        for (int32 I=0;I<4;++I)
        {
            const auto& Row=Categories[I];
            Cpu+=Row.Cpu;
            Gpu+=Row.Gpu;
            UE_LOG(LogTemp,Display,TEXT("StreamResource safe=%llu category=%d objects=%d cpu=%lld gpu=%lld unknown=%lld"),
                Step,I,Row.Objects,Row.Cpu,Row.Gpu,Row.Unknown);
        }
        UE_LOG(LogTemp,Display,TEXT("StreamTotals safe=%llu cpu=%lld gpu=%lld residualCpu=%lld residualGpu=%lld"),
            Step,Process,Video,Process-Cpu,Video-Gpu);
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamCycle,"RidgeStreaming.Cycle",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamCycle::RunTest(const FString&)
{
    auto* Mode=GEngine->GameViewport->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!Mode || !Mode->Streaming || Mode->Riders.Num()!=1) return false;
    const auto Stream=Mode->Streaming;
    const FVector Far(3980000.125,-3610000.25,240.);
    const FBox Summit=FBox(Far,Far).ExpandBy(200.);
    const FVector Turn(-31000.,1550.,30.);
    const FBox West=FBox(Turn,Turn).ExpandBy(200.);
    using Kind=FRideStreaming::ESource;
    struct FTrial
    {
        int32 Phase=0,Loop=0,Labels=0,Wait=0;
        uint64 Last=0,Frame=0;
        double Start=FPlatformTime::Seconds();
    };
    const auto T=MakeShared<FTrial>();
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        const auto P=Stream->Inspect();
        auto& Bike=Mode->Riders[0]->GetSimulation();
        if (FPlatformTime::Seconds()-T->Start>35. || P.Safe!=Mode->Clock.StepIndex() ||
            P.Safe!=Bike.GetStepIndex() || P.Visible!=P.Bodies || P.Pending>1)
        {
            AddError(FString::Printf(TEXT("Cycle phase=%d trial=%d safe=%llu actual=%llu labels=%d visible=%d bodies=%d"),
                T->Phase,T->Loop,P.Safe,Bike.GetStepIndex(),P.Labels,P.Visible,P.Bodies));
            return true;
        }
        const auto View=RideQuery::FQuery::Current();
        auto Demand=[&](Kind K,FBox B,bool Required)
        {
            TestTrue(TEXT("Register owner"),Stream->Register({K,21,B,P.Safe+1000,Required}));
        };
        switch (T->Phase)
        {
        case 0:
            if (!P.Idle || !P.Bodies) return false;
            T->Labels=P.Labels;
            AuditResources(P.Safe);
            T->Last=P.Safe;
            TestTrue(TEXT("Old lease rejected"),!Stream->Register({Kind::AI,21,West,P.Safe-1,false}));
            Stream->DelayCompletion(15);
            Demand(Kind::AI,Summit,false);
            break;
        case 1:
            if (!P.Pending || P.Safe==T->Last) return false;
            TestFalse(TEXT("Lookahead cannot stall the clock"),P.Waiting);
            Stream->Release(Kind::AI,21);
            Demand(Kind::Toss,West,true);
            T->Last=P.Safe;
            break;
        case 2:
            if (!P.Waiting) return false;
            T->Last=P.Safe;
            T->Frame=GFrameCounter;
            break;
        case 3:
            if (P.Waiting)
            {
                TestEqual(TEXT("All steps frozen"),P.Safe,T->Last);
                ++T->Wait;
                return false;
            }
            if (!P.Idle) return false;
            TestTrue(TEXT("Delayed task discarded before turn"),P.Discarded>0 && T->Wait>1 &&
                GFrameCounter>T->Frame+1 && View.Support(Turn).Status==RideQuery::EStatus::Ready &&
                View.Support(Far).Status==RideQuery::EStatus::Missing);
            Stream->Release(Kind::Toss,21);
            Stream->DelayCompletion(5);
            Stream->InjectMiss(Summit);
            T->Last=P.Safe;
            break;
        case 4:
            if (!P.Rollbacks) return false;
            TestTrue(TEXT("Late failure after interactions"),P.Rollbacks==1 && P.Waiting &&
                View.Support(Far).Status==RideQuery::EStatus::Missing);
            T->Last=P.Safe;
            break;
        case 5:
            if (P.Waiting)
            {
                TestEqual(TEXT("Rejected step still pending"),P.Safe,T->Last);
                return false;
            }
            if (!P.Idle) return false;
            TestTrue(TEXT("Late page loaded before retry"),P.Safe>T->Last && P.Rollbacks==1 &&
                View.Support(Far).Hits.Num()==1);
            break;
        case 6:
            if (FRideStreaming::Covers(Summit) || !P.Idle) return false;
            TestEqual(TEXT("Released instance map"),P.Labels,T->Labels);
            AuditResources(P.Safe);
            if (++T->Loop==5)
            {
                UE_LOG(LogTemp,Display,TEXT("StreamCycle PASS visits=%d labels=%d discarded=%d rollbacks=%d wait=%d safe=%llu"),
                    T->Loop,P.Labels,P.Discarded,P.Rollbacks,T->Wait,P.Safe);
                return true;
            }
            Stream->DelayCompletion(5);
            Demand(Kind::Detached,Summit,true);
            break;
        case 7:
            if (!P.Idle || !FRideStreaming::Covers(Summit)) return false;
            TestTrue(TEXT("Reentry mappings and proxy precede physics"),P.Labels>T->Labels &&
                P.Visible==P.Bodies && View.Support(Far).Hits.Num()==1);
            Stream->Release(Kind::Detached,21);
            T->Phase=6;
            return false;
        }
        ++T->Phase;
        return false;
    })));
    return true;
}
#endif
