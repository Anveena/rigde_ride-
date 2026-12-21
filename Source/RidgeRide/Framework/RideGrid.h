#pragma once

#include "Simulation/Bike/BikeSimulation.h"

// Local seats retain their devices and view. A source can replace device input
// for repeatable comparisons, or drive a participant without a controller.
class IRideInputSource
{
public:
    virtual ~IRideInputSource() = default;
    virtual bool At(uint64 Race,FRideIdentity Id,uint64 Step,TConstArrayView<FRideInputEvent>& Out) const = 0;
};

struct FRideEntrant
{
    FRideIdentity Id;
    FVector Position;
    double Yaw=0., Speed=0.;
    FString Rider,Bike,Snow;
    TSharedPtr<const IRideInputSource> Source;
};
