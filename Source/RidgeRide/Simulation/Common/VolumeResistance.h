#pragma once
#include "World/Collision/ContactScene.h"

// One reusable work area per simulation. Nothing here describes a previous contact.
struct FVolumeResistance
{
    void Prepare(int32 Capacity)
    {
        Query.List.Reserve(Capacity);
        Query.Spans.Reserve(Capacity);
        Cuts.Reserve(2*Capacity);
    }
    double Integrate(const FContactScene& Scene,const FVector& A,const FVector& B,int32& Body);
private:
    FVolumeQuery Query;
    TArray<double,TInlineAllocator<16>> Cuts;
};
