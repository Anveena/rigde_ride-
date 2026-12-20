#pragma once

#include "CoreMinimal.h"
class FBikeSimulation;

struct FRideTraceIdentity
{
    FString Build, Content, Initial;

    static FRideTraceIdentity Manifest();
    static FRideTraceIdentity Get(const FBikeSimulation& Sim);
    bool Valid() const { return !Build.IsEmpty() && !Content.IsEmpty() && !Initial.IsEmpty(); }
};
