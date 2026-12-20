#include "WorldQuery.h"
#include "QueryGeometry.h"
#include "QueryObstacles.h"
#include "Framework/WorldTravel.h"
#include "Framework/RideStreaming.h"
#include "World/Protocol/SpatialStore.h"
#include "World/Terrain/MountainData.h"
#include "World/Terrain/QueryTerrain.h"
#include "World/Terrain/WorldDefinition.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/runtime.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace RideQuery
{
    namespace
    {
        constexpr EUse Ground=EUse::Ride|EUse::Occlude;
        constexpr EUse Hard=EUse::Block|EUse::Occlude;
        constexpr double Domain=4000000.;
        enum class EMode { Support, Sweep, Nearby, Camera };

        // A cap-plane division and an edge quadratic can differ by one ULP
        // at the same event. Use a transitive ordering key, never epsilon-sort.
        // Retain the raw time. One unit is < 0.00000005 cm at full world span.
        int64 TimeKey(double T) { return FMath::RoundToInt64(T*281474976710656.); }

        EUse Uses(EContactRole Role)
        {
            return Role==EContactRole::Support ? Ground : Role==EContactRole::Solid ? Hard : EUse::Pass;
        }

        struct FRequest
        {
            EMode Mode;
            EUse Use;
            FBox Box;
            FVector Start=FVector::ZeroVector,End=FVector::ZeroVector,Axis=FVector::ZeroVector;
            double Radius=0.;
            const FHit* Floor=nullptr;

            // A single mesh can contain both floor and ceiling. Discard only
            // tangent support contacts before reducing to one hit per part.
            bool FootContact(const FContact& Contact) const
            {
                return Floor && ((Contact.Point-Floor->Point)|Floor->Normal)<=1.e-6;
            }

            bool Valid() const
            {
                return uint8(Use)>0 && uint8(Use)<=uint8(EUse::All) && Box.IsValid &&
                    !Box.Min.ContainsNaN() && !Box.Max.ContainsNaN() && (Box.Max-Box.Min).GetMin()>=0. &&
                    Box.Max.GetAbsMax()<=Domain && Box.Min.GetAbsMax()<=Domain && Radius>=0.;
            }
        };

        // For a cast starting entirely inside a closed mesh there need not be
        // any surface in the swept box. Check winding only for interior starts.
        template<class FVertex>
        bool Inside(FVector P,int32 Count,FVertex Vertex,FHit& Hit)
        {
            double Angle=0., Best=UE_DOUBLE_BIG_NUMBER;
            for (int32 I=0;I<Count;++I)
            {
                const FVector A=Vertex(3*I)-P,B=Vertex(3*I+1)-P,C=Vertex(3*I+2)-P;
                const double X=A.Size(),Y=B.Size(),Z=C.Size();
                Angle+=2.*FMath::Atan2(A|(B^C),X*Y*Z+(A|B)*Z+(B|C)*X+(C|A)*Y);
                const FVector Q=FMath::ClosestPointOnTriangleToPoint(FVector::ZeroVector,A,B,C);
                if (Q.SizeSquared()<Best)
                {
                    Best=Q.SizeSquared();
                    Hit.Point=P+Q;
                    Hit.Normal=Q.GetSafeNormal();
                    Hit.Face=I;
                }
            }
            return FMath::Abs(Angle)>3.*UE_DOUBLE_PI;
        }

        struct FCollector
        {
            const FRequest& R;
            FResult& Result;
            bool Whole;

            // Face order is intrinsic to the mesh. Candidate order is not.
            template<class FVertex>
            void Mesh(FHit H,const FBox& Bounds,int32 Count,FVertex Vertex,const TArray<int32>* Faces=nullptr)
            {
                if (!EnumHasAnyFlags(H.Uses,R.Use) || !Bounds.Intersect(R.Box)) return;
                if (R.Mode==EMode::Nearby)
                {
                    H.Point=Bounds.GetCenter();
                    Result.Hits.Add(H);
                    return;
                }
                for (int32 K=0;K<(Faces ? Faces->Num() : Count);++K)
                {
                    const int32 I=Faces ? (*Faces)[K] : K;
                    const FVector A=Vertex(3*I),B=Vertex(3*I+1),C=Vertex(3*I+2);
                    FContact Contact;
                    if (R.Mode==EMode::Support)
                    {
                        const FVector U=B-A,V=C-A,N=U^V;
                        double Z;
                        if (!FSupportFace::HeightAt(R.Start,A,U,V,N,Z) || Z<R.End.Z) continue;
                        Contact.Point={R.Start.X,R.Start.Y,Z};
                        Contact.Normal=N.GetSafeNormal(0.);
                        Contact.Time=R.End.Z==R.Start.Z ? 0. : (R.Start.Z-Z)/(R.Start.Z-R.End.Z);
                    }
                    else if (!Triangle(R.Start,R.End,R.Axis,R.Radius,A,B,C,Contact)) continue;
                    if (H.Uses==Ground && R.FootContact(Contact)) continue;
                    const auto Earlier=R.Mode==EMode::Support ? Contact.Point.Z>H.Point.Z : TimeKey(Contact.Time)<TimeKey(H.Time);
                    const auto Tie=R.Mode==EMode::Support ? Contact.Point.Z==H.Point.Z : TimeKey(Contact.Time)==TimeKey(H.Time);
                    if (H.Face==INDEX_NONE || Earlier || (Tie && I<H.Face))
                    {
                        H.Time=Contact.Time;
                        H.Point=Contact.Point;
                        H.Normal=Contact.Normal;
                        H.Face=I;
                    }
                }
                if (R.Mode!=EMode::Support && H.Uses!=Ground && (H.Face==INDEX_NONE || H.Time>0.) &&
                    Bounds.IsInside(R.Start))
                {
                    FHit Interior=H;
                    if (Inside(R.Start,Count,Vertex,Interior)) { H=Interior; H.Time=0.; }
                }
                if (H.Face!=INDEX_NONE) Result.Hits.Add(H);
            }

            void Eager(const FContactScene& Scene)
            {
                if (Scene.Bodies.IsEmpty()) return;
                auto Visit=[&](const FContactBody& Body)
                {
                    const auto& M=Scene.Materials[Body.Material];
                    Mesh({Body.Id,Body.PartId,INDEX_NONE,M.Name,ELayer(Body.Layer),Uses(Body.Role)},
                        Body.Bounds,Body.Indices.Num()/3,[&](int32 Index){return Body.Points[Body.Indices[Index]];});
                };
                const FVector Span=R.Box.GetSize();
                if (Whole || (Span.X/500.+1.)*(Span.Y/500.+1.)>Scene.Bodies.Num()+64.)
                {
                    for (const auto& Body : Scene.Bodies) Visit(Body);
                    return;
                }
                TArray<int32,TInlineAllocator<16>> List;
                for (const auto Role : {EContactRole::Solid,EContactRole::Support,EContactRole::Volume})
                    if (EnumHasAnyFlags(Uses(Role),R.Use)) Scene.Candidates(R.Box,Role,List);
                for (int32 I : List) Visit(Scene.Bodies[I]);
            }

            bool Pages(const WorldMessages::FSpatialStore& Store)
            {
                // HEIGHT and ROUTE are ordered samples, not collision meshes.
                // Never infer triangles from them, DISPLAY or DISTANT.
                const FBox Range=Whole ? FBox(FVector(-Domain),FVector(Domain)) : R.Box;
                for (const auto Layer : {ELayer::Road,ELayer::Surface,ELayer::Object,ELayer::Vegetation})
                {
                    WorldMessages::FRegion Region;
                    if (!Store.Read(MakeArrayView(&Range,1),Region,Result.Error,int32(Layer)) || !Region.Ready)
                        return false;
                    for (const auto& Item : Region.Hits)
                    {
                        if (!Item.Bounds.Intersect(R.Box)) continue;
                        const auto& Part=Item.Definition->part();
                        const auto& G=Part.geometry();
                        EUse Filter;
                        if (Part.role()=="support") Filter=Ground;
                        else if (Part.role()=="solid") Filter=Hard;
                        else if (Part.role()=="volume" && G.xyz_cm_size()==24) Filter=EUse::Pass;
                        else { Result.Error=TEXT("Invalid spatial contact role"); return false; }
                        double S,C;
                        FMath::SinCos(&S,&C,FMath::DegreesToRadians(Item.Yaw));
                        auto Vertex=[&](int32 Index)
                        {
                            const int32 J=3*G.indices(Index);
                            const double X=G.xyz_cm(J),Y=G.xyz_cm(J+1);
                            auto Cm=[](double V){return FMath::RoundHalfToEven(V*1.e6)/1.e6;};
                            return FVector(Cm(Item.Position.X+C*X-S*Y),Cm(Item.Position.Y+S*X+C*Y),
                                Cm(Item.Position.Z+G.xyz_cm(J+2)));
                        };
                        Mesh({Item.Id,Item.Part,INDEX_NONE,FName(Part.material_id().c_str(),FNAME_Find),Layer,Filter},
                            Item.Bounds,G.indices_size()/3,Vertex,Whole ? nullptr : &Item.CandidateTriangles);
                    }
                }
                return true;
            }

            void Terrain(const FRideWorld& W,const MountainMap::FMap& Map)
            {
                if (!EnumHasAnyFlags(R.Use,Ground) || R.Mode==EMode::Nearby || R.Mode==EMode::Camera) return;
                FHit Hit;
                Hit.Uses=Ground;
                if (R.Mode==EMode::Support)
                {
                    const FVector P=R.Start;
                    if (P.X<RideSurface::MinX() || P.X>RideSurface::EndX() || FMath::Abs(P.Y)>RideSurface::ExtentY()) return;
                    const auto Base=RideSurface::BaseSupport(P);
                    if (!Base.Valid() || Base.Height>P.Z || Base.Height<R.End.Z) return;
                    RideSurface::FSurface Road;
                    Hit.Layer=Map.Roads.Active() && Map.Roads.Sample(P.X,P.Y,Road) ? ELayer::Road : ELayer::Terrain;
                    Hit.Point={P.X,P.Y,Base.Height};
                    Hit.Normal=FVector(-Base.Gradient,1.).GetSafeNormal();
                    Hit.Time=P.Z==R.End.Z ? 0. : (P.Z-Base.Height)/(P.Z-R.End.Z);
                }
                else
                {
                    bool Found=false;
                    TerrainTriangles(W,Map,R.Box,[&](FVector A,FVector B,FVector C,bool Road)
                    {
                        FContact Test;
                        if (!Triangle(R.Start,R.End,R.Axis,R.Radius,A,B,C,Test)) return;
                        if (R.FootContact(Test)) return;
                        if (Found && Test.Time>=Hit.Time) return;
                        Found=true;
                        Hit.Layer=Road ? ELayer::Road : ELayer::Terrain;
                        Hit.Point=Test.Point;
                        Hit.Time=Test.Time;
                        Hit.Normal=Test.Normal;
                    });
                    if (!Found) return;
                }
                Hit.Part=uint64(Hit.Layer);
                const int32 Slot=int32(RideSurface::Material(Hit.Point));
                if (W.Contacts.Materials.IsValidIndex(Slot)) Hit.Material=W.Contacts.Materials[Slot].Name;
                Result.Hits.Add(Hit);
            }

            void Legacy(const MountainMap::FMap& Map)
            {
                if (R.Mode==EMode::Support || R.Mode==EMode::Camera || R.Use==EUse::Ride) return;
                Obstacles(Map,R.Box,Whole,[&](const FRideCapsule& Post,uint64 Id,uint64 Part,int32 Face,FName Mat,bool Tree)
                {
                    FHit H{Id,Part,Face,Mat,Tree ? ELayer::Vegetation : ELayer::Road,Post.bSolid ? Hard : EUse::Pass};
                    if (!EnumHasAnyFlags(H.Uses,R.Use)) return;
                    if (R.Mode==EMode::Nearby) H.Point=(Post.Start+Post.End)*.5;
                    else
                    {
                        FContact Contact;
                        if (!Capsule(R.Start,R.End,R.Axis,R.Radius,Post.Start,Post.End,Post.Radius,Contact)) return;
                        H.Point=Contact.Point;
                        H.Normal=Contact.Normal;
                        H.Time=Contact.Time;
                    }
                    Result.Hits.Add(H);
                });
            }
        };

        FResult Run(const FQuery& Q,const FRequest& R)
        {
            FResult Result;
            Result.World=Q.World;
            if (!R.Valid()) return Result;
            if (!Q.World || Q.World!=FRideTravel::WorldId())
            {
                Result.Status=EStatus::Stale;
                return Result;
            }
            Result.Status=EStatus::Missing;
            bool Whole=false;
#if WITH_DEV_AUTOMATION_TESTS
            if (Q.Missing) return Result;
            Whole=Q.Exhaustive;
#endif
            if (!RideSurface::Ready()) return Result;
            const auto& W=FRideWorld::Get();
            const auto& Scene=W.Contacts.ForQuery();
            FCollector Collect{R,Result,Whole};
            const auto& Store=W.Partition;
            bool Offline=false;
#if WITH_DEV_AUTOMATION_TESTS
            Offline=Q.Offline;
#endif
            if (Store && !Offline && !FRideStreaming::Covers(R.Box))
            {
                if (!Q.Speculative && R.Mode!=EMode::Camera) FRideStreaming::Require(R.Box);
                return Result;
            }
            if (Store && Offline && !Collect.Pages(*Store))
            {
                Result.Hits.Reset();
                return Result;
            }
            const int32 PageHits=Result.Hits.Num();
            if (!Store || !Offline) Collect.Eager(Scene);
            Collect.Terrain(W,MountainMap::Data());
            Collect.Legacy(MountainMap::Data());

            // Use the G15 label order even if a component moved from eager
            // assembly into a page. Resolve names only for competing page hits.
            auto& Hits=Result.Hits;
            TMap<uint64,FString> Labels;
            if (PageHits && Hits.Num()>1)
            {
                TArray<uint64> Ids;
                for (int32 I=0;I<PageHits;++I) Ids.Add(Hits[I].Id);
                TArray<WorldMessages::FPageRead> Reads;
                if (!Store->Names(Ids,Labels,Reads,Result.Error)) { Hits.Reset(); return Result; }
            }
            Hits.Sort([&](const FHit& A,const FHit& B)
            {
                if (R.Mode==EMode::Support && A.Point.Z!=B.Point.Z) return A.Point.Z>B.Point.Z;
                if (TimeKey(A.Time)!=TimeKey(B.Time)) return TimeKey(A.Time)<TimeKey(B.Time);
                if (A.Id!=B.Id)
                {
                    if (!A.Id || !B.Id) return A.Id==0;
                    if (Labels.IsEmpty()) return Scene.InstanceBefore(A.Id,B.Id);
                    const FString* X=Labels.Find(A.Id);
                    const FString* Y=Labels.Find(B.Id);
                    if (!X || !Y) return X || (!Y && Scene.InstanceBefore(A.Id,B.Id));
                    return X->Len()!=Y->Len() ? X->Len()<Y->Len() : X->Compare(*Y,ESearchCase::IgnoreCase)<0;
                }
                if (A.Part!=B.Part) return A.Part<B.Part;
                if (A.Face!=B.Face) return A.Face<B.Face;
                return uint8(A.Layer)<uint8(B.Layer);
            });
            if (Hits.Num()>1)
            {
                if (R.Mode==EMode::Support) Hits.SetNum(1,EAllowShrinking::No);
                else
                {
                    TSet<TPair<uint64,uint64>> Seen;
                    Hits.RemoveAll([&](const FHit& H)
                    {
                        bool Duplicate;
                        Seen.Add({H.Id,H.Part},&Duplicate);
                        return Duplicate;
                    });
                }
            }
            Result.Status=EStatus::Ready;
            return Result;
        }
    }

    FQuery FQuery::Current() { return {FRideTravel::WorldId()}; }

    FResult FQuery::Support(FVector P,double Reach,double Drop) const
    {
        if (P.ContainsNaN() || Reach<0. || Drop<0. || !FMath::IsFinite(Reach+Drop)) return {};
        const FVector Top=P+FVector(0.,0.,Reach), Bottom=P-FVector(0.,0.,Drop);
        return Run(*this,{EMode::Support,EUse::Ride,FBox(Bottom,Top),Top,Bottom});
    }

    FResult FQuery::Sweep(FVector Start,FVector End,FVector Axis,double Radius,EUse Use) const
    {
        if (Start.ContainsNaN() || End.ContainsNaN() || Axis.ContainsNaN() ||
            !FMath::IsFinite(Radius) || Radius<0. || Radius>Domain || Axis.GetAbsMax()>Domain) return {};
        return Run(*this,{EMode::Sweep,Use,(FBox(Start,Start)+End).ExpandBy(Axis.GetAbs()+FVector(Radius)),
            Start,End,Axis,Radius});
    }

    FResult FQuery::Nearby(FBox Bounds,EUse Use) const
    {
        return Run(*this,{EMode::Nearby,Use,Bounds});
    }

    FResult FQuery::Safe(FVector Feet,double Reach,double Drop,double Radius,double HalfHeight) const
    {
        if (!(Radius>0. && HalfHeight>=Radius && HalfHeight<=Domain)) return {};
        FResult Floor=Support(Feet,Reach,Drop);
        if (Floor.Status!=EStatus::Ready || Floor.Hits.IsEmpty()) return Floor;
        const auto& H=Floor.Hits[0];
        const FVector Up=FVector::UpVector;
        // Lift the lower cap just enough to be tangent on the local slope.
        if (H.Normal.Z<=0.) { Floor.Hits.Reset(); return Floor; }
        const double Lift=Radius*(1./H.Normal.Z-1.);
        const FVector Center=H.Point+Up*(HalfHeight+Lift),Axis=Up*(HalfHeight-Radius);
        auto Clearance=Run(*this,{EMode::Sweep,EUse::Ride|EUse::Block,
            FBox(Center-Axis,Center+Axis).ExpandBy(Radius),Center,Center,Axis,Radius,&H});
        if (Clearance.Status!=EStatus::Ready) return Clearance;
        if (!Clearance.Hits.IsEmpty()) Floor.Hits.Reset();
        return Floor;
    }

    double FQuery::CameraLimit(FVector Focus,FVector Arm) const
    {
        if (!World || World!=FRideTravel::WorldId()) return .32;
#if WITH_DEV_AUTOMATION_TESTS
        if (Missing) return .32;
#endif
        // ClearArm already raises the boom over bare terrain. Preserve the
        // reference projection and 48 cm clearance for legacy posts.
        const double Legacy=RideSurface::Mountain() ? MountainMap::ClearCamera(Focus,Arm) : 1.;
        const auto& W=FRideWorld::Get();
        if (!W.Partition && W.Contacts.ForQuery().Bodies.IsEmpty()) return Legacy;
        const auto R=Run(*this,{EMode::Camera,EUse::Occlude,FBox(Focus,Focus)+(Focus+Arm),Focus,Focus+Arm});
        if (R.Status!=EStatus::Ready) return .32;
        return R.Hits.IsEmpty() ? Legacy : FMath::Min(Legacy,FMath::Max(.32,R.Hits[0].Time-.15));
    }
}
