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
            Demand(Kind::Camera,West,false);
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
            Stream->Release(Kind::Camera,21);
            Stream->DelayCompletion(5);
            Stream->InjectMiss(Summit);
            Demand(Kind::Camera,Summit,false);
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
            Stream->Release(Kind::Camera,21);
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
            Demand(Kind::Camera,Summit,false);
            break;
        case 7:
            if (!P.Idle || !FRideStreaming::Covers(Summit)) return false;
            TestTrue(TEXT("Reentry mappings and proxy precede physics"),P.Labels>T->Labels &&
                P.Visible==P.Bodies && View.Support(Far).Hits.Num()==1);
            Stream->Release(Kind::Detached,21);
            Stream->Release(Kind::Camera,21);
            T->Phase=6;
            return false;
        }
        ++T->Phase;
        return false;
    })));
    return true;
}

// Read-only lookahead and two independently expiring owners of the same page.
// A camera moves to an unoccupied tile, followed by a swept projectile and a
// dismounted rider. Neither local rider ever enters that tile.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamDemand,"RidgeStreaming.Demand",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamDemand::RunTest(const FString&)
{
    auto* Mode=GEngine->GameViewport->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!Mode || !Mode->Streaming || Mode->Riders.Num()!=2) return false;
    using Kind=FRideStreaming::ESource;
    const auto Stream=Mode->Streaming;
    const FVector Centre(3980000.125,-3610000.25,300.);
    const FBox West=FBox(Centre-FVector(800.,0.,0.),Centre).ExpandBy(150.);
    const FBox East=FBox(Centre,Centre+FVector(800.,0.,0.)).ExpandBy(150.);
    struct FTrial
    {
        double Start=FPlatformTime::Seconds();
        uint64 Since=0,Until=0;
        int32 Phase=0,Initial=0,Visible=0;
    };
    const auto T=MakeShared<FTrial>();
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        const auto P=Stream->Inspect();
        auto Query=RideQuery::FQuery::Current();
        Query.Speculative=true;
        const auto Read=Query.Support(Centre);
        if (P.Waiting || P.Safe!=Mode->Clock.StepIndex() || FPlatformTime::Seconds()-T->Start>30.)
        {
            AddError(FString::Printf(TEXT("Demand phase=%d safe=%llu blocked=%d"),T->Phase,P.Safe,int32(P.Waiting)));
            return true;
        }
        auto Missing=[&](){return Read.Status==RideQuery::EStatus::Missing && Read.Hits.IsEmpty();};
        auto Hit=[&](){return Read.Status==RideQuery::EStatus::Ready && Read.Hits.Num()==1 && Read.Hits[0].Id;};
        switch (T->Phase)
        {
        case 0:
            if (!P.Idle || !P.Safe) return false;
            T->Since=P.Safe;
            T->Initial=P.Labels;
            T->Visible=P.Visible;
            Stream->DelayCompletion(14);
            TestTrue(TEXT("Missing is not empty space"),Missing() &&
                !Stream->Register({Kind::AI,42,East,P.Safe+300,true}) &&
                Stream->Register({Kind::AI,42,East,P.Safe+600,false}));
            break;
        case 1:
            if (!P.Pending || P.Safe==T->Since) return false;
            TestTrue(TEXT("Late read-only request"),Missing());
            Stream->Release(Kind::AI,42);
            break;
        case 2:
            if (!P.Idle) return false;
            TestTrue(TEXT("Cancelled lookahead never published"),P.Discarded>0 && Missing());
            TestTrue(TEXT("Review camera"),Stream->Register({Kind::Camera,1,West+East,P.Safe+600,false}));
            break;
        case 3:
        {
            if (!P.Idle || !Hit()) return false;
            TestTrue(TEXT("Remote review visible"),P.Visible>T->Visible);
            const FVector Limit(Centre.X,Centre.Y,3999935.);
            Stream->InjectMiss(FBox(Limit,Limit).ExpandBy(200.));
            TestTrue(TEXT("Off-seat projectile"),Stream->Register({Kind::Toss,71,West,P.Safe+240,true}));
            TestTrue(TEXT("Detached rider"),Stream->Register({Kind::Detached,72,East,P.Safe+180,true}));
            T->Until=P.Safe+180;
            Stream->Release(Kind::Camera,1);
            break;
        }
        case 4:
            TestTrue(TEXT("Swept path retained"),Hit() && FRideStreaming::Covers(West+East));
            if (P.Safe+120<T->Until || !P.Idle || P.Visible!=T->Visible) return false;
            TestTrue(TEXT("Only remote contacts retained"),P.Bodies>P.Visible && P.Safe<T->Until);
            TestEqual(TEXT("Bounded sweep never rolled back"),P.Rollbacks,0);
            TestTrue(TEXT("Projectile moved to other half"),Stream->Register({Kind::Toss,71,East,P.Safe+10,true}));
            break;
        case 5:
            if (P.Safe<=T->Until)
            {
                TestTrue(TEXT("Last owner retains through expiry"),Hit() && FRideStreaming::Covers(East));
                return false;
            }
            if (!Missing() || !P.Idle) return false;
            TestEqual(TEXT("Released after last reference"),P.Labels,T->Initial);
            UE_LOG(LogTemp,Display,TEXT("StreamDemand PASS start=%llu through=%llu end=%llu discarded=%d labels=%d"),
                T->Since,T->Until,P.Safe,P.Discarded,P.Labels);
            return true;
        }
        ++T->Phase;
        return false;
    })));
    return true;
}
#endif
