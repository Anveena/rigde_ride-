#pragma once

#include "OpenMountain.h"
#include "MeshRide.h"
#include "ContactLayer.h"
#include "World/Trails/MountainTrails.h"
#include "Simulation/Bike/BikeInteractions.h"

struct FRideWorld;

namespace MountainMap
{
    // ALP1 stores each vertex as a height in cm followed by four color bytes.
    struct FPoint { int32 Z; uint8 R,G,B,A; };
    struct FGrid
    {
        int32 W,H,Step,X0,Y0;
        TArray<FPoint> P;
        int32 Key(int32 U,int32 V) const { return V*W+U; }
        FVector Vertex(int32 U,int32 V) const { return FVector(X0-U*Step,Y0-V*Step,P[Key(U,V)].Z); }
        RideSurface::FSurface At(double X, double Y) const;
    };

    inline FIntPoint Cell(const FVector& P)
    {
        constexpr double CellSizeCm = 2000.;
        return {FMath::FloorToInt32(P.X / CellSizeCm), FMath::FloorToInt32(P.Y / CellSizeCm)};
    }

    // The loader constructs one map. Queries and rendering only see Data() as const.
    struct FMap
    {
        FMeshRide Imported;
        FRideContactLayer Contact;
        FGrid Region{1009,757,1400,705600,529200,{}};
        FGrid Valley{513,769,350,504000,-19600,{}};
        FTrails Roads;
        TArray<FVector2D> Line;
        TArray<FVector> Trees;
        TMap<FIntPoint,TArray<int32>> Cells;
        int64 VisualOffset=0;
        TMap<FIntPoint,TArray<FRideCapsule>> Solids;
        double PostReach=0.; // XY distance from the indexed base to the farthest point.
        void AddPost(const FRideCapsule& Post)
        {
            PostReach=FMath::Max(PostReach,FVector::Dist2D(Post.Start,Post.End)+Post.Radius);
            Solids.FindOrAdd(Cell(Post.Start)).Add(Post);
        }
        int32 Spawn=0;
        void AddTree(const FVector& P) { Cells.FindOrAdd(Cell(P)).Add(Trees.Add(P)); }

        RideSurface::FSurface At(double X, double Y) const;
        bool Load(const FRideWorld& World);
        bool Prepare(const FRideWorld& World,FString& Error);
#if !UE_BUILD_SHIPPING
        bool LoadMeshSolids(const FString& File);
#endif

    private:
        bool LoadLayers(const FRideWorld& World,uint32 TerrainCRC);
    };

    const FMap& Data();
}
