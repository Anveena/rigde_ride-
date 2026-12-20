#pragma once

#include "RideSurface.h"
#include "World/Collision/ContactScene.h"

class FJsonObject;
namespace WorldMessages { class FSpatialStore; }

struct FWorldVisual
{
    uint64 Id=0;
    FString Mesh;
    FVector Origin=FVector::ZeroVector, Size=FVector::ZeroVector, Color=FVector::ZeroVector;
    double Yaw=0.;
    FContactMesh Panel;
    uint64 Part=0; // Stable submesh key for partitioned panels.
#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
    bool Read(const FJsonObject& Data,FContactScene& Scene);
#endif
};

// Immutable terrain and facility data. No mode, player or tuning state.
struct FRideWorld : RideSurface::FCourse
{
    TSharedPtr<const WorldMessages::FSpatialStore> Partition;
    FContactScene Contacts;
    TArray<FWorldVisual> Visuals;
    struct FInspectionPoint { FString Name; FVector2D XY; double Yaw; };
    TArray<FInspectionPoint> InspectionPoints;
    FString Mountain, Trails, ContactLayer, Field, Mesh, Solids;
    int32 AheadCm=140, GuideIndex=0;
    TOptional<FVector2D> StartXY;
    double StartHeading=0.;
    TOptional<double> SnowFromY;
    bool Route=false, Daylight=false, TileMaterials=false;
    double FogStart=0., FogDensity=0.;
    FLinearColor FogColor=FLinearColor::White;
    struct FBand { double Above; RideSurface::ESurface Type; };
    TArray<FBand> Ground;
    RideSurface::ESurface BaseSurface=RideSurface::ESurface::Natural;

    // Longitudinal section ends and measured grades, in UE centimetres.
    struct FSection { double X, Z, Grade; };
    TArray<FSection> Profile;
    TArray<FVector2D> SnowBands;
    double MinX=0., EndX=0., HalfWidth=0.;

    bool InSnowBand(double X) const;
    RideSurface::ESurface Background(double Z) const;
    static const FRideWorld& Get();
};
