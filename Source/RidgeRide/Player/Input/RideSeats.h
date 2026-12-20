#pragma once

#include "GenericPlatform/GenericPlatformInputDeviceMapper.h"

// Device ownership is independent of local player creation and menu state.
class FRideSeats
{
public:
    static constexpr int32 Count = 2;

    bool HasKeyboard() const { return bKeyboard; }
    FInputDeviceId Pad(int32 Seat) const { return Bindings[Seat].Pad; }
    bool PadConnected(int32 Seat) const { return Bindings[Seat].bConnected; }
    bool Connected(int32 Seat) const { return (Seat == 0 && bKeyboard) || PadConnected(Seat); }

    int32 FindPad(FInputDeviceId Device) const
    {
        if (!Device.IsValid()) return INDEX_NONE;
        for (int32 Seat = 0; Seat < Count; ++Seat)
            if (Pad(Seat) == Device) return Seat;
        return INDEX_NONE;
    }

    int32 ConnectedPadSeat(FInputDeviceId Device) const
    {
        const int32 Seat = FindPad(Device);
        return Seat != INDEX_NONE && PadConnected(Seat) ? Seat : INDEX_NONE;
    }

    // Plan first so a failed CreateLocalPlayer cannot take over a seat.
    int32 SeatForJoin(FInputDeviceId Device, bool Dual) const
    {
        if (!Device.IsValid()) return INDEX_NONE;
        const int32 Existing = FindPad(Device);
        if (Existing != INDEX_NONE) return Existing;
        for (int32 Seat = 0; Seat < (Dual ? Count : 1); ++Seat)
            if (!Connected(Seat)) return Seat;
        return INDEX_NONE;
    }

    void Bind(int32 Seat, FInputDeviceId Device)
    {
        if (Pad(Seat) == Device) Bindings[Seat].bConnected = true;
        else Bindings[Seat] = {Device, true};
    }

    void ClaimKeyboard()
    {
        Bindings[0] = {};
        bKeyboard = true;
    }

    void ReleaseSecond() { Bindings[1] = {}; }

    void ConnectionChanged(int32 Seat, bool ConnectedNow, uint64 Cycles)
    {
        Bindings[Seat].bConnected = ConnectedNow;
        Bindings[Seat].ConnectionCycles = Cycles;
    }

    double Elapsed(uint64 Cycles) const
    {
        // Subtract raw ticks before conversion, even after months of uptime.
        return FPlatformTime::ToSeconds64(Cycles >= RideStartCycles ? Cycles - RideStartCycles : 0);
    }

    void BeginRide(uint64 Cycles) { RideStartCycles = Cycles; }

    // Compare raw device cycles before dispatch, including immediate retry.
    // The menu ignores the ride boundary but still rejects stale pad events.
    bool IsStale(uint64 Timestamp, FInputDeviceId PadDevice, bool InMenu) const
    {
        if (!Timestamp) return false;
        if (!InMenu && Timestamp < RideStartCycles) return true;
        const int32 Seat = FindPad(PadDevice);
        return Seat != INDEX_NONE && Timestamp < Bindings[Seat].ConnectionCycles;
    }

private:
    struct FBinding
    {
        FInputDeviceId Pad = INPUTDEVICEID_NONE;
        bool bConnected = false;
        uint64 ConnectionCycles = 0;
    };

    FBinding Bindings[Count];
    bool bKeyboard = false;
    uint64 RideStartCycles = 0;
};
