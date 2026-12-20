#pragma once
#include "CoreMinimal.h"

namespace RideQuery
{
    enum class EUse : uint8 { Ride=1, Block=2, Occlude=4, Pass=8, All=15 };
    ENUM_CLASS_FLAGS(EUse)
    enum class ELayer : uint8 { Terrain=1, Road=3, Vegetation=4, Object=5, Surface=6 };
    enum class EStatus : uint8 { Ready, Missing, Stale, Invalid };

    // A hit owns its facts, never a slot, page or pointer into a previous world.
    // (World,Id,Part) identifies a component. Id zero is reserved for base terrain.
    struct FHit
    {
        uint64 Id=0,Part=0;
        int32 Face=INDEX_NONE;
        FName Material;
        ELayer Layer=ELayer::Object;
        EUse Uses=EUse::All;
        double Time=0.;
        FVector Point=FVector::ZeroVector,Normal=FVector::ZeroVector;
    };

    struct FResult
    {
        uint64 World=0;
        EStatus Status=EStatus::Invalid;
        TArray<FHit> Hits;
        FString Error;
    };

    // Synchronous game-thread view. A clear path requires Ready AND zero hits.
    // cm, closed intervals, Time in [0,1]. Axis runs from centre to one cap centre.
    struct FQuery
    {
        uint64 World=0;
        static FQuery Current();
        // A speculative query can observe Missing but cannot reject a step.
        bool Speculative=false;
#if WITH_DEV_AUTOMATION_TESTS
        bool Exhaustive=false, Missing=false, Offline=false;
#endif
        FResult Support(FVector P,double Reach=36.,double Drop=10000.) const;
        FResult Sweep(FVector Start,FVector End,FVector Axis,double Radius,EUse Use) const;
        FResult Ray(FVector A,FVector B,EUse Use) const { return Sweep(A,B,FVector::ZeroVector,0.,Use); }
        FResult Overlap(FVector P,FVector Axis,double Radius,EUse Use) const { return Sweep(P,P,Axis,Radius,Use); }
        FResult Occlusion(FVector A,FVector B,double Radius=0.) const { return Sweep(A,B,FVector::ZeroVector,Radius,EUse::Occlude); }
        // Broad phase only. Point is the component bounds centre, no face/normal.
        FResult Nearby(FBox Bounds,EUse Use) const;
        // Evaluate one proposed foot position. No search order or spawn policy.
        FResult Safe(FVector Feet,double Reach,double Drop,double Radius,double HalfHeight) const;
        double CameraLimit(FVector Focus,FVector Arm) const;
    };
}
