#pragma once

#include "World/Terrain/RideSurface.h"
class UMaterialInterface;
struct FRideCapsule;

namespace MountainMap
{
    RideSurface::FSurface Sample(double X, double Y);
    bool MeshRide();
    FVector Start(double Offset);
    double StartYaw();
    TConstArrayView<FVector2D> Guide();
    void Nearby(FVector P,TArray<FRideCapsule>& Out);
    double ClearCamera(const FVector& Focus,const FVector& Arm);
}
