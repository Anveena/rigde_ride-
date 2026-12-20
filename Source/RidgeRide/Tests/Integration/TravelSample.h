#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideSnapshot.h"

class URidgeViewport;

struct FTravelSample
{
    static TSharedPtr<FTravelSample> Start(URidgeViewport* View,TArrayView<FBikeSimulation*> Bikes,uint64 Origin);
    bool Record(TArrayView<FBikeSimulation*> Bikes,const FRideClock& Clock);
    TArray<FRideInteraction> Interactions;
    FRideSnapshot Live,Reference;
    uint64 World=0,Round=0,Generation=0;
    FString File,Rows;
};
#endif
