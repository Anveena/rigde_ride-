#pragma once

#include "Simulation/Common/RideSupport.h"

namespace BikeContact
{
    // Shared by the proxy mesh and the contact solver (cm).
    inline constexpr double HalfBase = 57.5;
    inline constexpr double Radius = 35.0;
    inline constexpr double HalfWidth = 4.25;

    FRideSupport Measure(const FVector& Position, double Yaw, double Pitch, double Roll);
    FRideSupport Ground(const FVector& Position, double Yaw, double Lean, double LiftPitch);
}
