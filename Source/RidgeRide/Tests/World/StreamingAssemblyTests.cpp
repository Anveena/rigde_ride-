#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Simulation/Common/RideUnits.h"
#include "Launch/RidgeLaunch.h"
#include "World/Collision/WorldQuery.h"
#include "World/Protocol/RuntimeMessages.h"
#include "World/Protocol/SpatialAssembly.h"

namespace
{
    bool SameStreamingFacts(const RideQuery::FResult& Local,const RideQuery::FResult& All)
    {
        if (Local.World!=All.World || Local.Status!=RideQuery::EStatus::Ready || Local.Status!=All.Status ||
            Local.Hits.Num()!=All.Hits.Num()) return false;
        for (int32 I=0;I<Local.Hits.Num();++I)
        {
            const auto& A=Local.Hits[I];
            const auto& B=All.Hits[I];
            if (A.Id!=B.Id || A.Part!=B.Part || A.Face!=B.Face || A.Layer!=B.Layer ||
                A.Uses!=B.Uses || A.Material!=B.Material || A.Time!=B.Time ||
                A.Point!=B.Point || A.Normal!=B.Normal) return false;
        }
        return true;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamingAssemblyTest,"RidgeStreaming.Assembly",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamingAssemblyTest::RunTest(const FString&)
{
    using WorldMessages::FAssembly;
    using RideQuery::EUse;
    // Fresh directory for cache accounting, independent of live frame timing.
    WorldMessages::FCatalog Catalog;
    const FString Folder=FPaths::ProjectDir()/TEXT("Maps");
    FString Error;
    if (!Catalog.Load(Folder,false,Error)) { AddError(Error); return false; }
    auto* Entry=Catalog.Scenes.FindByPredicate([](const WorldMessages::FScene& S){return S.Id==FRidgeLaunch::Get().Scene;});
    if (!Entry || !Catalog.ReadWorld(Folder,*Entry,Error) || !Entry->World.Partition)
    {
        AddError(TEXT("Expected G19 partition fixture ")+Error);
        return false;
    }
    const auto& Store=*Entry->World.Partition;
    const auto& Base=Entry->World.Contacts;
    const FBox Local(FVector(-3400.,-3400.,-4000000.),FVector(3400.,3400.,4000000.));
    const FBox Full(FVector(-4000000.),FVector(4000000.));
    auto Load=[&](FAssembly& A,const FBox& Region,const TCHAR* Tag)
    {
        A.Boxes.Add(Region);
        const double Start=FPlatformTime::Seconds();
        if (!A.Load(Store,Base,Error)) { AddError(Error); return false; }
        const double Ms=(FPlatformTime::Seconds()-Start)*1000.;
        int64 Read=0,Resident=0;
        for (const auto& Layer : A.Layers)
        {
            Read+=Layer.ReadBytes;
            Resident+=Layer.ResidentBytes;
        }
        UE_LOG(LogTemp,Display,TEXT("StreamAssembly case=%s ms=%.6f pages=%d hits=%lld read=%lld bytes=%lld shared=%lld panel=%lld graphics=%lld definitions=%d labels=%d bodies=%d visuals=%d samples=%d"),
            Tag,Ms,A.Pages.Num(),A.SharedHits,Read,A.Bytes,A.SharedBytes,A.PanelBytes,A.GraphicsBytes,
            A.Definitions,A.Scene.Instances.Num(),A.Scene.Bodies.Num(),A.Visuals.Num(),A.Samples.Num());
        return Resident==A.Bytes && A.Bytes>0;
    };
    // Counts from partition_fixture.source() and the independent vertex/AABB oracle.
    int64 FullBytes=0;
    TWeakPtr<const WorldMessages::FDecodedPage> Weak;
    {
        FAssembly All;
        if (!Load(All,Full,TEXT("Full")) || !TestTrue(TEXT("Eight layers and unique G19 identities"),
            All.Scene.Instances.Num()==2361 && All.Scene.Bodies.Num()==2363 && All.Visuals.Num()==2368 &&
            All.Samples.Num()==5 && !All.SharedHits)) return false;
        for (int32 I=1;I<=8;++I) if (All.Layers[I].Items<=0 || All.Layers[I].ReadBytes<=0) return false;
        FullBytes=All.Bytes;
        Weak=All.Pages.CreateConstIterator().Value();
        TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&All.Scene);
        FBikeSimulation Bike;
        Bike.SetIdentity({101,1101,1,1});
        Bike.Start(0.,RideSurface::Start(0.));
        Bike.ApplyStart(ERideRig::Bike,FVector(0.,1550.,0.),0.,RideUnits::FromKmh(95.),0.);
        TArray<FBikeSimulation*> Solo{&Bike};
        FString Csv=TEXT("step,seat,index,x_cm,y_cm,z_cm,speed_cm_s,vz_cm_s,yaw_deg,grounded\n");
        for (int32 I=1;I<=480;++I)
        {
            Bike.AdvanceTo(I*FBikeSimulation::Step,FRideTuning{});
            FBikeInteractions::Resolve(Solo,{});
            const auto& S=Bike.GetState();
            Csv+=FString::Printf(TEXT("%d,1,%llu,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d\n"),
                I,Bike.GetStepIndex(),S.Position.X,S.Position.Y,S.Position.Z,S.Speed,S.VerticalSpeed,S.TravelYaw,int32(S.bGrounded));
        }
        if (!FFileHelper::SaveStringToFile(Csv,*(FPaths::ProjectSavedDir()/TEXT("whole.csv")),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    }
    if (!TestFalse(TEXT("Directory retains no data"),Weak.IsValid())) return false;
    {
        FAssembly Cold,Warm,Critical,Details;
        if (!Load(Cold,Local,TEXT("Local")) || !Load(Warm,Local,TEXT("Repeat"))) return false;
        if (!TestTrue(TEXT("No remote expansion or second read"),
            Cold.Bytes<FullBytes && Cold.Scene.Instances.Num()==310 && Cold.Scene.Bodies.Num()==313 &&
            Cold.Visuals.Num()==315 && Cold.Samples.Num()==3 && !Cold.SharedHits &&
            Warm.SharedHits==Cold.Pages.Num() && Warm.OverlapBytes(Cold)==Cold.SharedBytes &&
            Warm.Bytes==Cold.Bytes)) return false;
        for (const auto& Layer : Warm.Layers) if (Layer.ReadBytes || Layer.Pages) return false;
        Critical.CriticalOnly=true;
        Details.DetailOnly=true;
        if (!Load(Critical,Local,TEXT("Critical")) || !Load(Details,Local,TEXT("Detail"))) return false;
        if (!TestTrue(TEXT("Detail cannot add contacts"),
            Critical.Scene.Bodies.Num()==313 && Critical.Visuals.Num()==313 &&
            Details.Scene.Bodies.IsEmpty() && Details.Visuals.Num()==2)) return false;
        for (const auto& B : Critical.Scene.Bodies)
        {
            const auto* V=Critical.Visuals.FindByPredicate([&](const FWorldVisual& X)
            {
                return X.Id==B.Id && X.Part==B.PartId;
            });
            if (!V || V->Panel.Points!=B.Points || V->Panel.Indices!=B.Indices) return false;
        }
        FAssembly Limited,Cancelled;
        Limited.Budget=1024;
        Limited.Boxes.Add(Local);
        Cancelled.Boxes.Add(Local);
        Cancelled.Cancelled=MakeShared<std::atomic<bool>>(true);
        if (!TestTrue(TEXT("Required data cannot fit"),!Limited.Load(Store,Base,Error) && Error.Contains(TEXT("budget"))) ||
            !TestTrue(TEXT("Cancel before read"),!Cancelled.Load(Store,Base,Error) && Error.Contains(TEXT("cancelled")) &&
                Cancelled.Pages.IsEmpty())) return false;
    }

    // Explore disjoint columns through 2,048 distinct instance names. Only
    // one region may own data. Returning to the origin must perform fresh I/O.
    auto CountNames=[](){return FName::GetNumAnsiNames()+FName::GetNumWideNames();};
    const int32 Before=CountNames();
    TSet<uint64> Visited;
    for (int32 Column=0;Column<16;++Column)
    {
        FAssembly Strip;
        const double X=3980000.125+Column*1000.;
        if (!Load(Strip,FBox(FVector(X-90.,-3608100.,-4000000.),FVector(X+840.,-3599800.,4000000.)),TEXT("Explore"))) return false;
        if (Strip.Scene.Instances.Num()!=128 || Strip.SharedHits) return false;
        for (const auto& Pair : Strip.Scene.Instances) Visited.Add(Pair.Key);
        Weak=Strip.Pages.CreateConstIterator().Value();
    }
    const int32 Growth=CountNames()-Before;
    UE_LOG(LogTemp,Display,TEXT("StreamExplore unique=%d names=%d"),Visited.Num(),Growth);
    if (!TestTrue(TEXT("No lingering data or names"),Visited.Num()==2048 && !Growth && !Weak.IsValid())) return false;
    FAssembly Return;
    if (!Load(Return,Local,TEXT("Return")) || Return.SharedHits || Return.Scene.Instances.Num()!=310) return false;

    // The installed streaming view must agree with direct, whole-file G20
    // queries at every step. No test scene override or rebinding is used.
    auto Live=RideQuery::FQuery::Current();
    auto Whole=Live;
    Whole.Offline=true;
    Whole.Exhaustive=true;
    if (!TestTrue(TEXT("Out-of-range live query must wait"),
        Live.Support({3980000.125,-3610000.25,240.}).Status==RideQuery::EStatus::Missing)) return false;
    constexpr double Stride=25000./3.6/120.;
    for (int32 Step=0;Step<12;++Step)
    {
        const double X=(Step-6)*Stride;
        const FVector P(X,1550.,30.),Start(X,1700.,92.),End(X+Stride,1900.,92.);
        if (!TestTrue(FString::Printf(TEXT("Reference step %d"),Step),
            SameStreamingFacts(Live.Support(P),Whole.Support(P)) &&
            SameStreamingFacts(Live.Sweep(Start,End,{0.,0.,30.},4.,EUse::All),
                               Whole.Sweep(Start,End,{0.,0.,30.},4.,EUse::All)) &&
            SameStreamingFacts(Live.Safe({X,0.,30.},36.,1000.,20.,60.),
                               Whole.Safe({X,0.,30.},36.,1000.,20.,60.)))) return false;
    }
    const FVector Tree(-1300.25,-1234.125,100.),Span(100.,0.,0.);
    const FBox Search(FVector(-1550.,-1500.,-1000.),FVector(1250.,2400.,1100.));
    auto Bridge=[](const RideQuery::FQuery& Q)
    {
        return Q.Sweep({0.,0.,450.},{0.,0.,50.},{1100.,0.,0.},10.,EUse::All);
    };
    if (!TestTrue(TEXT("All G20 hit facts including subparts and labels"),
        Bridge(Live).Hits.Num()==4 && SameStreamingFacts(Bridge(Live),Bridge(Whole)) &&
        SameStreamingFacts(Live.Nearby(Search,EUse::All),Whole.Nearby(Search,EUse::All)) &&
        SameStreamingFacts(Live.Occlusion(Tree-Span,Tree+Span),Whole.Occlusion(Tree-Span,Tree+Span)) &&
        SameStreamingFacts(Live.Overlap({1050.,0.,150.},{0.,0.,0.},1.,EUse::Block),
                           Whole.Overlap({1050.,0.,150.},{0.,0.,0.},1.,EUse::Block)))) return false;
    UE_LOG(LogTemp,Display,TEXT("StreamParity steps=12 pairs=40"));
    return true;
}
#endif
