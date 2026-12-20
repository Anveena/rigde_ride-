#pragma once
#include "CoreMinimal.h"

struct FRideWorld;
namespace MountainMap { struct FMap; }

namespace RideQuery
{
    void TerrainTriangles(const FRideWorld& World,const MountainMap::FMap& Map,const FBox& Bounds,
        TFunctionRef<void(FVector,FVector,FVector,bool /*Road*/)> Visit);
}
