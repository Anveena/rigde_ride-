#pragma once
#include "World/Terrain/RideSurface.h"

struct FRideWorld;
struct FRideState;
struct FRideCapsule;

namespace MountainMap
{
    FIntPoint ObjectCell(FVector P);
    using FCameraCapsules = TArray<FRideCapsule,TInlineAllocator<8>>;
    struct FFieldWriter;
    using RideSurface::ESurface;
    using RideSurface::EObject;
    using RideSurface::FFeature;
    struct FTrails
    {
        static constexpr int32 Dim=16;
        struct FNode { int32 Z; uint8 Mat,Light,R,G,B; };
        TArray<FIntPoint> Tiles;
        TArray<int32> Lookup;
        TArray<FNode> Nodes;
        struct FPiste { int16 Lateral; int32 Station; uint8 Powder,Groom,Rut,Snow; };
        TArray<FPiste> Piste;
        struct FGroundMix { uint8 Scree,Duff,Worn,Verge; };
        TArray<FGroundMix> GroundMix;
        TArray<FFeature> Objects;
        TArray<FIntPoint> Forks;
        TMap<FIntPoint,TArray<int32>> Local;
        const TArray<int32>* NearbyFeatures(FVector P) const;
        uint32 DataCRC=0;
        bool Load(const FString& Path,uint32 MapCRC,int32 LineCount);
        bool Active() const { return !Tiles.IsEmpty(); }
        int32 Tile(int32 X,int32 Y) const { return Active() ? Lookup[Y*1008+X] : INDEX_NONE; }
        bool Sample(double X,double Y,RideSurface::FSurface& Surface) const;
        ESurface Material(FVector P) const;
        ESurface Material(FVector P,const FRideWorld& World) const;
        template<typename Allocator>
        void Solids(FVector P,TArray<FRideCapsule,Allocator>& Out) const;
        ESurface Paint(FVector P) const;
#if WITH_EDITOR
        void Bake(FFieldWriter& Owner,const FString& Relief,const FString& PisteMat,TConstArrayView<FVector2D> Line) const;
#endif
    };
    const FTrails& Trails();
}
