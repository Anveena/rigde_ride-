#include "RideSurface.h"
#include "Framework/RideStreaming.h"
#include "World/Collision/WorldQuery.h"
#include "Debug/RideBaseline.h"
#include "World/Terrain/GradeProfile.h"
#include "World/Terrain/MountainData.h"
#include "World/Terrain/WorldDefinition.h"

namespace RideSurface
{
#if WITH_DEV_AUTOMATION_TESTS
    thread_local const FProbe* Probe=nullptr;
#endif
    bool Ready()
    {
        const auto& C=FRideWorld::Get();
        return (C.Mesh.IsEmpty() || MountainMap::MeshRide())
            && (C.Mountain.IsEmpty() || Mountain())
            && (C.Trails.IsEmpty() || MountainMap::Trails().Active());
    }
    bool HasGuide() { return FRideWorld::Get().Route && Mountain(); }
    TConstArrayView<FVector2D> Guide() { return MountainMap::Guide(); }
    TConstArrayView<FIntPoint> Forks() { return MountainMap::Trails().Forks; }
    FVector Start(double Offset)
    {
        if (Mountain()) return MountainMap::Start(Offset);
        const auto& W=FRideWorld::Get();
        const FVector2D XY=W.StartXY.Get(FVector2D::ZeroVector);
        FVector P=FVector(XY,0.)+FRotator(0.,W.StartHeading,0.).RotateVector(FVector(0.,Offset,0.));
        P.Z=Sample(P.X,P.Y).Height;
        return P;
    }
    void Nearby(FVector P,TArray<FRideCapsule>& Out)
    {
        if (Mountain()) MountainMap::Nearby(P,Out);
    }
    double ClearCamera(const FVector& Focus,const FVector& Arm)
    {
        return RideQuery::FQuery::Current().CameraLimit(Focus,Arm);
    }
    const FCourse& Course() { return FRideWorld::Get(); }
    TConstArrayView<FFeature> Objects() { return MountainMap::Trails().Objects; }
    double FCourse::RampDistance(double X,int32& Index) const
    {
        Index=INDEX_NONE;
        if (Ramps.IsEmpty()) return 0.;
        Index=0;
        while (Index+1<Ramps.Num() && X>=Ramps[Index+1].X) ++Index;
        return (Ramps[Index].Y-X)*.01;
    }
    double StartYaw() { return Mountain() ? MountainMap::StartYaw() : FRideWorld::Get().StartHeading; }
    ESurface Material(FVector P)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return Probe->GroundType;
#endif
        const auto& Roads=MountainMap::Trails();
        return Roads.Active() ? Roads.Material(P) : FRideWorld::Get().Background(P.Z);
    }
    FNearby Features(FVector P)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return {{},nullptr};
#endif
        const auto& Roads=MountainMap::Trails();
        return {Roads.Objects, Roads.Objects.IsEmpty() ? nullptr : Roads.NearbyFeatures(P)};
    }
    void AdjustStation(FVector& Position,int32 Index,bool SnowRig)
    {
        const auto& C=Course();
        if (!C.Stations.IsValidIndex(Index)) return;
        Position.X+=C.Stations[Index].X;
        Position.Y+=SnowRig ? C.LaneCenters.Y : C.LaneCenters.X;
    }
    bool Snow(const FVector& Position, bool TrainingBands)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return Probe->GroundType==ESurface::Powder;
#endif
        const auto& W=FRideWorld::Get();
        if (W.SnowFromY.IsSet()) return Position.Y>W.SnowFromY.GetValue();
        if (TrainingBands && W.InSnowBand(Position.X)) return true;
        return Material(Position)==ESurface::Powder;
    }

    double MinX()
    {
        const auto& G=MountainMap::Data().Region;
        return Mountain() ? G.X0-(G.W-1)*G.Step : FRideWorld::Get().MinX;
    }
    double ExtentY() { return Mountain() ? MountainMap::Data().Region.Y0 : FRideWorld::Get().HalfWidth; }
    double EndX() { return Mountain() ? MountainMap::Data().Region.X0 : FRideWorld::Get().EndX; }
    // Borrow only for the duration of a query. Travel replaces both layers together.
    struct FTerrainSource
    {
        const FRideWorld& World=FRideWorld::Get();
        const MountainMap::FMap& Map=MountainMap::Data();

        FSurface Base(double X,double Y) const
        {
            if (!Map.Line.IsEmpty()) return Map.At(X,Y);
            double Grade;
            const double Z=GradeProfile::Height(World,X,Grade);
            return {Z,FVector2D(Grade,0.)};
        }

        FORCEINLINE FSurface Below(FVector Ceiling) const
        {
            return World.Mesh.IsEmpty() ? Base(Ceiling.X,Ceiling.Y)
                : Map.Imported.Sample(Ceiling.X,Ceiling.Y,Ceiling.Z);
        }
    };

    FSurface Sample(double X, double Y)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return Probe->Ground(X,Y);
#endif
        return FTerrainSource{}.Base(X,Y);
    }

    static thread_local FContactScene::FSupportCursor Cursor;
#if WITH_DEV_AUTOMATION_TESTS
    thread_local FCursorAudit* CursorAudit=nullptr;
#endif
    void ResetSupportCursor()
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (CursorAudit)
        {
            ++CursorAudit->Resets;
            if (Cursor.Generation) ++CursorAudit->Invalidations;
        }
#endif
        Cursor={};
    }

    FSurface BaseSupport(FVector Ceiling)
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return Probe->Ground(Ceiling.X,Ceiling.Y);
#endif
        return FTerrainSource{}.Below(Ceiling);
    }

    FSurface Support(const FVector& P,double ReachCm,int32* Body)
    {
        RIDGE_COUNT(Support,1);
        if (Body) *Body=INDEX_NONE;
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return Probe->Ground(P.X,P.Y);
#endif
        const double Ceiling=P.Z+ReachCm;
        FRideStreaming::Require(FBox(P,P));
        const FTerrainSource Source;
        FSurface Result=Source.Below(FVector(P.X,P.Y,Ceiling));
        const auto& Scene=Source.World.Contacts.ForQuery();
        if (Scene.Bodies.IsEmpty()) return Result;
        // Generation is checked before touching the per-thread candidate view.
        const int32 Index=Scene.Support(FVector(P.X,P.Y,Ceiling),Result.Height,Result.Gradient,&Cursor);
        if (Body) *Body=Index;
        return Result;
    }

    const FContactMaterial& Properties(const FVector& P)
    {
        const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
        static const FContactMaterial Default;
        if (Scene.Materials.IsEmpty()) return Default;
        if (!Scene.Bodies.IsEmpty())
        {
            int32 Index;
            const auto Surface=Support(P,10.,&Index);
            if (Index!=INDEX_NONE && FMath::Abs(P.Z-Surface.Height)<15.)
                return Scene.Materials[Scene.Bodies[Index].Material];
        }
        return Scene.Materials[int32(Material(P))];
    }

    const FTrailProfile& FFeature::Profile() const
    {
        return FRideWorld::Get().Contacts.Trails[int32(Kind)-1];
    }

    bool FFeature::Solid() const { return Profile().Solid; }
    double FFeature::TopAt(double T) const
    {
        return FMath::Lerp(A.Z,B.Z,T)+Height*(1.-Profile().Taper*T);
    }
}
