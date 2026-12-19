#pragma once
#include "Simulation/Bike/BikeSimulation.h"

namespace MountainRideInput
{
    // Ejection can leave the bike uphill. Walk back to it using normal
    // direction controls instead of resetting or teleporting the rider.
    inline void Recover(FBikeSimulation& Bike,double Time)
    {
        const auto& S=Bike.GetState();
        const FVector Toward=FRotator(0,S.Yaw,0).UnrotateVector((S.Position-S.Recovery.Rider).GetSafeNormal2D());
        Bike.Enqueue({Time,ERideAction::Pedal,float(FMath::Max(0.,Toward.X))});
        Bike.Enqueue({Time,ERideAction::Brake,float(FMath::Max(0.,-Toward.X))});
        Bike.Enqueue({Time,ERideAction::Steer,float(Toward.Y)});
    }
}
