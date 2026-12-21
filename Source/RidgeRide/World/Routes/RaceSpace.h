#pragma once

#include "World/Collision/WorldQuery.h"

namespace RideCourse
{
    using RideQuery::EStatus;
    struct FView
    {
        RideQuery::FQuery Query;
        uint64 Revision=0;
    };
    struct FGrid { uint32 Seat; FVector Feet; double Yaw; };
    struct FGate { FVector Center,Normal; double Width,Height; };
    struct FStart { FBox Bounds; TArray<FGrid> Grid; FGate Finish; };
    struct FPassage
    {
        uint64 Step=0;
        int32 Direction=0; // zero means no plane crossing
        double Fraction=0.;
        FVector Point=FVector::ZeroVector;
        bool Inside=false;
    };
    struct FTurn { uint32 Edge; double Curvature; }; // signed radians/cm at the junction
    struct FSegment
    {
        uint32 Id,From,To,FromLevel,ToLevel;
        FVector A,B;
        double Width,Length,ToFinish; // shortest directed distance from B
        TArray<FTurn> Next;
    };
    enum class EZone : uint8 { Takeoff=1, Landing=2, Restricted=3 };
    struct FZone { uint32 Id; EZone Kind; FBox Bounds; };
    struct FAnchor { uint32 Id; FVector Feet; };
    struct FFacts
    {
        bool InStart=false;
        TArray<FZone> Zones;
        TOptional<RideQuery::FHit> Ground;
        TArray<RideQuery::FHit> Obstacles;
        // No segment is a valid free choice. Never snap to a remote route.
        TOptional<FSegment> Segment;
        FVector Direction=FVector::ZeroVector;
        double Along=0.,Remaining=0.,Grade=0.;
    };

    // One immutable publication. All reads require the same G20 world and
    // content revision. Non-Ready reads always clear their outputs.
    class FSpace
    {
    public:
        EStatus Open(TConstArrayView<uint8> Bytes,FView View,FString& Error);
        EStatus Layout(FView View,TOptional<FStart>& Out) const;
        EStatus Route(FView View,TArray<FSegment>& Out) const;
        EStatus Inspect(FView View,FVector Feet,FVector LookAhead,FFacts& Out) const;
        EStatus Recovery(FView View,FVector Near,double Range,TArray<FAnchor>& Out) const;
        // Adjacent committed poses only. Step names the second pose.
        EStatus Cross(FView View,uint64 Step,FVector Before,FVector After,FPassage& Out) const;
    private:
        struct FData;
        TSharedPtr<const FData> Data;
        bool Matches(FView View) const;
    };
}
