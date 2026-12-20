#pragma once

#include "Debug/RideTraceIdentity.h"
#include "Simulation/Common/RideInput.h"

class FBikeSimulation;
struct FRidgeLaunch;

// Each chunk extends one Recording. A missing footer is always an error.
class FRideInputStream
{
public:
    static FString Preflight(FRidgeLaunch& Launch);
    static bool Load(const FString& Path, int32 Seat, FBikeSimulation& Sim);
    bool Open(const FString& Path, int32 Seat, const FString& Session, const FBikeSimulation& Sim);
    bool Append(TConstArrayView<FRideInputEvent> Inputs);
    bool Flush(bool Final);
    bool Active() const { return !File.IsEmpty(); }
    static constexpr int32 Capacity=8192;

private:
    FString File;
    TArray<FRideInputEvent> Pending;
    int32 Written=0;
};
