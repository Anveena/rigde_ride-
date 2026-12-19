#pragma once
#include "Simulation/Bike/BikeSimulation.h"

// Inject individual key transitions through the fixed-step event queue.
namespace StyleTest
{
    inline void Chord(FBikeSimulation& B, double Time, uint8 Code, double Hold=.008)
    {
        using A = ERideAction;
        if (Code>=64)
        {
            const A First = Code==64 ? A::SteerLeft : Code==65 ? A::WeightForward : A::WeightBack;
            const A Next = Code==64 ? A::SteerRight : Code==65 ? A::WeightBack : A::WeightForward;
            B.Enqueue({Time,A::AirRT,1});
            B.Enqueue({Time+.001,First,1});
            B.Enqueue({Time+.003,First,0});
            B.Enqueue({Time+.004,Next,1});
            B.Enqueue({Time+.006,Next,0});
            B.Enqueue({Time+Hold,A::AirRT,0});
            return;
        }
        for (int32 Bit=0; Bit<6; ++Bit)
        {
            if (!(Code & (1<<Bit))) continue;
            const A Button = A(int32(A::AirLB)+Bit);
            B.Enqueue({Time,Button,1});
            B.Enqueue({Time+Hold,Button,0});
        }
    }
}
