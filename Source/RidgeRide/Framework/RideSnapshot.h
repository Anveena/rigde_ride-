#pragma once

#include "RideClock.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "World/Collision/ContactIdentity.h"

// One binding per immutable resident world and logical round. Rebind after a
// reload, passing the same world key only when resuming that exact instance.
class FRideSnapshot
{
public:
    bool Bind(uint64 World, uint64 Session, const FString& Dependencies);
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
