#pragma once

#include "RideClock.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "World/Collision/ContactIdentity.h"

// One binding per immutable resident world and logical round. Rebind after a
// reload, passing the same world key only when resuming that exact instance.
class FRideSnapshot
{
public:
    // Collect disjoint startup columns before resuming a partitioned session.
    // This does not install state. Restore still validates all IDs and dependencies.
    static bool ResumeAreas(TConstArrayView<uint8> Bytes,TArray<FVector>& Positions,TArray<FVector>& Velocities);
    bool Bind(uint64 World, uint64 Session, const FString& Dependencies);
#if WITH_DEV_AUTOMATION_TESTS
    bool RefreshTestWindow(uint64 World, uint64 Session);
#endif
    bool Capture(TArrayView<FBikeSimulation*> Bikes, const FRideClock& Clock, TArray<uint8>& Bytes);
    bool Restore(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock, double Now, TConstArrayView<uint8> Bytes);
    bool Sample(TArrayView<FBikeSimulation*> Bikes, FString& State, FString& Events, FString& Contacts,
                TConstArrayView<FRideInteraction> Interactions = {});
    FString Error;

private:
    bool Fail(const TCHAR* Why) { Error=Why; return false; }
    bool Roster(TArrayView<FBikeSimulation*> Bikes, TArray<FBikeSimulation*>& Sorted);
    uint64 Instance=0, Round=0;
    FString Build, Content;
    FContactIdentity References;
};
