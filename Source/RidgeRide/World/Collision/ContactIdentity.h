#pragma once

#include "CoreMinimal.h"

struct FRideWorld;
struct FRideCapsule;
namespace RideSurface { struct FFeature; }

// Bound once per immutable world. The snapshot envelope supplies the world
// instance, and the impact source distinguishes objects, trees and trail pieces.
class FContactIdentity
{
public:
    static TPair<uint64,uint64> TreeKey(FVector Base);
    static TPair<uint64,uint64> TrailKey(const RideSurface::FFeature& O);
    static TPair<uint64,uint64> PostKey(const FRideCapsule& Post);
    FString Digest;
    bool Build(const FRideWorld& World);
    bool Current(const FRideWorld& World) const;
    bool Encode(const TCHAR* Source,int32 Slot,uint64& Id,uint64& Part) const;
    bool Decode(const TCHAR* Source,uint64 Id,uint64 Part,int32& Slot) const;

private:
    using FKey=TPair<uint64,uint64>;
    struct FTable
    {
        TArray<FKey> Keys;
        TMap<FKey,int32> Slots;
        bool Add(FKey Key);
    };
    FTable Objects,Trees,Trails;
    int32 Resident=0;
    const FTable* Table(const TCHAR* Source) const;
    uint64 Generation=0;
};
