#pragma once

#include "CoreMinimal.h"

namespace RideQuery
{
    struct FContact
    {
        double Time=1.;
        FVector Normal=FVector::ZeroVector, Point=FVector::ZeroVector;
    };

    // The moving capsule has endpoints Center +/- Axis. Translation only.
    // Zero Axis gives a sphere, zero Axis and Radius a ray. Both ends of
    // [0,1] count. Point is on the stationary shape, Normal points outwards.
    bool Triangle(FVector Start,FVector End,FVector Axis,double Radius,
        FVector A,FVector B,FVector C,FContact& Out);
    bool Capsule(FVector Start,FVector End,FVector Axis,double Radius,
        FVector A,FVector B,double OtherRadius,FContact& Out);
}
