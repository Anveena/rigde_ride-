#include "QueryObstacles.h"
#include "World/Collision/ContactIdentity.h"
#include "World/Collision/ContactScene.h"
#include "World/Terrain/MountainData.h"

namespace RideQuery
{
    void Obstacles(const MountainMap::FMap& Map,const FBox& Bounds,bool Exhaustive,
        TFunctionRef<void(const FRideCapsule&,uint64,uint64,int32,FName,bool)> Visit)
    {
        static const FName Wood(TEXT("Wood")), Natural(TEXT("Natural")), Trail(TEXT("Trail"));
        auto Intersects=[&](const FRideCapsule& Shape)
        {
            return (FBox(Shape.Start,Shape.Start)+Shape.End).ExpandBy(Shape.Radius).Intersect(Bounds);
        };
        auto CellCount=[](FIntPoint Lo,FIntPoint Hi)
        {
            return (int64(Hi.X)-Lo.X+1)*(int64(Hi.Y)-Lo.Y+1);
        };

        // Match the capsules of GatherNearby. Walk the swept extent instead
        // of sampling a rider's neighbourhood at the ends of the cast.
        auto Tree=[&](int32 I)
        {
            const FVector P=Map.Trees[I];
            const FRideCapsule Shape{P-FVector(0,0,65),P+FVector(0,0,650),18.,true,TEXT("tree"),I};
            if (!Intersects(Shape)) return;
            const auto Key=FContactIdentity::TreeKey(P);
            Visit(Shape,Key.Key,Key.Value,0,Wood,true);
        };
        if (!Map.Trees.IsEmpty())
        {
            const auto Lo=MountainMap::Cell(Bounds.Min-FVector(18.));
            const auto Hi=MountainMap::Cell(Bounds.Max+FVector(18.));
            if (Exhaustive || CellCount(Lo,Hi)>Map.Cells.Num()+64LL)
            {
                for (int32 I=0;I<Map.Trees.Num();++I) Tree(I);
            }
            else
            {
                for (int32 X=Lo.X;X<=Hi.X;++X)
                for (int32 Y=Lo.Y;Y<=Hi.Y;++Y)
                    if (const auto* Bucket=Map.Cells.Find({X,Y}))
                        for (int32 I : *Bucket) Tree(I);
            }
        }

        auto Posts=[&](const TArray<FRideCapsule>& Bucket)
        {
            for (const auto& Shape : Bucket)
            {
                if (!Intersects(Shape)) continue;
                const auto Key=FContactIdentity::PostKey(Shape);
                Visit(Shape,Key.Key,Key.Value,0,Natural,false);
            }
        };
        if (!Map.Solids.IsEmpty())
        {
            // A field post belongs only to its start cell, even when tilted.
            const auto Lo=MountainMap::Cell(Bounds.Min-FVector(Map.PostReach));
            const auto Hi=MountainMap::Cell(Bounds.Max+FVector(Map.PostReach));
            if (Exhaustive || CellCount(Lo,Hi)>Map.Solids.Num()+64LL)
            {
                for (const auto& Entry : Map.Solids) Posts(Entry.Value);
            }
            else
            {
                for (int32 X=Lo.X;X<=Hi.X;++X)
                for (int32 Y=Lo.Y;Y<=Hi.Y;++Y)
                    if (const auto* Bucket=Map.Solids.Find({X,Y})) Posts(*Bucket);
            }
        }

        const auto& Roads=Map.Roads;
        if (Roads.Objects.IsEmpty()) return;
        auto Feature=[&](int32 I)
        {
            const auto& O=Roads.Objects[I];
            const auto& Profile=O.Profile();
            TOptional<TPair<uint64,uint64>> Key;
            auto Emit=[&](const FRideCapsule& Shape,int32 Face)
            {
                if (!Intersects(Shape)) return;
                if (!Key) Key=FContactIdentity::TrailKey(O);
                Visit(Shape,Key->Key,Key->Value,Face,Trail,false);
            };
            if (Profile.Solid)
            {
                for (int32 J=0;J<Profile.Posts;++J)
                {
                    const FVector P=Profile.Posts==1 ? (O.A+O.B)*.5 :
                        FMath::Lerp(O.A,O.B,double(J)/(Profile.Posts-1));
                    Emit({P-FVector(0,0,45),P+FVector(0,0,O.Height-Profile.Radius),
                        Profile.Radius,true,TEXT("trail"),I},J);
                }
            }
            else
            {
                // Read-only proxy with the legacy XY radius and tapered top.
                // Grounded and strike rules remain in SurfaceResponse.
                const double R=Profile.Radius+O.Height*Profile.HeightScale;
                Emit({FVector(O.A.X,O.A.Y,O.TopAt(0.)-R),FVector(O.B.X,O.B.Y,O.TopAt(1.)-R),
                    R,false,TEXT("trail"),I},0);
            }
        };

        const auto Lo=MountainMap::ObjectCell(Bounds.Min);
        const auto Hi=MountainMap::ObjectCell(Bounds.Max);
        if (Exhaustive || CellCount(Lo,Hi)>Roads.Local.Num()+64LL)
        {
            for (int32 I=0;I<Roads.Objects.Num();++I) Feature(I);
            return;
        }
        // The loader indexes the midpoint and its eight neighbours. Half
        // length <= 425 cm and effective radius <= 900 cm fit the 1600 cm
        // halo. Visit only the closest queried cell to avoid repeats.
        for (int32 X=Lo.X;X<=Hi.X;++X)
        for (int32 Y=Lo.Y;Y<=Hi.Y;++Y)
        {
            const auto* Bucket=Roads.Local.Find({X,Y});
            if (!Bucket) continue;
            for (int32 I : *Bucket)
            {
                const auto& O=Roads.Objects[I];
                const auto C=MountainMap::ObjectCell((O.A+O.B)*.5);
                if (X==FMath::Clamp(C.X,Lo.X,Hi.X) && Y==FMath::Clamp(C.Y,Lo.Y,Hi.Y)) Feature(I);
            }
        }
    }
}
