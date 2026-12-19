#pragma once

#include "World/Terrain/RideSurface.h"

// Optional standalone preview. The height query is used hundreds of times per wheel step.
struct FMeshRide
{
    struct FFace
    {
        FVector A, B, C;
        FVector2D Slope;
        double InvDet;
    };
    TArray<FFace> Faces;
    TMap<FIntPoint,TArray<int32>> Bins;
    TMap<FIntPoint,TArray<int32>> FineBins;
    TArray<FVector> Route;
    bool Load(const FString& Path, TArray<FVector2D>& Guide);
    RideSurface::FSurface Sample(double X, double Y, TOptional<double> Ceiling={}) const;
};
