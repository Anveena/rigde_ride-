#pragma once
#include "World/Terrain/RideSurface.h"

struct FRideState;
namespace SurfaceResponse
{
    double Drag(const FRideState& State);
    FVector Contact(FRideState& State,const FRideState& Before,RideSurface::FNearby Features);
}
