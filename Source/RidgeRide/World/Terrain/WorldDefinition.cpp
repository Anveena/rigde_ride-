#include "WorldDefinition.h"

bool FRideWorld::InSnowBand(double X) const
{
    for (const auto& Band : SnowBands) if (X>=Band.X && X<Band.Y) return true;
    return false;
}

RideSurface::ESurface FRideWorld::Background(double Z) const
{
    for (int32 I=Ground.Num()-1; I>=0; --I) if (Z>Ground[I].Above) return Ground[I].Type;
    return BaseSurface;
}
