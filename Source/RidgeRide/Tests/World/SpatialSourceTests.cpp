#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Launch/RidgeLaunch.h"
#include "Player/Camera/RideCamera.h"
#include "World/Collision/WorldQuery.h"
#include "World/Collision/ContactIdentity.h"
#include "World/Protocol/ObjectAssembly.h"
#include "World/Terrain/MountainData.h"

namespace
{
    using namespace RideQuery;
    bool EqualQuery(const FResult& A,const FResult& B)
    {
        if (A.World!=B.World || A.Status!=EStatus::Ready || A.Status!=B.Status || A.Hits.Num()!=B.Hits.Num()) return false;
        for (int32 I=0;I<A.Hits.Num();++I)
        {
            const auto& X=A.Hits[I];
            const auto& Y=B.Hits[I];
            if (X.Id!=Y.Id || X.Part!=Y.Part || X.Face!=Y.Face || X.Layer!=Y.Layer || X.Material!=Y.Material ||
                X.Time!=Y.Time || X.Uses!=Y.Uses || X.Point!=Y.Point || X.Normal!=Y.Normal) return false;
        }
        return true;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialCameraTest,"RidgeRide.Spatial.Camera",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSpatialCameraTest::RunTest(const FString&)
{
    using namespace RideQuery;
    const int32 Seats=GEngine->GameViewport->GetWorld()->GetGameInstance()->GetNumLocalPlayers();
    if (!TestTrue(TEXT("Live seats"),Seats>0 && Seats==FRidgeLaunch::Get().Quick)) return false;
    const auto Q=FQuery::Current();
    auto Whole=Q;
    Whole.Exhaustive=true;
    for (int32 Seat=0;Seat<Seats;++Seat)
    {
        const FVector Arm(600.,0.,0.);
        const FVector Focus(1900.,Seat ? -1100. : 1100.,80.);
        const auto R=Q.Occlusion(Focus,Focus+Arm);
        const double Limit=RideSurface::ClearCamera(Focus,Arm);
        const auto Old=FRideWorld::Get().Contacts.Sweep(Focus,Focus+Arm,1.);
        if (!TestTrue(TEXT("Independent boom obstacle"),R.Hits.Num()==1 && EqualQuery(R,Whole.Occlusion(Focus,Focus+Arm)) &&
            Old.Body!=INDEX_NONE && FRideWorld::Get().Contacts.Bodies[Old.Body].Id==R.Hits[0].Id &&
            FMath::Abs(Old.Time+1./600.-R.Hits[0].Time)<1.e-8 &&
            Limit==FMath::Max(.32,R.Hits[0].Time-.15) && Limit<1. &&
            RideCamera::ClearArm(Focus,Arm).Equals(Arm*Limit,1.e-8))) return false;
        const FVector Clear=Focus+FVector(0.,400.,0.);
        TestEqual(TEXT("Adjacent clear arm"),RideSurface::ClearCamera(Clear,Arm),1.);
        TestEqual(TEXT("Same result after other view"),RideSurface::ClearCamera(Focus,Arm),Limit);
        AddInfo(FString::Printf(TEXT("SpatialCamera seats=%d seat=%d id=%llu t=%.12g limit=%.12g"),
            Seats,Seat+1,R.Hits[0].Id,R.Hits[0].Time,Limit));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialMountainTest,"RidgeRide.Spatial.Mountain",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSpatialMountainTest::RunTest(const FString&)
{
    using namespace RideQuery;
    const auto Q=FQuery::Current();
    auto Whole=Q;
    Whole.Exhaustive=true;
    const auto& Map=MountainMap::Data();
    if (Map.Trees.IsEmpty() || !Map.Contact.DataCRC) return false;
    // Independently decoded TRL and RCL triangles, one on either side of the max operation.
    const FVector Positions[]={{420542.013888889,-196274.652777778,-78840.984375},
        {420503.125,-196294.097222222,-78892.8611111111}};
    const FVector Normals[]={{-.158303571428571,-.307767857142857,1.},{-.114285714285714,-.422857142857143,1.}};
    for (int32 I=0;I<2;++I)
    {
        const FVector P=Positions[I], Lift(0.,0.,120.);
        const auto R=Q.Support(P);
        const auto Ray=Q.Ray(P+Lift,P-Lift,EUse::Ride);
        const auto Legacy=RideSurface::Support(P);
        if (!TestTrue(TEXT("Cutbank ray, old contact and support"),R.Hits.Num()==1 && Ray.Hits.Num()==1 &&
            R.Hits[0].Layer==ELayer::Road && Ray.Hits[0].Layer==ELayer::Road && R.Hits[0].Point.Z==Legacy.Height &&
            R.Hits[0].Point.Equals(P,1.e-6) && Ray.Hits[0].Point.Equals(P,1.e-6) &&
            Ray.Hits[0].Normal.Equals(Normals[I].GetSafeNormal(),1.e-7) &&
            R.Hits[0].Normal.Equals(Ray.Hits[0].Normal,1.e-7) && R.Hits[0].Material==RideSurface::Properties(P).Name &&
            R.Hits[0].Material==Ray.Hits[0].Material)) return false;
        AddInfo(FString::Printf(TEXT("SpatialRoad sample=%d z=%.12f t=%.12g material=%s"),I,Legacy.Height,
            Ray.Hits[0].Time,*R.Hits[0].Material.ToString()));
    }
    const FVector Base=Map.Trees[0], Mid=Base+FVector(0.,0.,100.), Span(100.,0.,0.);
    const auto Key=FContactIdentity::TreeKey(Base);
    const auto Ray=Q.Occlusion(Mid-Span,Mid+Span,2.);
    const auto* Tree=Ray.Hits.FindByPredicate([&](const FHit& H){return H.Id==Key.Key && H.Part==Key.Value;});
    TArray<FRideCapsule> Posts;
    RideSurface::Nearby(Mid,Posts);
    if (!TestTrue(TEXT("Legacy tree with G17 identity"),Tree && Tree->Layer==ELayer::Vegetation &&
        Tree->Material==FName(TEXT("Wood")) && FMath::Abs(Tree->Time-.4)<1.e-8 &&
        Tree->Normal.Equals(-FVector::ForwardVector) && EqualQuery(Ray,Whole.Occlusion(Mid-Span,Mid+Span,2.)) &&
        Posts.ContainsByPredicate([&](const FRideCapsule& C){return C.Start==Base-FVector(0.,0.,65.);}) &&
        RideSurface::ClearCamera(Mid-Span,Span*2.)==MountainMap::ClearCamera(Mid-Span,Span*2.) &&
        RideSurface::ClearCamera(Mid-Span,Span*2.)<1.)) return false;
    // Republish this legacy key as a migrated component alongside its original.
    FContactScene Scene;
    Scene.Materials=FRideWorld::Get().Contacts.Materials;
    FContactBody Wall;
    Wall.Id=Key.Key;
    Wall.PartId=Key.Value;
    Wall.Role=EContactRole::Solid;
    Wall.Points={Mid+FVector(-18.,-40.,-40.),Mid+FVector(-18.,40.,-40.),Mid+FVector(-18.,0.,40.)};
    Wall.Indices={0,1,2};
    for (auto P : Wall.Points) Wall.Bounds+=P;
    if (!Scene.AddBody(MoveTemp(Wall))) return false;
    TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&Scene);
    const auto Mixed=Q.Occlusion(Mid-Span,Mid+Span,2.);
    int32 Found=0;
    for (const auto& H : Mixed.Hits) Found+=H.Id==Key.Key && H.Part==Key.Value;
    return TestTrue(TEXT("One hit across legacy and migrated sources"),Found==1 &&
        EqualQuery(Mixed,Whole.Occlusion(Mid-Span,Mid+Span,2.)));
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialPagesTest,"RidgeRide.Spatial.Pages",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSpatialPagesTest::RunTest(const FString&)
{
    using namespace RideQuery;
    using ObjectAssembly::StableId;
    if (!FRideWorld::Get().Partition) return false;
    auto Q=FQuery::Current();
    Q.Offline=true;
    auto Whole=Q;
    Whole.Exhaustive=true;
    auto Across=[](const FQuery& View)
    {
        return View.Sweep({0.,0.,450.},{0.,0.,50.},{1100.,0.,0.},10.,EUse::All);
    };
    const auto First=Across(Q);
    if (!TestTrue(TEXT("All four bridge components"),First.Hits.Num()==4 && EqualQuery(First,Across(Whole)))) return false;
    for (const auto& H : First.Hits)
    {
        const bool Deck=H.Part==StableId("Deck"), Beam=H.Part==StableId("Girder");
        const bool Pier=H.Part==StableId("WestPier") || H.Part==StableId("EastPier");
        const double Height=Deck ? 360. : Beam ? 354. : 332.;
        AddInfo(FString::Printf(TEXT("SpatialBridge id=%llu part=%llu face=%d t=%.17g z=%.12g normal=%s"),
            H.Id,H.Part,H.Face,H.Time,H.Point.Z,*H.Normal.ToString()));
        // At x=-1100 the cap also touches the last ramp triangle (1).
        // Its top edge ties with the first horizontal triangle (2).
        if (!TestTrue(TEXT("Bridge analytic top"),(Deck||Beam||Pier) && H.Id==StableId("BridgeA") &&
            H.Layer==ELayer::Object && H.Material==FName(TEXT("Wood")) && H.Face==(Deck ? 1 : 2) &&
            H.Normal.Equals(FVector::UpVector) && FMath::Abs(H.Point.Z-Height)<1.e-7 &&
            FMath::Abs(H.Time-(440.-Height)/400.)<1.e-9)) return false;
    }
    const auto Interior=Q.Sweep({0.,0.,450.},{0.,0.,50.},{1090.,0.,0.},10.,EUse::All);
    if (!TestTrue(TEXT("Inside flat deck"),Interior.Hits.Num()==4 && Interior.Hits[0].Part==StableId("Deck") &&
        Interior.Hits[0].Face==2 && Interior.Hits[0].Normal.Equals(FVector::UpVector) &&
        FMath::Abs(Interior.Hits[0].Time-.2)<1.e-9)) return false;
    const auto PierInside=Q.Overlap({1050.,0.,150.},FVector::ZeroVector,1.,EUse::Block);
    if (!TestTrue(TEXT("Fully enclosed inside a pier"),PierInside.Hits.Num()==1 && PierInside.Hits[0].Time==0. &&
        PierInside.Hits[0].Part==StableId("EastPier"))) return false;
    for (double X : {-31000.,-1000.,0.,1000.,31000.})
    {
        const auto Long=Q.Support({X,1550.,10.});
        const auto Rail=Q.Ray({X,1800.,200.},{X,1800.,60.},EUse::Block);
        if (!TestTrue(TEXT("Road and guard beyond anchor"),Long.Hits.Num()==1 &&
            Long.Hits[0].Layer==ELayer::Road && Long.Hits[0].Part==StableId("Pavement") &&
            FMath::Abs(Long.Hits[0].Point.Z-2.125)<1.e-8 && Long.Hits[0].Material==FName(TEXT("Fast")) &&
            EqualQuery(Long,Whole.Support({X,1550.,10.})) && Rail.Hits.Num()==1 && Rail.Hits[0].Part==StableId("Guard") &&
            FMath::Abs(Rail.Hits[0].Time-108./140.)<1.e-8 &&
            EqualQuery(Rail,Whole.Ray({X,1800.,200.},{X,1800.,60.},EUse::Block)))) return false;
    }
    const auto Lower=Q.Support({0.,0.,30.}),Upper=Q.Support({0.,0.,350.});
    if (!TestTrue(TEXT("Layered deck and ground seam"),Lower.Hits.Num()==1 && Upper.Hits.Num()==1 &&
        Lower.Hits[0].Layer==ELayer::Surface && Lower.Hits[0].Point.Z==5.125 &&
        Lower.Hits[0].Material==FName(TEXT("Gravel")) && Upper.Hits[0].Part==StableId("Deck") &&
        Upper.Hits[0].Point.Z==360. && EqualQuery(Lower,Whole.Support({0.,0.,30.})))) return false;
    const FVector P(-1300.25,-1234.125,100.),D(100.,0.,0.);
    const auto Trunk=Q.Ray(P-D,P+D,EUse::Block);
    if (!TestTrue(TEXT("Rotated vegetation"),Trunk.Hits.Num()==1 && Trunk.Hits[0].Layer==ELayer::Vegetation &&
        Trunk.Hits[0].Part==StableId("Trunk") && EqualQuery(Trunk,Whole.Ray(P-D,P+D,EUse::Block)))) return false;
    return TestTrue(TEXT("Release region, visit far region, reload identical hits"),
        Q.Support({3980000.125,-3610000.25,240.}).Hits.Num()==1 && EqualQuery(First,Across(Q)));
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialUnavailableTest,"RidgeRide.Spatial.Unavailable",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSpatialUnavailableTest::RunTest(const FString&)
{
    using namespace RideQuery;
    if (!FRideWorld::Get().Partition) return false;
    auto Q=FQuery::Current();
    Q.Offline=true;
    const auto R=Q.Support({0.,0.,30.});
    const auto Empty=Q.Ray({-99500.,-99500.,10.},{-99500.,-99500.,1.},EUse::Block);
    AddInfo(TEXT("SpatialUnavailable ")+R.Error);
    return TestTrue(TEXT("Failed page never publishes base or partial hits"),
        R.Status==EStatus::Missing && R.Hits.IsEmpty() && !R.Error.IsEmpty() &&
        Empty.Status==EStatus::Ready && Empty.Hits.IsEmpty());
}
#endif
