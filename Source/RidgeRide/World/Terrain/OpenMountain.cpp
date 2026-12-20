#include "OpenMountain.h"
#include "World/Terrain/WorldDefinition.h"
#include "World/Terrain/MountainData.h"

namespace MountainMap
{
    RideSurface::FSurface FGrid::At(double X,double Y) const
    {
        const double U=FMath::Clamp((X0-X)/Step,0.,double(W-1));
        const double V=FMath::Clamp((Y0-Y)/Step,0.,double(H-1));
        const int32 I=FMath::Min(int32(U),W-2), J=FMath::Min(int32(V),H-2);
        const double A=P[Key(I,J)].Z, B=P[Key(I+1,J)].Z;
        const double C=P[Key(I,J+1)].Z, D=P[Key(I+1,J+1)].Z;
        const double S=U-I, T=V-J;
        if (S+T<=1.)
            return {A+(B-A)*S+(C-A)*T,FVector2D((A-B)/Step,(A-C)/Step)};
        return {D+(C-D)*(1.-S)+(B-D)*(1.-T),FVector2D((C-D)/Step,(B-D)/Step)};
    }

    RideSurface::FSurface FMap::At(double X,double Y) const
    {
        if (!Imported.Faces.IsEmpty()) return Imported.Sample(X,Y);
        RideSurface::FSurface Fine;
        if (Roads.Active() && Roads.Sample(X,Y,Fine))
        {
            RideSurface::FSurface Extra;
            if (Contact.Sample(X,Y,Extra) && Extra.Height>Fine.Height) return Extra;
            return Fine;
        }
        return X>=324800 && X<=504000 && Y>=-288400 && Y<=-19600 ?
            Valley.At(X,Y) : Region.At(X,Y);
    }

    bool MeshRide() { return !Data().Imported.Faces.IsEmpty(); }
    TConstArrayView<FVector2D> Guide() { return Data().Line; }
    const FTrails& Trails() { return Data().Roads; }

    double StartYaw()
    {
        const auto& M=Data();
        const auto& Launch=FRideWorld::Get();
        if (Launch.StartXY.IsSet()) return Launch.StartHeading;
        if (MeshRide()) return FVector(M.Line[1]-M.Line[0],0.).Rotation().Yaw;
        return FVector(M.Line[M.Spawn+6]-M.Line[M.Spawn],0.).Rotation().Yaw;
    }
    FVector Start(double Offset)
    {
        const auto& M=Data();
        const auto& Launch=FRideWorld::Get();
        const FVector2D Base=Launch.StartXY.IsSet() ? Launch.StartXY.GetValue() : M.Line[M.Spawn];
        FVector P=FVector(Base,0.)+FRotator(0,StartYaw(),0).RotateVector(FVector(0.,Offset,0.));
        if (MeshRide())
        {
            // Imported start pens vary in length. Spawn beyond their last divider.
            const int32 AheadCm=FRideWorld::Get().AheadCm;
            P+=FRotator(0,StartYaw(),0).Vector()*double(FMath::Clamp(AheadCm,0,3000));
        }
        P.Z=M.At(P.X,P.Y).Height;
        return P;
    }

    template<typename Allocator>
    static void GatherNearby(FVector P,TArray<FRideCapsule,Allocator>& Out)
    {
        if (Trails().Active()) Trails().Solids(P,Out);
        const FIntPoint Center=Cell(P);
        const auto& M=Data();
        for (int32 I=-1;I<=1;++I)
        for (int32 J=-1;J<=1;++J)
        {
            if (const auto* Walls=M.Solids.Find(Center+FIntPoint(I,J)))
                for (const auto& Post : *Walls)
                    if (FVector::DistSquared2D(P,Post.Start)<FMath::Square(650.)) Out.Add(Post);
            if (const auto* List=M.Cells.Find(Center+FIntPoint(I,J)))
            for (int32 K : *List)
            {
                const FVector Base=M.Trees[K];
                if (FVector::DistSquared2D(P,Base)<FMath::Square(900.) &&
                    !Out.ContainsByPredicate([&](const FRideCapsule& T){ return T.Start.X==Base.X && T.Start.Y==Base.Y; }))
                    Out.Add({Base-FVector(0,0,65),Base+FVector(0,0,650),18.,true,TEXT("tree"),K});
            }
        }
    }

    void Nearby(FVector P,TArray<FRideCapsule>& Out)
    {
        GatherNearby(P,Out);
    }

    double ClearCamera(const FVector& Focus,const FVector& Arm)
    {
        // Keep the common query local to this view. Dense cells can still grow.
        FCameraCapsules Near;
        GatherNearby(Focus,Near);
        if (Arm.SizeSquared2D() > FMath::Square(600.)) GatherNearby(Focus + Arm * .65, Near);
        double Limit=1.;
        for (const auto& Trunk : Near)
        {
            const double T=FMath::Clamp(FVector::DotProduct((Trunk.Start-Focus)*FVector(1,1,0),Arm)
                /FMath::Max(1.,Arm.SizeSquared2D()),0.,1.);
            const FVector Eye=Focus+Arm*T;
            if (Eye.Z<Trunk.End.Z && FVector::DistSquared2D(Eye,Trunk.Start)<FMath::Square(48.))
                Limit=FMath::Min(Limit,FMath::Max(.32,T-.15));
        }
        return Limit;
    }
}

bool RideSurface::Mountain() { return !MountainMap::Guide().IsEmpty(); }
RideSurface::FSurface MountainMap::Sample(double X,double Y) { return MountainMap::Data().At(X,Y); }
