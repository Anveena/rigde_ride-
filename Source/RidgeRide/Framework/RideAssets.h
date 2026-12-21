#pragma once

#include "CoreMinimal.h"
#include "RideVideoMemory.h"

struct FRidgeItem;
struct FGridVisibility;
struct FStreamableHandle;

namespace RideAssets
{
    inline constexpr auto Floor = TEXT("/Game/RidgeRide/UI/Selection/Turntables/M_ShowroomSlate.M_ShowroomSlate");
    inline constexpr auto Wall = TEXT("/Game/RidgeRide/UI/Selection/Turntables/M_ShowroomWall.M_ShowroomWall");
    inline constexpr auto Cards = TEXT("/Game/RidgeRide/UI/Selection/Turntables/T_LoadoutCards.T_LoadoutCards");

    enum class EKind : uint8 { Body, Equipment, Animation, Material, Texture };
    struct FNeed
    {
        FString Path;
        EKind Kind;
        bool ReserveOnly = false;
        bool operator==(const FNeed&) const = default;
    };
    struct FRequest
    {
        FString Selection;
        TArray<FNeed> Needs;
        bool Room = false;
        FString Bike = TEXT("-");
        bool operator==(const FRequest&) const = default;
    };
    struct FTicket
    {
        uint64 World = 0, Generation = 0;
        int32 Seat = INDEX_NONE;
        bool operator==(const FTicket&) const = default;
    };
    enum class EStatus : uint8 { Expired, Pending, Ready, Failed };

    // One pool per viewport world. No completion delegate owns a preview, pawn or viewport.
    class FPool
    {
    public:
        explicit FPool(uint64 Epoch, FRideMemoryBudget Limits);
        ~FPool();
        FTicket Select(int32 Seat, FRequest Request);
        FTicket Ride(int32 Seat, const FRidgeItem& Rider, const FRidgeItem& Cycle, const FRidgeItem* Snow,
            bool Local, const FVector& Position, TConstArrayView<FVector> Views);
        void Drop(int32 Seat);
        void Pump(int32 MaxInFlight = 12);
        void PrimeTravel();
        uint64 Epoch() const { return World; }
        EStatus Status(FTicket Ticket) const;
        UObject* Get(FTicket Ticket, const FString& Path) const;
        int32 Count() const { return Assets.Num(); }
        int32 Users(const FString& Path) const;
        int32 Reads = 0;
    private:
#if WITH_DEV_AUTOMATION_TESTS
        friend struct ::FGridVisibility;
#endif
        struct FSlot { FTicket Ticket; FRequest Request; bool Denied = false; };
        struct FAsset
        {
            TSharedPtr<FStreamableHandle> Handle;
            TWeakObjectPtr<UObject> Object;
            int32 Users = 0, VisibleUsers = 0;
            bool Failed = false, Loaded = false;
            double Start = 0.;
            FRideMemoryBudget Cost;
        };
        void Release(const FRequest& Request);
        const FSlot* Current(FTicket Ticket) const;
        TMap<int32, FSlot> Slots;
        TMap<FString, FAsset> Assets;
        uint64 World;
        static inline uint64 Serial = 0; // menu worlds can all have epoch zero
        FRideMemoryBudget Free;
    };
}
