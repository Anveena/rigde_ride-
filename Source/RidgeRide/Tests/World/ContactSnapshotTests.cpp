#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Framework/RideSnapshot.h"
#include "World/Protocol/ObjectAssembly.h"

namespace
{
    // Exercise G15 placement, support and the swept solver, without modifying
    // the installed world's layout. All coordinates here are test-local cm.
    bool SnapshotBridges(FContactScene& Result,bool Reverse,double PierOffset=0.)
    {
        FRideWorld Fixture;
        auto& Scene=Fixture.Contacts;
        Scene.Materials=FRideWorld::Get().Contacts.Materials;
        Scene.Trails=FRideWorld::Get().Contacts.Trails;
        ObjectAssembly::FAssembly Assembly(Fixture);
        const FName Definition(TEXT("BridgePair"));
        auto& Parts=Assembly.Definitions.Add(Definition).Parts;
        auto Part=[&](const char* Label,EContactRole Role,const TCHAR* Material,TArray<FVector> Points)
        {
            auto& Body=Parts.AddDefaulted_GetRef();
            Body.Role=Role;
            Body.PartId=ObjectAssembly::StableId(Label);
            Scene.PartNames.Add(Body.PartId,FString(ANSI_TO_TCHAR(Label)));
            Body.Material=Scene.Materials.IndexOfByPredicate(
                [&](const FContactMaterial& M){ return M.Name==FName(Material); });
            Body.Points=MoveTemp(Points);
            Body.Indices={0,1,2,0,2,3};
            return Body.Material!=INDEX_NONE;
        };
        auto Pier=[&](const char* Label,double Y)
        {
            return Part(Label,EContactRole::Solid,TEXT("Granite"),
                {{PierOffset,Y-90.,0.},{PierOffset,Y-90.,300.},{PierOffset,Y+90.,300.},{PierOffset,Y+90.,0.}});
        };
        if (!Pier("West",-300.) || !Pier("East",300.) ||
            !Part("Deck",EContactRole::Support,TEXT("Wood"),
                {{-900.,-600.,300.},{900.,-600.,300.},{900.,600.,300.},{-900.,600.,300.}})) return false;
        if (Reverse) Parts.Swap(0,2);
        auto Place=[&](bool Second)
        {
            return Assembly.Place(Second?"SpanB":"SpanA",Definition,{Second?7200.:3200.,0.,0.},0.);
        };
        if (!Place(Reverse) || !Place(!Reverse)) return false;
        Result=MoveTemp(Scene);
        return true;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBridgeSnapshotTest,"RidgeSnapshot.Bridges",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FBridgeSnapshotTest::RunTest(const FString&)
{
    FContactScene Scene;
    TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&Scene);
    const auto& World=FRideWorld::Get();
    // Coincident supports, swept walls and overlapping volumes all require
    // stable tie resolution, including when only the part key differs.
    for (bool Named : {false,true})
    for (bool Reverse : {false,true})
    {
        FContactScene Ties;
        Ties.Materials.Add({FName(TEXT("TestDrag")),0.,1.,1.,.25});
        for (int32 I : {0,1})
        for (auto Role : {EContactRole::Support,EContactRole::Solid,EContactRole::Volume})
        {
            FContactBody B;
            const bool First=I==int32(Reverse);
            B.Id=Named ? ObjectAssembly::Remember(Ties,First?"Item00110":"Item00160",false) : uint64(Role)+1;
            B.PartId=Named ? uint64(Role)+1 : (First?12:9);
            B.Role=Role;
            B.Points={{0.,0.,0.},{100.,0.,0.},{0.,100.,0.},{100.,100.,0.},
                      {0.,0.,10.},{100.,0.,10.},{0.,100.,10.},{100.,100.,10.}};
            B.Indices={4,5,6};
            for (const auto& Point : B.Points) B.Bounds+=Point;
            if (!Ties.AddBody(MoveTemp(B))) return false;
        }
        const FVector A(25.,25.,20.),B(25.,25.,-20.);
        double Height=0.;
        FVector2D Gradient=FVector2D::ZeroVector;
        int32 Volume=INDEX_NONE;
        FVolumeResistance Resistance;
        if (!TestTrue(TEXT("Volume traversal"),Resistance.Integrate(Ties,A,B,Volume)>0.)) return false;
        for (int32 Hit : {Ties.Support(A,Height,Gradient),Ties.Sweep(A,B,1.).Body,Volume})
            if (!TestTrue(TEXT("Instance then part breaks exact tie"),Ties.Bodies.IsValidIndex(Hit) &&
                (Named ? Ties.Bodies[Hit].Id==ObjectAssembly::StableId("Item00110") :
                         Ties.Bodies[Hit].PartId==9))) return false;
    }
    // Equal drag can last for many steps. The first hit on the segment
    // wins, then the length-prefixed instance key even if the second
    // volume extends farther along a transverse axis.
    for (bool Transverse : {false,true})
    for (bool Coincident : {false,true})
    for (bool Reverse : {false,true})
    {
        FContactScene Volumes;
        Volumes.Materials.Add({FName(TEXT("TestDrag")),0.,1.,1.,.25});
        for (int32 I : {0,1})
        {
            const bool First=I==int32(Reverse);
            FContactBody Box;
            const char* Label=Coincident?(First?"Overlap":"Duplicate"):(First?"Grass01":"Grass11");
            Box.Id=ObjectAssembly::Remember(Volumes,Label,true);
            Box.PartId=1;
            Box.Role=EContactRole::Volume;
            for (int32 Corner=0;Corner<8;++Corner)
            {
                const double Offset=First || Coincident?0.:40.;
                const FVector P((Transverse?0.:Offset)+100.*(Corner&1),
                    (Transverse?-Offset:0.)+50.*(Corner&2),25.*(Corner&4));
                Box.Points.Add(P);
                Box.Bounds+=P;
            }
            if (!Volumes.AddBody(MoveTemp(Box))) return false;
        }
        FVolumeResistance Query;
        for (double From : {60.,120.})
        {
            int32 Hit=INDEX_NONE;
            const double Loss=Query.Integrate(Volumes,{From,50.,50.},{80.,50.,50.},Hit);
            const char* Expected=Coincident?"Overlap":(Transverse || From==60.?"Grass01":"Grass11");
            if (!TestTrue(TEXT("Earliest peak then length-prefixed identity"),Loss>0. && Volumes.Bodies.IsValidIndex(Hit) &&
                    Volumes.Bodies[Hit].Id==ObjectAssembly::StableId(Expected))) return false;
        }
    }
    const FRideTuning Tuning;
    for (bool Second : {false,true})
    for (int32 Lane : {-1,0,1})
    {
        const char* Object=Second?"SpanB":"SpanA";
        const char* Part=Lane==0?"Deck":Lane<0?"West":"East";
        const FName Material(Lane==0?TEXT("Wood"):TEXT("Granite"));
        const FVector Normal=Lane==0?FVector::UpVector:-FVector::ForwardVector;
        const FVector Start((Second?7200.:3200.)-300.,300.*Lane,Lane==0?300.:0.);
        if (!TestTrue(TEXT("Place bridges"),SnapshotBridges(Scene,false))) return false;

        FRideSnapshot Snapshot;
        FBikeSimulation Bike;
        FBikeSimulation* Riders[]={&Bike};
        FRideClock Clock(FBikeSimulation::Step);
        auto StartRun=[&]()
        {
            Bike.Start(0.,Start);
            Bike.SetIdentity({11,22,1,1});
            Bike.ApplyStart(ERideRig::Bike,Start,0.,1200.,0.);
            Clock.Start(0.);
        };
        auto Bind=[&](uint64 Instance)
        {
            if (Snapshot.Bind(Instance,37,TEXT("bridge-fixture"))) return true;
            AddError(TEXT("Bridge binding failed ")+Snapshot.Error);
            return false;
        };
        auto Step=[&]()
        {
            Bike.AdvanceTo(Clock.AdvanceStep(),Tuning);
            FBikeInteractions::Resolve(Riders);
        };
        auto VerifyHit=[&]()
        {
            const auto& H=Bike.GetState().WorldHit;
            const auto* Body=Scene.Resolve(Scene.Handle(H.Body));
            return TestTrue(TEXT("Instance, part, material, normal"),H.Step==Clock.StepIndex() && Body &&
                Body->Id==ObjectAssembly::StableId(Object) && Body->PartId==ObjectAssembly::StableId(Part) &&
                Scene.Materials[Body->Material].Name==Material && H.Normal.Equals(Normal,1.e-6) &&
                (Lane==0 || Bike.GetState().Impact.ObjectId==H.Body));
        };
        StartRun();
        if (!Bind(41)) return false;
        do { Step(); } while (Bike.GetState().WorldHit.Body==INDEX_NONE && Clock.StepIndex()<60);
        if (!VerifyHit()) return false;
        const uint64 HitStep=Clock.StepIndex();
        const auto Handle=Scene.Handle(Bike.GetState().WorldHit.Body);
        TArray<uint8> Bytes;
        if (!Snapshot.Capture(Riders,Clock,Bytes))
        {
            AddError(TEXT("Bridge capture failed ")+Snapshot.Error);
            return false;
        }
        struct FDigests { FString State,Events,Contacts; };
        TArray<FDigests> Reference;
        for (int32 I=0;I<64;++I)
        {
            Step();
            auto& Row=Reference.AddDefaulted_GetRef();
            if (!Snapshot.Sample(Riders,Row.State,Row.Events,Row.Contacts))
            {
                AddError(TEXT("Bridge sample failed ")+Snapshot.Error);
                return false;
            }
        }

        FContactScene::FSupportCursor Cursor;
        auto Deck=[&]()
        {
            double Height=0.;
            FVector2D Gradient=FVector2D::ZeroVector;
            return Scene.Support({Start.X,0.,310.},Height,Gradient,&Cursor);
        };
        const auto OldDeck=Scene.Handle(Deck());
        FContactIdentity Prior;
        if (!Prior.Build(World) || !Scene.Resolve(OldDeck) || !SnapshotBridges(Scene,true,17.)) return false;
        TArray<uint8> Invalid;
        if (!TestTrue(TEXT("Cannot capture stale slots"),!Snapshot.Capture(Riders,Clock,Invalid) &&
            Snapshot.Error==TEXT("expired world") && Invalid.IsEmpty())) return false;
        if (!TestTrue(TEXT("Reused slots invalidate handles, identity and cached lists"),
                !Scene.Resolve(Handle) && !Scene.Resolve(OldDeck) && !Prior.Current(World) &&
                Deck()!=OldDeck.Slot && Cursor.Generation==Scene.Generation())) return false;
        StartRun();
        if (!Bind(41)) return false;
        auto Reject=[&](const TCHAR* Why)
        {
            const auto Before=Bike.GetState().Position;
            const uint64 Index=Clock.StepIndex();
            const bool Refused=!Snapshot.Restore(Riders,Clock,10.,Bytes);
            AddInfo(FString::Printf(TEXT("%s: %s"),Why,*Snapshot.Error));
            return TestTrue(Why,Refused && !Snapshot.Error.IsEmpty() && Clock.StepIndex()==Index &&
                Bike.GetStepIndex()==Index && Bike.GetState().Position==Before);
        };
        if (!Reject(TEXT("Moved pier")) || !SnapshotBridges(Scene,true)) return false;
        StartRun();
        if (!Bind(42) || !Reject(TEXT("Same name, new instance")) || !Bind(41)) return false;
        if (!Snapshot.Restore(Riders,Clock,20.,Bytes))
        {
            AddError(TEXT("Bridge restore after reorder failed ")+Snapshot.Error);
            return false;
        }
        if (!VerifyHit() || !TestTrue(TEXT("Resolved by key"),Clock.StepIndex()==HitStep &&
            Bike.GetState().WorldHit.Body!=Handle.Slot)) return false;
        AddInfo(FString::Printf(TEXT("BridgeHit %s %s %s %s step=%llu slots=%d->%d bytes=%d"),
            ANSI_TO_TCHAR(Object),ANSI_TO_TCHAR(Part),*Material.ToString(),*Bike.GetState().WorldHit.Normal.ToString(),
            HitStep,Handle.Slot,Bike.GetState().WorldHit.Body,Bytes.Num()));
        for (const auto& Row : Reference)
        {
            Step();
            FDigests Check;
            if (!Snapshot.Sample(Riders,Check.State,Check.Events,Check.Contacts) ||
                Row.State!=Check.State || Row.Events!=Check.Events || Row.Contacts!=Check.Contacts)
            {
                AddError(FString::Printf(TEXT("Bridge divergence at %llu state=%d events=%d contacts=%d %s"),
                    Clock.StepIndex(),Row.State!=Check.State,Row.Events!=Check.Events,Row.Contacts!=Check.Contacts,*Snapshot.Error));
                return false;
            }
        }
    }
    return true;
}
#endif
