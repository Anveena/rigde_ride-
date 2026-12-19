#pragma once

#include "CoreMinimal.h"

// Ground frame shared by wheel and snow contact solvers.
// Front/rear positions and gaps are only populated for bikes.
struct FRideSupport
{
    FVector Front = FVector::ZeroVector;
    FVector Rear = FVector::ZeroVector;
    double FrontGap = 0.0;
    double RearGap = 0.0;
    double Height = 0.0; // Support height in centimetres
    double Pitch = 0.0;
    double Roll = 0.0;
};
