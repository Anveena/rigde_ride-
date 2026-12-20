#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "World/Collision/WorldQuery.h"
#include "World/Collision/QueryGeometry.h"
#include "World/Terrain/WorldDefinition.h"

namespace
{
    // Centimetres on the CollisionLab flat profile. The expected times below
    // come from plane equations, independent of the triangle sweep algorithm.
    bool QueryFixture(FContactScene& Scene,bool Reverse)
    {
        Scene.Materials=FRideWorld::Get().Contacts.Materials;
        TArray<FContactBody> Rows;
        auto Sheet=[&](uint64 Id,uint64 Part,const TCHAR* Material,FVector A,FVector U,FVector V,
                       EContactRole Role=EContactRole::Solid)
        {
            auto& B=Rows.AddDefaulted_GetRef();
            B.Id=Id;
            B.PartId=Part;
            B.Material=Scene.Materials.IndexOfByPredicate([&](const auto& M){return M.Name==FName(Material);});
            B.Role=Role;
            B.Points={A,A+U,A+U+V,A+V};
            B.Indices={0,1,2,0,2,3};
        };
        // At x=0 the tops of the piers and beam and the deck share z=320.
        for (int32 Lane : {-1,1})
        {
            Sheet(10,Lane<0?1:2,TEXT("Granite"),{0.,Lane*200.-30.,0.},{0.,0.,320.},{0.,60.,0.});
            Sheet(20,Lane<0?1:2,TEXT("Granite"),{1000.,Lane*90.,0.},{700.,0.,0.},{0.,0.,190.});
        }
        Sheet(10,3,TEXT("Earth"),{0.,-400.,280.},{0.,0.,40.},{0.,800.,0.});
        Sheet(10,4,TEXT("Wood"),{0.,-400.,320.},{900.,0.,0.},{0.,800.,0.},EContactRole::Support);
        Sheet(20,3,TEXT("Wood"),{1000.,-90.,190.},{0.,180.,0.},{700.,0.,0.});
        // Zero-thickness sheets meet on the grid boundary, then a 12 cm wide
        // diagonal guard at x=2100+y/2. IDs deliberately oppose travel order.
        Sheet(32,1,TEXT("Wood"),{2000.,-100.,0.},{0.,0.,160.},{0.,100.,0.});
        Sheet(31,1,TEXT("Granite"),{2000.,0.,0.},{0.,0.,160.},{0.,100.,0.});
        Sheet(30,1,TEXT("Earth"),{2097.,-6.,30.},{0.,0.,70.},{6.,12.,0.});
        Sheet(40,1,TEXT("TallGrass"),{3000.,-50.,0.},{100.,0.,0.},{0.,100.,0.},EContactRole::Volume);
        auto& Grass=Rows.Last();
        Grass.Points.Swap(2,3);
        Grass.Points.Append({{3000.,-50.,70.},{3100.,-50.,70.},{3000.,50.,70.},{3100.,50.,70.}});
        Grass.Indices={0,4,6,0,6,2,1,3,7,1,7,5,0,1,5,0,5,4,2,6,7,2,7,3,0,2,3,0,3,1,4,5,7,4,7,6};
        Sheet(50,1,TEXT("Wood"),{4500.,500.,0.},{22000.,0.,0.},{0.,0.,120.});
        // Three equal-height surfaces with different properties, one tilted.
        Sheet(60,1,TEXT("Wood"),{5000.,-100.,100.},{200.,0.,0.},{0.,200.,0.},EContactRole::Support);
        Sheet(60,2,TEXT("Earth"),{5000.,-100.,90.},{200.,0.,20.},{0.,200.,0.},EContactRole::Support);
        Sheet(61,1,TEXT("Granite"),{5000.,-100.,100.},{200.,0.,0.},{0.,200.,0.},EContactRole::Support);
        // One component spans two storeys. Both triangles touch a stationary
        // capsule at t=0. The floor cannot hide its own low ceiling.
        Sheet(70,1,TEXT("Wood"),{5500.,-100.,20.},{200.,0.,0.},{0.,200.,0.},EContactRole::Support);
        auto& Storeys=Rows.Last();
        for (int32 I=0;I<4;++I) Storeys.Points.Add(Storeys.Points[I]+FVector(0.,0.,110.));
        Storeys.Indices.Append({4,5,6,4,6,7});
        Sheet(71,1,TEXT("Wood"),{5800.,-100.,20.},{100.,0.,0.},{0.,200.,0.},EContactRole::Support);
        Sheet(72,1,TEXT("Wood"),{5900.,-100.,20.},{100.,0.,0.},{0.,200.,0.},EContactRole::Support);
        for (int32 I=0;I<Rows.Num();++I)
        {
            auto& B=Rows[Reverse?Rows.Num()-1-I:I];
            for (const auto& P : B.Points) B.Bounds+=P;
            if (B.Material==INDEX_NONE || !Scene.AddBody(MoveTemp(B))) return false;
        }
        return true;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideWorldQueryTest,"RidgeRide.Spatial.Query",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideWorldQueryTest::RunTest(const FString&)
{
    using namespace RideQuery;
    const auto Zero=FVector::ZeroVector,Up=FVector::UpVector,West=-FVector::ForwardVector;
    RideQuery::FContact Shaft;
    if (!TestTrue(TEXT("Two capsule shafts, neither cap hits"),
        RideQuery::Capsule(Zero,{20.,0.,0.},{0.,0.,10.},1.,{10.,-5.,0.},{10.,5.,0.},2.,Shaft) &&
        FMath::Abs(Shaft.Time-.35)<1.e-9 && Shaft.Normal.Equals(West) && Shaft.Point.Equals({8.,0.,0.}))) return false;
    if (!TestEqual(TEXT("Run on CollisionLab flat profile"),RideSurface::Sample(0.,0.).Height,0.)) return false;
    TArray<FResult> Frozen;
    FContactScene Scene;
    TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&Scene);
    for (bool Reverse : {false,true})
    {
        const auto OldHandle=Scene.Handle(0);
        Scene=FContactScene();
        if (!TestTrue(TEXT("Unload before rebuild"),!Scene.Resolve(OldHandle) && QueryFixture(Scene,Reverse))) return false;
        const auto Indexed=FQuery::Current();
        if (!TestTrue(TEXT("Invalid extent, radius and safety envelope"),
            Indexed.Support(Zero,-1.).Status==EStatus::Invalid &&
            Indexed.Sweep(Zero,Up,Zero,-1.,EUse::Block).Status==EStatus::Invalid &&
            Indexed.Safe(Zero,5.,5.,20.,10.).Status==EStatus::Invalid)) return false;
        auto Whole=Indexed;
        Whole.Exhaustive=true;
        for (const auto& View : {Indexed,Whole})
        {
            const auto Low=View.Safe({5600.,0.,20.},10.,10.,20.,80.);
            const auto Seam=View.Safe({5900.,0.,20.},10.,10.,20.,80.);
            TestTrue(TEXT("A low ceiling in the floor component is unsafe"),Low.Status==EStatus::Ready && Low.Hits.IsEmpty());
            TestTrue(TEXT("Two tangent floor tiles leave clear headroom"),Seam.Status==EStatus::Ready &&
                Seam.Hits.Num()==1 && Seam.Hits[0].Id==71);
        }
        FResult Actual;
        int32 Row=0;
        auto Check=[&](const TCHAR* Label,int32 Count,auto Run)
        {
            Actual=Run(Indexed);
            auto Same=[&](const FResult& Ref)
            {
                if (!Indexed.World || Ref.World!=Indexed.World || Actual.World!=Indexed.World ||
                    Ref.Status!=EStatus::Ready || Actual.Status!=EStatus::Ready ||
                    Actual.Hits.Num()!=Count || Ref.Hits.Num()!=Count) return false;
                for (int32 I=0;I<Count;++I)
                {
                    const auto& A=Actual.Hits[I];
                    const auto& B=Ref.Hits[I];
                    if (A.Id!=B.Id || A.Part!=B.Part || A.Face!=B.Face || A.Material!=B.Material ||
                        A.Layer!=B.Layer || A.Uses!=B.Uses || A.Time!=B.Time || A.Point!=B.Point || A.Normal!=B.Normal)
                        return false;
                }
                return true;
            };
            UE_LOG(LogTemp,Display,TEXT("SpatialQuery reverse=%d row=%d case=%s status=%d hits=%d"),
                int32(Reverse),Row,Label,int32(Actual.Status),Actual.Hits.Num());
            for (const auto& H : Actual.Hits)
                UE_LOG(LogTemp,Display,TEXT("SpatialHit reverse=%d row=%d id=%llu part=%llu face=%d layer=%d uses=%d material=%s t=%.17g p=%.17g,%.17g,%.17g n=%.17g,%.17g,%.17g"),
                    int32(Reverse),Row,H.Id,H.Part,H.Face,int32(H.Layer),int32(H.Uses),*H.Material.ToString(),
                    H.Time,H.Point.X,H.Point.Y,H.Point.Z,H.Normal.X,H.Normal.Y,H.Normal.Z);
            if (!Same(Run(Whole)) || (Reverse && (!Frozen.IsValidIndex(Row) || !Same(Frozen[Row]))))
            {
                AddError(FString::Printf(TEXT("%s row=%d reverse=%d status=%d hits=%d expected=%d"),
                    Label,Row,int32(Reverse),int32(Actual.Status),Actual.Hits.Num(),Count));
                return false;
            }
            if (!Reverse) Frozen.Add(Actual);
            ++Row;
            return true;
        };
        auto Expect=[&](int32 I,uint64 Id,uint64 Part,const TCHAR* Material,double Time,FVector Normal,int32 Face=INDEX_NONE)
        {
            const auto& H=Actual.Hits[I];
            if (H.Id==Id && H.Part==Part && H.Layer==ELayer::Object && H.Material==FName(Material) &&
                (Face==INDEX_NONE || H.Face==Face) && FMath::Abs(H.Time-Time)<1.e-8 && H.Normal.Equals(Normal,1.e-7))
                return true;
            AddError(FString::Printf(TEXT("row=%d at=%d got %llu/%llu face=%d %s t=%.17g n=%s expected %llu/%llu face=%d %s t=%.17g n=%s"),
                Row-1,I,H.Id,H.Part,H.Face,*H.Material.ToString(),H.Time,*H.Normal.ToString(),
                Id,Part,Face,Material,Time,*Normal.ToString()));
            return false;
        };

        if (!Check(TEXT("under bridge"),1,[](const auto& Q){return Q.Support({120.,50.,10.});}) ||
            !TestTrue(TEXT("underpass remains at base"),Actual.Hits[0].Layer==ELayer::Terrain && Actual.Hits[0].Point.Z==0.) ||
            !Check(TEXT("deck"),1,[](const auto& Q){return Q.Support({120.,50.,300.},20.);}) ||
            !TestTrue(TEXT("reach inclusive"),Actual.Hits[0].Point.Z==320. && Actual.Hits[0].Part==4 &&
                Actual.Hits[0].Id==10 && Actual.Hits[0].Face==1 && Actual.Hits[0].Material==FName(TEXT("Wood"))) ||
            !Check(TEXT("all bridge parts"),4,[](const auto& Q)
                {return Q.Sweep({0.,0.,420.},{0.,0.,120.},{0.,250.,0.},10.,EUse::All);}) ||
            !Expect(0,10,1,TEXT("Granite"),.3,Up,0) || !Expect(1,10,2,TEXT("Granite"),.3,Up,0) ||
            !Expect(2,10,3,TEXT("Earth"),.3,Up,0) || !Expect(3,10,4,TEXT("Wood"),.3,Up,1)) return false;
        if (!Check(TEXT("capsule shaft through tunnel"),0,[](const auto& Q)
                {return Q.Sweep({900.,0.,90.},{1800.,0.,90.},{0.,0.,60.},20.,EUse::Block);}) ||
            !Check(TEXT("tunnel roof"),1,[](const auto& Q)
                {return Q.Sweep({1200.,0.,90.},{1200.,0.,190.},{0.,0.,60.},20.,EUse::Occlude);}) ||
            !Expect(0,20,3,TEXT("Wood"),.2,-Up,0) ||
            !Check(TEXT("tunnel overlap"),1,[](const auto& Q)
                {return Q.Overlap({1200.,80.,90.},{0.,0.,60.},20.,EUse::Block);}) ||
            !Expect(0,20,2,TEXT("Granite"),0.,-FVector::RightVector)) return false;
        // 250 km/h, one fixed step then an uninterrupted span of six steps.
        constexpr double Step=25000000./3600./120.;
        const FVector Start(1970.,0.,60.);
        const auto Diagonal=FVector(-1.,.5,0.).GetSafeNormal();
        for (int32 Steps : {1,6})
        for (double Radius : {0.,2.})
        {
            const double Travel=Step*Steps;
            if (!Check(TEXT("high speed seam"),Steps==1?2:3,[&](const auto& Q)
                    {return Q.Sweep(Start,Start+FVector(Travel,0.,0.),Zero,Radius,EUse::Block);}) ||
                !Expect(0,31,1,TEXT("Granite"),(30.-Radius)/Travel,West,0) ||
                !Expect(1,32,1,TEXT("Wood"),(30.-Radius)/Travel,West,1) ||
                (Steps>1 && !Expect(2,30,1,TEXT("Earth"),(130.-Radius*FMath::Sqrt(1.25))/Travel,Diagonal))) return false;
            const auto Legacy=Scene.Sweep(Start,Start+FVector(Travel,0.,0.),Radius);
            const auto& First=Actual.Hits[0];
            if (!TestTrue(TEXT("sphere solver at seam"),Scene.Bodies.IsValidIndex(Legacy.Body) &&
                Scene.Bodies[Legacy.Body].Id==First.Id && Scene.Bodies[Legacy.Body].PartId==First.Part &&
                FMath::Abs(Legacy.Time-First.Time)<1.e-8 && Legacy.Normal.Equals(First.Normal,1.e-7))) return false;
        }
        for (int32 Side : {-1,1})
        {
            const FVector Edge=Start+FVector(0.,Side*.01,0.);
            const FVector End=Edge+FVector(30.,0.,0.);
            if (!Check(TEXT("ray ends on seam"),1,[&](const auto& Q){return Q.Ray(Edge,End,EUse::Block);}) ||
                !Expect(0,Side>0?31:32,1,Side>0?TEXT("Granite"):TEXT("Wood"),1.,West)) return false;
        }
        // An oblique segment grazes the outer edge at its positive cap.
        // The closest point is (2000,100,120). Moving 0.01 cm out must miss.
        for (double Offset : {5.01,5.,4.})
        {
            const FVector A(1970.,130.+Offset,80.);
            if (!Check(TEXT("inclined cap at thin edge"),Offset>5.?0:1,[&](const auto& Q)
                {return Q.Sweep(A,A+FVector(Step,0.,0.),{3.,-30.,40.},5.,EUse::Block);})) return false;
            if (Offset>5.) continue;
            const double Lead=FMath::Sqrt(25.-Offset*Offset);
            if (!Expect(0,31,1,TEXT("Granite"),(27.-Lead)/Step,{-Lead/5.,Offset/5.,0.},1) ||
                !TestTrue(TEXT("edge contact position"),Actual.Hits[0].Point.Equals({2000.,100.,120.},1.e-7))) return false;
        }
        // Shaft against the top edge. The separating normal is orthogonal to
        // both the capsule and the edge. Neither cap has reached the sheet.
        if (!Check(TEXT("inclined shaft at thin edge"),1,[&](const auto& Q)
                {return Q.Sweep({1970.,50.,180.},{1970.+Step,50.,180.},{15.,30.,20.},5.,EUse::Block);}) ||
            !Expect(0,31,1,TEXT("Granite"),38.75/Step,{-.8,0.,.6},0) ||
            !TestTrue(TEXT("shaft contact position"),Actual.Hits[0].Point.Equals({2000.,24.5,160.},1.e-7))) return false;
        // Pass through the second obstacle alone in each direction.
        for (double Sign : {-1.,1.})
        {
            const FVector A(2100.-Sign*30.,0.,60.);
            if (!Check(TEXT("oblique guard"),1,[&](const auto& Q)
                    {return Q.Sweep(A,A+FVector(Sign*Step,0.,0.),{0.,0.,20.},2.,EUse::Block);}) ||
                !Expect(0,30,1,TEXT("Earth"),(30.-2.*FMath::Sqrt(1.25))/Step,Diagonal*Sign)) return false;
        }
        for (EUse Use : {EUse::Pass,EUse::Block,EUse::Occlude,EUse::Ride})
        {
            const bool Pass=Use==EUse::Pass;
            if (!Check(TEXT("grass filter"),Pass?1:0,[&](const auto& Q)
                    {return Q.Ray({2900.,0.,30.},{3200.,0.,30.},Use);}) ||
                (Pass && !Expect(0,40,1,TEXT("TallGrass"),1./3.,West))) return false;
            if (Pass)
            {
                FVolumeQuery Legacy;
                Scene.Volumes({2900.,0.,30.},{3200.,0.,30.},Legacy);
                if (!TestTrue(TEXT("grass entry vs drag integration"),Legacy.Spans.Num()==1 &&
                    Scene.Bodies[Legacy.Spans[0].Body].Id==Actual.Hits[0].Id &&
                    FMath::Abs(Legacy.Spans[0].Start-Actual.Hits[0].Time)<1.e-8)) return false;
            }
        }
        if (!Check(TEXT("inside grass"),1,[&](const auto& Q){return Q.Overlap({3050.,0.,30.},Zero,1.,EUse::Pass);}) ||
            !TestTrue(TEXT("volume interior"),Actual.Hits[0].Time==0. && Actual.Hits[0].Id==40)) return false;
        for (int32 X=4500;X<=26500;X+=500)
        {
            const FVector A(double(X),450.,60.),B(double(X),550.,60.);
            if (!Check(TEXT("long rail"),1,[&](const auto& Q){return Q.Sweep(A,B,Zero,5.,EUse::Block);}) ||
                !Expect(0,50,1,TEXT("Wood"),.45,-FVector::RightVector)) return false;
        }
        if (!Check(TEXT("unique nearby"),1,[](const auto& Q)
                {return Q.Nearby(FBox(FVector(4400.,450.,0.),FVector(26600.,550.,150.)),EUse::Block);}) ||
            !TestTrue(TEXT("one long component"),Actual.Hits[0].Id==50 && Actual.Hits[0].Part==1) ||
            !Check(TEXT("support tie"),1,[](const auto& Q){return Q.Support({5100.,0.,110.});}) ||
            !TestTrue(TEXT("stable support"),Actual.Hits[0].Id==60 && Actual.Hits[0].Part==1 &&
                Actual.Hits[0].Point.Z==100. && Actual.Hits[0].Normal==Up && Actual.Hits[0].Material==FName(TEXT("Wood"))) ||
            !Check(TEXT("same time tie"),3,[](const auto& Q)
                {return Q.Ray({5100.,0.,200.},{5100.,0.,50.},EUse::Ride);}) ||
            !Expect(0,60,1,TEXT("Wood"),2./3.,Up) ||
            !Expect(1,60,2,TEXT("Earth"),2./3.,FVector(-.1,0.,1.).GetSafeNormal()) ||
            !Expect(2,61,1,TEXT("Granite"),2./3.,Up)) return false;
        int32 Body=INDEX_NONE;
        const auto LegacyDeck=RideSurface::Support({5100.,0.,110.},36.,&Body);
        if (!TestTrue(TEXT("wheel support at shared surface"),Scene.Bodies.IsValidIndex(Body) &&
            Scene.Bodies[Body].Id==60 && Scene.Bodies[Body].PartId==1 &&
            LegacyDeck.Height==100. && LegacyDeck.Gradient.IsZero())) return false;
        if (!Check(TEXT("safe below"),1,[](const auto& Q){return Q.Safe({1200.,0.,5.},10.,10.,20.,80.);}) ||
            !Check(TEXT("low ceiling"),0,[](const auto& Q){return Q.Safe({1200.,0.,5.},10.,10.,20.,110.);}) ||
            !Check(TEXT("outside drop"),0,[](const auto& Q){return Q.Safe({1200.,0.,50.},10.,10.,20.,80.);}) ||
            !Check(TEXT("safe on deck"),1,[](const auto& Q){return Q.Safe({200.,0.,320.},10.,10.,20.,80.);}) ||
            !TestTrue(TEXT("candidate on deck"),Actual.Hits[0].Id==10 && Actual.Hits[0].Part==4)) return false;
        for (bool Stale : {false,true})
        {
            auto Q=Indexed;
            if (Stale) Q.World^=1;
            else Q.Missing=true;
            const auto Refused=[&](const FResult& R)
            {
                return R.Status==(Stale?EStatus::Stale:EStatus::Missing) && R.Hits.IsEmpty();
            };
            if (!TestTrue(TEXT("No partial or falsely empty results"),
                Refused(Q.Support({120.,50.,320.})) &&
                Refused(Q.Ray(Start,{2200.,0.,60.},EUse::Block)) &&
                Refused(Q.Overlap({1200.,80.,90.},Zero,20.,EUse::Block)) &&
                Refused(Q.Nearby(FBox(FVector(4400.,450.,0.),FVector(26600.,550.,150.)),EUse::Block)) &&
                Refused(Q.Safe({200.,0.,320.},10.,10.,20.,80.)))) return false;
        }
        AddInfo(FString::Printf(TEXT("Spatial queries reverse=%d exhaustivePairs=%d rejected=10 stepCm=%.12g"),
            int32(Reverse),Row,Step));
    }
    return true;
}
#endif
