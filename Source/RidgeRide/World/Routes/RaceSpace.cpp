#include "RaceSpace.h"
#include "World/Terrain/WorldDefinition.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/course.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace RideCourse
{
    namespace
    {
        constexpr double Radius=45.,HalfHeight=100.,VerticalBand=90.;
        FVector Point(const ridge::course::Point& P) { return {P.x(),P.y(),P.z()}; }
        bool Valid(FVector P) { return !P.ContainsNaN() && P.GetAbsMax()<=4000000.; }
        bool Size(double X) { return X>0. && X<=8000000.; }
        FBox Box(const ridge::course::Box& B) { return {Point(B.lo()),Point(B.hi())}; }
        bool Valid(const FBox& B) { return Valid(B.Min) && Valid(B.Max) && B.GetSize().GetMin()>0.; }
        bool Inside(const FGate& G,FVector P)
        {
            const auto Delta=P-G.Center;
            return FMath::Abs(Delta.Z)<=G.Height*.5 &&
                FMath::Abs((G.Normal^Delta).Z)<=G.Width*.5;
        }
        bool ById(const auto& A,const auto& B) { return A.Id<B.Id; }

        bool BuildGraph(const ridge::course::Graph& Graph,const FStart& Start,TArray<FSegment>& Segments)
        {
            struct FNode
            {
                FVector P;
                uint32 Level;
                TArray<int32> In,Out;
                double Distance=MAX_dbl;
                bool Seen=false;
            };
            TMap<uint32,FNode> Nodes;
            for (const auto& N : Graph.nodes())
            {
                if (!N.id() || Nodes.Contains(N.id()) || !N.level() || !Valid(Point(N.point()))) return false;
                auto& V=Nodes.Add(N.id());
                V.P=Point(N.point());
                V.Level=N.level();
            }
            const auto* First=Nodes.Find(Graph.origin());
            auto* Last=Nodes.Find(Graph.terminal());
            const auto& Gate=Start.Finish;
            if (!First || !Last || First==Last || !Start.Bounds.IsInsideOrOn(First->P) ||
                !Inside(Gate,Last->P) || FMath::Abs((Last->P-Gate.Center)|Gate.Normal)>1.e-6) return false;
            TSet<uint32> Ids;
            for (const auto& E : Graph.edges())
            {
                const auto* A=Nodes.Find(E.source());
                const auto* B=Nodes.Find(E.target());
                if (!A || !B || !E.id() || Ids.Contains(E.id()) || !Size(E.width_cm()) ||
                    E.connector()!=(A->Level!=B->Level) || (E.connector() && A->P.Z==B->P.Z) ||
                    (B->P-A->P).Size2D()<1.e-4 || A==Last || (B==Last && ((B->P-A->P)|Gate.Normal)<=0.))
                    return false;
                Ids.Add(E.id());
                Segments.Add(FSegment{E.id(),E.source(),E.target(),A->Level,B->Level,A->P,B->P,
                    E.width_cm(),(B->P-A->P).Size(),0.,{}});
            }
            Segments.Sort(ById<FSegment,FSegment>);
            for (int32 I=0;I<Segments.Num();++I)
            {
                Nodes[Segments[I].From].Out.Add(I);
                Nodes[Segments[I].To].In.Add(I);
            }
            TArray<uint32> Queue{Graph.origin()};
            Nodes[Graph.origin()].Seen=true;
            for (int32 I=0;I<Queue.Num();++I)
                for (int32 Index : Nodes[Queue[I]].Out)
                {
                    const auto Id=Segments[Index].To;
                    if (!Nodes[Id].Seen) { Nodes[Id].Seen=true; Queue.Add(Id); }
                }
            if (Queue.Num()!=Nodes.Num()) return false;

            // Reverse Dijkstra permits loops. Only the length is minimized,
            // never the choice of successor or the legality of a shortcut.
            struct FCost
            {
                double D;
                uint32 Id;
                bool operator<(const FCost& Other) const { return D<Other.D; }
            };
            TArray<FCost> Heap;
            Last->Distance=0.;
            Heap.HeapPush(FCost{0.,Graph.terminal()});
            while (!Heap.IsEmpty())
            {
                FCost C;
                Heap.HeapPop(C,EAllowShrinking::No);
                if (C.D>Nodes[C.Id].Distance) continue;
                for (int32 I : Nodes[C.Id].In)
                {
                    const auto& E=Segments[I];
                    auto& D=Nodes[E.From].Distance;
                    if (D>C.D+E.Length)
                    {
                        D=C.D+E.Length;
                        Heap.HeapPush(FCost{D,E.From});
                    }
                }
            }
            // Bound the expansion of a small wire graph at high-degree junctions.
            int64 TurnCount=0;
            for (auto& E : Segments)
            {
                const auto& End=Nodes[E.To];
                TurnCount+=End.Out.Num();
                if (End.Distance==MAX_dbl || TurnCount>1048576) return false;
                E.ToFinish=End.Distance;
                const FVector U=E.B-E.A;
                for (int32 Index : End.Out)
                {
                    const auto& N=Segments[Index];
                    const FVector V=N.B-N.A;
                    const double Angle=FMath::Atan2((U^V).Z,U.X*V.X+U.Y*V.Y);
                    E.Next.Add(FTurn{N.Id,2.*Angle/(U.Size2D()+V.Size2D())});
                }
            }
            return true;
        }
    }

    struct FSpace::FData
    {
        uint64 World=0,Revision=0,Generation=0;
        TOptional<FStart> Start;
        TArray<FSegment> Segments;
        TArray<FZone> Zones;
        TArray<FAnchor> Anchors;

        bool Restricted(FVector P) const
        {
            return Zones.ContainsByPredicate([&](const auto& Z)
                { return Z.Kind==EZone::Restricted && Z.Bounds.IsInsideOrOn(P); });
        }
    };

    bool FSpace::Matches(FView View) const
    {
        return Data && Data->World==View.Query.World && Data->World==RideQuery::FQuery::Current().World &&
            Data->Revision==View.Revision && Data->Generation==FRideWorld::Get().Contacts.ForQuery().Generation();
    }

    EStatus FSpace::Open(TConstArrayView<uint8> Bytes,FView View,FString& Error)
    {
        Data.Reset();
        auto Fail=[&](const TCHAR* Field,EStatus State=EStatus::Invalid) { Error=Field; return State; };
        ridge::course::Space S;
        if (Bytes.IsEmpty() || Bytes.Num()>8*1024*1024 || !S.ParseFromArray(Bytes.GetData(),Bytes.Num()) ||
            S.major()!=1 || !S.revision()) return Fail(TEXT("space.version"));
        if (!View.Query.World || View.Query.World!=RideQuery::FQuery::Current().World || S.revision()!=View.Revision)
            return Fail(TEXT("space.binding"),EStatus::Stale);
        auto Draft=MakeShared<FData>();
        Draft->World=View.Query.World;
        Draft->Generation=FRideWorld::Get().Contacts.ForQuery().Generation();
        Draft->Revision=S.revision();
        if (S.has_layout())
        {
            const auto& L=S.layout();
            if (L.finishes_size()!=1) return Fail(TEXT("layout.finishes"));
            const auto& G=L.finishes(0);
            auto& Start=Draft->Start.Emplace();
            Start.Bounds=Box(L.start());
            Start.Finish={Point(G.center()),Point(G.normal()),G.width_cm(),G.height_cm()};
            auto& Gate=Start.Finish;
            if (!Valid(Start.Bounds) || !Valid(Gate.Center) || !Valid(Gate.Normal) || Gate.Normal.Z!=0. ||
                !Gate.Normal.Normalize() || !Size(Gate.Width) || !Size(Gate.Height))
                return Fail(TEXT("layout.bounds/normal"));
            TSet<uint32> Ids;
            for (const auto& Z : L.zones())
            {
                if (!Z.id() || Ids.Contains(Z.id()) || !Valid(Box(Z.bounds()))) return Fail(TEXT("layout.zone"));
                Ids.Add(Z.id());
                Draft->Zones.Add(FZone{Z.id(),EZone(Z.kind()),Box(Z.bounds())});
            }
            Draft->Zones.Sort(ById<FZone,FZone>);
            Ids.Reset();
            for (const auto& R : L.recovery())
            {
                if (!R.id() || Ids.Contains(R.id()) || !Valid(Point(R.feet()))) return Fail(TEXT("layout.recovery"));
                Ids.Add(R.id());
                Draft->Anchors.Add(FAnchor{R.id(),Point(R.feet())});
            }
            Draft->Anchors.Sort(ById<FAnchor,FAnchor>);
            if (L.has_graph() && !BuildGraph(L.graph(),Start,Draft->Segments)) return Fail(TEXT("layout.graph"));
            if (L.grid_size()<1 || L.grid_size()>16) return Fail(TEXT("layout.grid.size"));
            for (const auto& Row : L.grid())
            {
                const FVector P=Point(Row.feet());
                if (!Row.seat() || Row.seat()>uint32(L.grid_size()) || !FMath::IsFinite(Row.yaw_deg()) ||
                    !Valid(P) || !Start.Bounds.IsInsideOrOn(P) || Draft->Restricted(P) ||
                    Start.Grid.ContainsByPredicate([&](const auto& A)
                    { return A.Seat==Row.seat() || FVector::Dist2D(P,A.Feet)<2.*Radius; }))
                    return Fail(TEXT("layout.grid.placement"));
                const auto Safe=View.Query.Safe(P,1.,1.,Radius,HalfHeight);
                if (Safe.Status!=EStatus::Ready) return Fail(TEXT("layout.grid.query"),Safe.Status);
                if (Safe.Hits.IsEmpty()) return Fail(TEXT("layout.grid.clearance"));
                Start.Grid.Add(FGrid{Row.seat(),P,Row.yaw_deg()});
            }
            Start.Grid.Sort([](const auto& A,const auto& B){return A.Seat<B.Seat;});
        }
        Data=Draft;
        Error.Reset();
        return EStatus::Ready;
    }

    EStatus FSpace::Layout(FView View,TOptional<FStart>& Out) const
    {
        Out.Reset();
        if (!Matches(View)) return EStatus::Stale;
        Out=Data->Start;
        return EStatus::Ready;
    }

    EStatus FSpace::Route(FView View,TArray<FSegment>& Out) const
    {
        Out.Reset();
        if (!Matches(View)) return EStatus::Stale;
        Out=Data->Segments;
        return EStatus::Ready;
    }

    EStatus FSpace::Inspect(FView View,FVector Feet,FVector LookAhead,FFacts& Out) const
    {
        Out={};
        if (!Matches(View)) return EStatus::Stale;
        const auto Support=View.Query.Support(Feet,1.,VerticalBand);
        if (Support.Status!=EStatus::Ready) return Support.Status;
        const FVector Lift(0.,0.,HalfHeight);
        auto Cast=View.Query.Sweep(Feet+Lift,Feet+Lift+LookAhead,{0.,0.,HalfHeight-Radius},Radius,RideQuery::EUse::Block);
        if (Cast.Status!=EStatus::Ready) return Cast.Status;
        Out.Obstacles=MoveTemp(Cast.Hits);
        if (!Support.Hits.IsEmpty()) Out.Ground=Support.Hits[0];
        Out.InStart=Data->Start && Data->Start->Bounds.IsInsideOrOn(Feet);
        for (const auto& Zone : Data->Zones)
            if (Zone.Bounds.IsInsideOrOn(Feet)) Out.Zones.Add(Zone);
        double Best=MAX_dbl;
        for (const auto& E : Data->Segments)
        {
            const FVector D=E.B-E.A;
            const double T=FMath::Clamp(((Feet-E.A)|D)/(D|D),0.,1.);
            const FVector Delta=Feet-(E.A+T*D);
            if (FMath::Abs(Delta.Z)>VerticalBand || Delta.Size2D()>E.Width*.5 || Delta.SizeSquared()>=Best) continue;
            Best=Delta.SizeSquared();
            Out.Segment=E;
            Out.Direction=D/E.Length;
            Out.Along=T*E.Length;
            Out.Remaining=(1.-T)*E.Length+E.ToFinish;
            Out.Grade=D.Z/D.Size2D();
        }
        return EStatus::Ready;
    }

    EStatus FSpace::Recovery(FView View,FVector Near,double Range,TArray<FAnchor>& Out) const
    {
        Out.Reset();
        if (!Matches(View)) return EStatus::Stale;
        if (!Valid(Near) || Range<0. || !FMath::IsFinite(Range)) return EStatus::Invalid;
        for (const auto& A : Data->Anchors)
        {
            if ((A.Feet-Near).Size()>Range || Data->Restricted(A.Feet)) continue;
            const auto R=View.Query.Safe(A.Feet,1.,1.,Radius,HalfHeight);
            if (R.Status!=EStatus::Ready) { Out.Reset(); return R.Status; }
            if (!R.Hits.IsEmpty()) Out.Add(A);
        }
        return EStatus::Ready;
    }

    EStatus FSpace::Cross(FView View,uint64 Step,FVector Before,FVector After,FPassage& Out) const
    {
        Out={};
        if (!Matches(View)) return EStatus::Stale;
        if (!Step || !Valid(Before) || !Valid(After)) return EStatus::Invalid;
        if (!Data->Start) return EStatus::Ready;
        // A missing swept region must never be reported as a clear step,
        // even for a pair of points on the same side of the finish.
        const auto Coverage=View.Query.Nearby(FBox(Before,Before)+After,RideQuery::EUse::All);
        if (Coverage.Status!=EStatus::Ready) return Coverage.Status;
        const auto& G=Data->Start->Finish;
        const double A=(Before-G.Center)|G.Normal,B=(After-G.Center)|G.Normal;
        const int32 Sign=A<0. && B>=0. ? 1 : A>0. && B<=0. ? -1 : 0;
        if (!Sign) return EStatus::Ready;
        const double Fraction=A/(A-B);
        const FVector P=Before+(After-Before)*Fraction;
        Out={Step,Sign,Fraction,P,Inside(G,P)};
        return EStatus::Ready;
    }
}
