#pragma once

#include "CoreMinimal.h"

namespace ObjectDisplay
{
    // Local to one mesh batch. Only the origin changes between instances of
    // the same size and yaw. Never reuse a translation or an instance ID.
    class FModelPlacement
    {
        struct FEntry
        {
            uint64 YawBits;
            FVector Size,Scale,Offset;
            FQuat Rotation;
        };
        FEntry Entries[4];
        int32 Used=0,Next=0;
        const FVector Pivot,Dimensions;

        const FEntry& Resolve(const FVector& Size,double Yaw)
        {
            const uint64 Bits=FMath::AsUInt(Yaw);
            for (int32 I=0;I<Used;++I)
                if (Entries[I].YawBits==Bits && Entries[I].Size==Size) return Entries[I];

            // Bound both storage and lookup work even for all-unique poses.
            FEntry& Entry=Entries[Next];
            Next=(Next+1)%UE_ARRAY_COUNT(Entries);
            if (Used<UE_ARRAY_COUNT(Entries)) ++Used;
            Entry.YawBits=Bits;
            Entry.Size=Size;
            Entry.Scale=Size/Dimensions;
            const FRotator Rotation(0.,Yaw,0.);
            Entry.Offset=Rotation.RotateVector(Pivot*Entry.Scale);
            Entry.Rotation=FQuat::MakeFromRotator(Rotation);
            return Entry;
        }

    public:
        explicit FModelPlacement(const FBoxSphereBounds& Bounds)
            : Pivot(Bounds.Origin-FVector(0.,0.,Bounds.BoxExtent.Z)), Dimensions(Bounds.BoxExtent*2.) {}

        FTransform At(const FVector& Origin,const FVector& Size,double Yaw)
        {
            const FEntry& Entry=Resolve(Size,Yaw);
            return FTransform(Entry.Rotation,Origin-Entry.Offset,Entry.Scale);
        }
    };
}
