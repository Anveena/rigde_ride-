#pragma once

namespace RideUnits
{
    constexpr double ToKmh(double CmPerSecond) { return CmPerSecond * .036; }
    constexpr double FromKmh(double Kmh) { return Kmh / .036; }
    constexpr double ToMeters(double Centimeters) { return Centimeters * .01; }
    constexpr double FromMeters(double Meters) { return Meters * 100.; }
}
