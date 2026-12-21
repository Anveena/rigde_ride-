#pragma once

#include "CoreMinimal.h"

class ARidgeBike;
struct FRidgeItem;

namespace RideDisplay
{
    // The caller always retains local seats. For other riders, either view
    // can acquire the detail lease. Losing it never removes the proxy.
    bool NeedsDetail(const FVector& Origin,TConstArrayView<FVector> Viewers,bool Held=false);
    bool HasProxy(const ARidgeBike& Bike);
    bool Apply(ARidgeBike& Bike,const FRidgeItem& Item,UObject* Mesh);

#if WITH_DEV_AUTOMATION_TESTS
    extern TFunction<bool(const ARidgeBike&)> Hold;
    extern TFunction<void(const ARidgeBike&,const FRidgeItem&,UObject*)> Observe;
    inline bool Defer(const ARidgeBike& Bike) { return Hold && Hold(Bike); }
#else
    inline bool Defer(const ARidgeBike&) { return false; }
#endif
}
