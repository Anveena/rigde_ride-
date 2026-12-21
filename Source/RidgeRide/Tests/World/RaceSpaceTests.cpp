#if WITH_DEV_AUTOMATION_TESTS
#include "CourseFixture.h"
#include "Algo/Find.h"
#include "World/Routes/RaceSpace.h"
#include "World/Collision/ContactIdentity.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/course.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace
{
    namespace WireCourse=ridge::course;

    FVector Pose(const WireCourse::Point& P) { return {P.x(),P.y(),P.z()}; }

    bool SameHit(const RideQuery::FHit& A,const RideQuery::FHit& B)
    {
        return A.Id==B.Id && A.Part==B.Part && A.Material==B.Material && A.Face==B.Face &&
            A.Layer==B.Layer && A.Uses==B.Uses && A.Normal==B.Normal && A.Time==B.Time && A.Point==B.Point;
    }

    bool SameContact(const RideCourse::FFacts& A,const RideCourse::FFacts& B)
    {
        if (A.Ground.IsSet()!=B.Ground.IsSet() || (A.Ground && !SameHit(*A.Ground,*B.Ground)) ||
            A.Obstacles.Num()!=B.Obstacles.Num()) return false;
        for (int32 I=0;I<A.Obstacles.Num();++I)
            if (!SameHit(A.Obstacles[I],B.Obstacles[I])) return false;
        return true;
    }

    bool InspectTracks(const RideCourse::FSpace& Space,RideCourse::FView View,const WireCourse::Replay& Replay,
                       const WireCourse::Driver& Controls,const FString& Folder,bool Reverse)
    {
        using namespace RideCourse;
        auto Whole=View;
        Whole.Query.Exhaustive=true;
        WireCourse::Crossings Result;
        Result.set_race(Replay.race());
        Result.set_revision(Replay.revision());
        if (Replay.race()!=Controls.race() || Replay.revision()!=View.Revision ||
            Replay.tracks_size()!=16 || Controls.controls_size()!=16) return false;
        TOptional<FStart> Start;
        if (Space.Layout(View,Start)!=EStatus::Ready || !Start || Start->Grid.Num()!=16) return false;
        TSet<uint64> Players;
        FString Rows=TEXT("player,step,edge,along,remaining,dx,dy,dz,grade,width,zone,start,material,id,part,groundZ,obstacle\n");
        for (int32 I=0;I<16;++I)
        {
            const auto& T=Replay.tracks(Reverse ? 15-I : I);
            const auto* C=Algo::FindByPredicate(Controls.controls(),[&](const auto& Item){return Item.player()==T.player();});
            if (!C || Players.Contains(T.player()) || C->generation()!=T.generation() || T.samples_size()!=601 ||
                !C->seat() || C->seat()>16 || Pose(T.samples(0).point())!=Start->Grid[C->seat()-1].Feet) return false;
            Players.Add(T.player());
            for (int32 Step=0;Step<T.samples_size();++Step)
            {
                const auto& Sample=T.samples(Step);
                const FVector P=Pose(Sample.point()),Ahead(600.,0.,0.);
                FFacts F,Reference;
                if (Sample.step()!=uint64(Step) || Space.Inspect(View,P,Ahead,F)!=EStatus::Ready ||
                    Space.Inspect(Whole,P,Ahead,Reference)!=EStatus::Ready || !SameContact(F,Reference)) return false;
                Rows+=FString::Printf(TEXT("%llu,%d,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%u,%d,%s,%llu,%llu,%.17g,%llu\n"),
                    uint64(T.player()),Step,F.Segment ? F.Segment->Id : 0u,F.Along,F.Remaining,
                    F.Direction.X,F.Direction.Y,F.Direction.Z,F.Grade,F.Segment ? F.Segment->Width : 0.,
                    F.Zones.IsEmpty() ? 0u : F.Zones[0].Id,int32(F.InStart),
                    F.Ground ? *F.Ground->Material.ToString() : TEXT(""),F.Ground ? F.Ground->Id : uint64(0),
                    F.Ground ? F.Ground->Part : uint64(0),F.Ground ? F.Ground->Point.Z : 0.,
                    F.Obstacles.IsEmpty() ? uint64(0) : F.Obstacles[0].Id);
                if (!Step) continue;
                FPassage Hit;
                if (Space.Cross(View,Step,Pose(T.samples(Step-1).point()),P,Hit)!=EStatus::Ready) return false;
                if (!Hit.Direction) continue;
                auto* E=Result.add_events();
                E->set_player(T.player());
                E->set_generation(T.generation());
                E->set_step(Hit.Step);
                E->set_fraction(Hit.Fraction);
                E->set_direction(Hit.Direction);
                E->set_inside(Hit.Inside);
                E->mutable_point()->set_x(Hit.Point.X);
                E->mutable_point()->set_y(Hit.Point.Y);
                E->mutable_point()->set_z(Hit.Point.Z);
            }
        }
        const auto Raw=Result.SerializeAsString();
        const FString Stem=Folder/(Reverse ? TEXT("reverse") : TEXT("forward"));
        return FFileHelper::SaveArrayToFile(MakeArrayView(reinterpret_cast<const uint8*>(Raw.data()),int32(Raw.size())),
                   *(Stem+TEXT(".pb"))) &&
               FFileHelper::SaveStringToFile(Rows,*(Stem+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCourseGeometryTest,"RidgeRide.Course.Geometry",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FCourseGeometryTest::RunTest(const FString&)
{
    using namespace RideCourse;
    const FString Folder=FPaths::ProjectSavedDir()/TEXT("Temp/Course");
    TArray<uint8> Bytes;
    auto Read=[&](const TCHAR* Name,auto& Out)
    {
        return FFileHelper::LoadFileToArray(Bytes,*(Folder/Name)) && Out.ParseFromArray(Bytes.GetData(),Bytes.Num());
    };
    WireCourse::Replay Replay;
    WireCourse::Driver Controls;
    WireCourse::Space Input;
    if (!TestTrue(TEXT("course files"),Read(TEXT("replay.pb"),Replay) && Read(TEXT("controls.pb"),Controls) &&
        Read(TEXT("space.pb"),Input) && Input.has_layout() && Input.layout().has_graph())) return false;

    FContactScene Scene;
    TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&Scene);
    FSpace Space;
    const FView View{RideQuery::FQuery::Current(),Input.revision()};
    FString Error,Digest;
    FFacts Facts;
    TOptional<FStart> Layout;
    TArray<FSegment> Route;
    TArray<FAnchor> Anchors;
    FPassage Passage;
    const FVector A(9900.,0.,0.),B(10100.,0.,0.);
    for (bool Reverse : {false,true})
    {
        Scene=FContactScene();
        if (!TestTrue(TEXT("independent surfaces"),CourseFixture::Assemble(Scene,Reverse))) return false;
        FContactIdentity Content;
        if (!TestTrue(TEXT("stable contact digest"),Content.Build(FRideWorld::Get()) &&
            (!Reverse || (Content.Digest==Digest && Space.Layout(View,Layout)==EStatus::Stale && !Layout)))) return false;
        Digest=Content.Digest;
        if (Space.Open(Bytes,View,Error)!=EStatus::Ready) { AddError(Error); return false; }
        if (!TestTrue(TEXT("published graph"),Space.Route(View,Route)==EStatus::Ready && Route.Num()==10)) return false;
        FString Turns=TEXT("edge,from,to,fromLevel,toLevel,length,toFinish,next,curvature\n");
        for (const auto& S : Route)
        {
            auto Next=S.Next;
            if (Next.IsEmpty()) Next.Add(FTurn{0,0.});
            for (const auto& N : Next)
                Turns+=FString::Printf(TEXT("%u,%u,%u,%u,%u,%.17g,%.17g,%u,%.17g\n"),
                    S.Id,S.From,S.To,S.FromLevel,S.ToLevel,S.Length,S.ToFinish,N.Edge,N.Curvature);
        }
        if (!FFileHelper::SaveStringToFile(Turns,*(Folder/(Reverse ? TEXT("reverse-graph.csv") : TEXT("forward-graph.csv"))),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        for (bool Full : {false,true})
        {
            auto V=View;
            V.Query.Exhaustive=Full;
            if (!TestTrue(TEXT("clear on both levels, never behind the barrier, under low roof or restricted"),
                Space.Recovery(V,{5000.,0.,0.},8000.,Anchors)==EStatus::Ready && Anchors.Num()==2 &&
                Anchors[0].Id==1 && Anchors[1].Id==2 &&
                Space.Recovery(V,{5000.,0.,320.},1.,Anchors)==EStatus::Ready && Anchors.Num()==1 &&
                Anchors[0].Id==2)) return false;
        }
        if (!TestTrue(TEXT("16 adjacent trajectories / exhaustive reference"),
            InspectTracks(Space,View,Replay,Controls,Folder,Reverse))) return false;
        UE_LOG(LogTemp,Display,TEXT("CourseGeometry reverse=%d world=%llu revision=%llu digest=%s samples=9616"),
            int32(Reverse),View.Query.World,View.Revision,*Digest);
    }

    for (int32 Failure=0;Failure<3;++Failure)
    {
        auto V=View;
        if (!Failure) V.Query.Missing=true;
        else if (Failure==1) ++V.Query.World;
        else ++V.Revision;
        const auto Expected=Failure ? EStatus::Stale : EStatus::Missing;
        if (!TestTrue(TEXT("no partial facts on missing or stale"),
            Space.Inspect(V,A,B-A,Facts)==Expected && !Facts.Segment && !Facts.Ground && Facts.Obstacles.IsEmpty() &&
            Space.Recovery(V,A,20000.,Anchors)==Expected && Anchors.IsEmpty() &&
            Space.Cross(V,1,A,B,Passage)==Expected && !Passage.Direction &&
            Space.Cross(V,2,A,A,Passage)==Expected && !Passage.Direction &&
            Space.Open(Bytes,V,Error)==Expected && Space.Layout(View,Layout)==EStatus::Stale && !Layout &&
            Space.Open(Bytes,View,Error)==EStatus::Ready)) return false;
    }

    auto Open=[&](const auto& Source)
    {
        const auto Raw=Source.SerializeAsString();
        return Space.Open(MakeArrayView(reinterpret_cast<const uint8*>(Raw.data()),int32(Raw.size())),View,Error);
    };
    auto Reject=[&](const TCHAR* Name,auto Change)
    {
        auto Bad=Input;
        Change(*Bad.mutable_layout());
        if (!TestTrue(Name,Open(Bad)==EStatus::Invalid && !Error.IsEmpty() &&
            Space.Route(View,Route)==EStatus::Stale && Route.IsEmpty())) return false;
        UE_LOG(LogTemp,Display,TEXT("CourseReject case=%s field=%s"),Name,*Error);
        return true;
    };
    if (!Reject(TEXT("duplicate"),[&](auto& L){*L.add_finishes()=Input.layout().finishes(0);}) ||
        !Reject(TEXT("absent"),[](auto& L){L.clear_finishes();}) ||
        !Reject(TEXT("normal"),[](auto& L){L.mutable_finishes(0)->mutable_normal()->set_x(0.);}) ||
        !Reject(TEXT("level"),[](auto& L){L.mutable_graph()->mutable_edges(4)->set_connector(false);}) ||
        !Reject(TEXT("dangling"),[](auto& L){L.mutable_graph()->mutable_edges(0)->set_target(999);}) ||
        !Reject(TEXT("duplicateId"),[](auto& L){L.mutable_graph()->mutable_edges(1)->set_id(1);}) ||
        !Reject(TEXT("disconnected"),[](auto& L){L.mutable_graph()->mutable_edges()->RemoveLast();}) ||
        !Reject(TEXT("overlap"),[&](auto& L){*L.mutable_grid(1)->mutable_feet()=Input.layout().grid(0).feet();}) ||
        !Reject(TEXT("floating"),[](auto& L){L.mutable_grid(0)->mutable_feet()->set_z(20.);}) ||
        !Reject(TEXT("ceiling"),[](auto& L){auto* P=L.mutable_grid(0)->mutable_feet();P->set_x(-700.);P->set_y(0.);}))
        return false;

    if (!Reject(TEXT("turnBudget"),[&](auto& L)
        {
            auto* G=L.mutable_graph();
            for (int32 I=0;I<2048;++I)
            {
                auto* E=G->add_edges();
                *E=Input.layout().graph().edges(I%2);
                E->set_id(11+I);
            }
        })) return false;

    auto Optional=Input;
    Optional.mutable_layout()->clear_graph();
    auto* N=Optional.mutable_layout()->mutable_finishes(0)->mutable_normal();
    N->set_x(0.); N->set_y(2.);
    if (!TestTrue(TEXT("rotated gate and no graph"),Open(Optional)==EStatus::Ready &&
        Space.Route(View,Route)==EStatus::Ready && Route.IsEmpty() &&
        Space.Cross(View,2,{10000.,-30.,0.},{10000.,10.,0.},Passage)==EStatus::Ready &&
        Passage.Direction==1 && Passage.Fraction==.75 && Passage.Inside)) return false;
    Optional.clear_layout();
    return TestTrue(TEXT("free terrain"),Open(Optional)==EStatus::Ready &&
        Space.Layout(View,Layout)==EStatus::Ready && !Layout &&
        Space.Cross(View,1,A,B,Passage)==EStatus::Ready && !Passage.Direction &&
        Space.Inspect(View,A,B-A,Facts)==EStatus::Ready && !Facts.Segment && Facts.Ground.IsSet());
}
#endif
