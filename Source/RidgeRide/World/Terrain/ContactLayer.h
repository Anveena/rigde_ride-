#pragma once
#include "RideSurface.h"

// Sparse, fixed diagonal triangles on the fine trail grid. Heights are absolute cm.
class FRideContactLayer
{
    struct FPatch
    {
        float Z[100];
        uint8 Mask[84];
    };
    TMap<FIntPoint,FPatch> Tiles;
public:
    bool HasPatch(FIntPoint Key) const { return Tiles.Contains(Key); }
    uint32 DataCRC=0;
    bool Load(const FString& Path, uint32 TerrainCRC);
    bool Sample(double X,double Y,RideSurface::FSurface& Out) const;
};
