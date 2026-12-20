#pragma once
#include "CoreMinimal.h"

struct FRideCapsule;
namespace MountainMap { struct FMap; }

namespace RideQuery
{
    void Obstacles(const MountainMap::FMap& Map,const FBox& Bounds,bool Exhaustive,
        TFunctionRef<void(const FRideCapsule&,uint64,uint64,int32,FName,bool)> Visit);
}
