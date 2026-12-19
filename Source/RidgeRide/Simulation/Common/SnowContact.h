#pragma once

#include "RideState.h"

namespace SnowContact
{
    inline double HalfLength(ERideRig Rig) { return Rig == ERideRig::Board ? 78. : 87.; }
    inline double HalfWidth(ERideRig Rig) { return Rig == ERideRig::Board ? 13. : 5.5; }
    inline double Lane(int32 I) { return I == 0 ? -19. : 19.; }
    void Measure(FRideState& State, bool InFlight = false);
    void Ground(FRideState& State);
}
