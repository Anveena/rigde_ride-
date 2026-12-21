#include "RideAssets.h"
#include "Animation/AnimSequence.h"
#include "Engine/AssetManager.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/StreamableManager.h"
#include "Engine/Texture2D.h"
#include "Loadout/RidgeCatalog.h"
#include "Materials/MaterialInterface.h"
#include "Vehicles/Bike/RideDisplay.h"

namespace RideAssets
{
    // Per direct root, including its material/texture imports. Calibrated against the
    // cooked closure report. A capture target belongs to one view even for a shared mesh.
    constexpr int64 Unit = 1024 * 1024;
    constexpr FRideMemoryBudget Capture{4*Unit, 32*Unit};
    static FRideMemoryBudget Reserve(EKind Kind)
    {
        switch (Kind)
        {
        case EKind::Body:
        case EKind::Equipment: return {96*Unit, 64*Unit};
        case EKind::Texture: return {16*Unit, 12*Unit};
        case EKind::Material: return {4*Unit, 4*Unit};
        default: return {Unit, Unit};
        }
    }

    static bool Matches(UObject* Object, EKind Kind)
    {
        if (!IsValid(Object)) return false;
        switch (Kind)
        {
        case EKind::Body: return Object->IsA<USkeletalMesh>();
        case EKind::Equipment: return Object->IsA<UStaticMesh>();
        case EKind::Texture: return Object->IsA<UTexture2D>();
        case EKind::Animation: return Object->IsA<UAnimSequence>();
        case EKind::Material: return Object->IsA<UMaterialInterface>();
        }
        return false;
    }

    FPool::FPool(uint64 Epoch, FRideMemoryBudget Limits) : World(Epoch), Free(Limits)
    {
        UE_LOG(LogTemp, Display, TEXT("GearBudget world=%llu cpu=%lld gpu=%lld"), World, Free.Cpu, Free.Gpu);
    }

    FPool::~FPool()
    {
        for (const auto& It : Slots) if (!It.Value.Denied) Release(It.Value.Request);
        UE_LOG(LogTemp, Display, TEXT("GearClose world=%llu roots=%d reads=%d cpu=%lld gpu=%lld"),
            World, Assets.Num(), Reads, Free.Cpu, Free.Gpu);
    }

    void FPool::Release(const FRequest& Request)
    {
        if (Request.Room) Free.Credit(Capture);
        for (const auto& Need : Request.Needs)
        {
            auto& Asset = Assets.FindChecked(Need.Path);
            if (!Need.ReserveOnly) --Asset.VisibleUsers;
            if (--Asset.Users) continue;
            const bool Pending = Asset.Handle && !Asset.Handle->HasLoadCompleted();
            bool SharedBatch = false;
            if (Pending)
                for (const auto& Pair : Assets)
                    SharedBatch |= Pair.Value.Users && Pair.Value.Handle == Asset.Handle;
            if (Pending && !SharedBatch) Asset.Handle->CancelHandle();
            Free.Credit(Asset.Cost);
            Assets.Remove(Need.Path);
            UE_LOG(LogTemp, Display, TEXT("GearRelease world=%llu cancelled=%d roots=%d path=%s"),
                World, int32(Pending), Assets.Num(), *Need.Path);
        }
    }

    void FPool::Drop(int32 Seat)
    {
        if (auto* Slot = Slots.Find(Seat))
        {
            if (!Slot->Denied) Release(Slot->Request);
            UE_LOG(LogTemp, Display, TEXT("GearDrop world=%llu seat=%d gen=%llu"), World, Seat+1, Slot->Ticket.Generation);
            Slots.Remove(Seat);
        }
    }

    FTicket FPool::Select(int32 Seat, FRequest Request)
    {
        check(IsInGameThread());
        FSlot& Slot = Slots.FindOrAdd(Seat);
        if (!Slot.Denied && Slot.Ticket.Generation && Slot.Request == Request) return Slot.Ticket;
        // Acquire before releasing so adjacent choices and the starting grid retain common roots.
        if (Request.Room) Free.Debit(Capture);
        for (const auto& Need : Request.Needs)
        {
            FAsset& Asset = Assets.FindOrAdd(Need.Path);
            if (!Need.ReserveOnly) ++Asset.VisibleUsers;
            if (!Asset.Users++)
            {
                Asset.Cost = Reserve(Need.Kind);
                Free.Debit(Asset.Cost);
            }
        }
        if (!Slot.Denied) Release(Slot.Request);
        Slot.Ticket = {World, ++Serial, Seat};
        Slot.Request = MoveTemp(Request);
        Slot.Denied = Free.Cpu < 0 || Free.Gpu < 0;
        if (Slot.Denied) Release(Slot.Request);
        UE_LOG(LogTemp, Display, TEXT("GearSelect world=%llu seat=%d gen=%llu id=%s denied=%d roots=%d cpu=%lld gpu=%lld room=%d cards=%d bike=%s"),
            World, Seat+1, Serial, *Slot.Request.Selection, int32(Slot.Denied), Assets.Num(), Free.Cpu, Free.Gpu,
            int32(Slot.Request.Room), int32(Slot.Request.Needs.Contains(FNeed{Cards,EKind::Texture})), *Slot.Request.Bike);
        return Slot.Ticket;
    }

    FTicket FPool::Ride(int32 Seat, const FRidgeItem& Rider, const FRidgeItem& Cycle, const FRidgeItem* Snow,
        bool Local, const FVector& Position, TConstArrayView<FVector> Views)
    {
        if (!Local && !RideDisplay::NeedsDetail(Position, Views, Slots.Contains(Seat)))
        {
            Drop(Seat);
            return {};
        }
        FRequest Request{Rider.Id + TEXT("/") + Cycle.Id,
            {{Cycle.Mesh, EKind::Equipment}, {Rider.Mesh, EKind::Body}}};
        if (Snow)
        {
            Request.Selection += TEXT("/") + Snow->Id;
            Request.Needs.Insert(FNeed{Snow->Mesh, EKind::Equipment}, 1);
        }
        return Select(Seat, MoveTemp(Request));
    }

    // The local grid is immutable from travel commit through OpenLevel. Submit
    // its deduplicated roots together before UE drains the level loading queue.
    // No pending candidate owns assets and no fixed step waits on a handle.
    void FPool::PrimeTravel()
    {
        check(IsInGameThread() && !Reads);
        if (Assets.IsEmpty()) return;
        TArray<FSoftObjectPath> Paths;
        for (const auto& It : Assets) Paths.Emplace(It.Key);
        const double Start = FPlatformTime::Seconds();
        auto Batch = UAssetManager::GetStreamableManager().RequestAsyncLoad(MoveTemp(Paths));
        for (auto& It : Assets)
        {
            It.Value.Start = Start;
            It.Value.Handle = Batch;
            It.Value.Failed = !Batch;
            ++Reads;
            UE_LOG(LogTemp, Display, TEXT("GearRequest world=%llu users=%d issued=%d path=%s"),
                World, It.Value.Users, int32(Batch.IsValid()), *It.Key);
        }
    }

    // Coalesce all input changes before submitting I/O. Poll exclusively on the game
    // thread. A revoked ticket cannot publish even if UE finishes a cancelled package.
    void FPool::Pump(int32 MaxInFlight)
    {
        int32 InFlight = 0;
        for (auto& It : Assets)
        {
            auto& Asset = It.Value;
            if (!Asset.Handle || Asset.Failed || Asset.Loaded) continue;
            if (!Asset.Handle->HasLoadCompleted())
            {
                if (FPlatformTime::Seconds() - Asset.Start < 15.) { ++InFlight; continue; }
                Asset.Handle->CancelHandle();
                Asset.Failed = true;
            }
            auto* Object = Asset.Failed ? nullptr : FSoftObjectPath(It.Key).ResolveObject();
            Asset.Failed = !IsValid(Object);
            if (!Asset.Failed)
            {
                Asset.Loaded = true;
                Asset.Object = Object;
                UE_LOG(LogTemp, Display, TEXT("GearLoaded world=%llu bytes=%llu path=%s"), World,
                    uint64(Object->GetResourceSizeBytes(EResourceSizeMode::Exclusive)), *Object->GetPathName());
            }
            else
                UE_LOG(LogTemp, Warning, TEXT("GearFailed world=%llu path=%s"), World, *It.Key);
        }
        // A bike already held by either seat stays resident. A new reserve
        // must not compete with the snow rig and body in the current view.
        bool WaitingForView = false;
        for (const auto& It : Assets)
            WaitingForView |= It.Value.VisibleUsers && !It.Value.Loaded && !It.Value.Failed;

        for (auto& It : Assets)
        {
            // Two live selections, each with up to six roots. Do not serialize
            // the visible meshes behind extra round trips through the render loop.
            if (InFlight >= MaxInFlight) break;
            auto& Asset = It.Value;
            if (Asset.Handle || Asset.Failed || (!Asset.VisibleUsers && WaitingForView)) continue;
            Asset.Start = FPlatformTime::Seconds();
            const auto Priority = Asset.VisibleUsers ? FStreamableManager::AsyncLoadHighPriority
                                                     : FStreamableManager::DefaultAsyncLoadPriority;
            Asset.Handle = UAssetManager::GetStreamableManager().RequestAsyncLoad(
                FSoftObjectPath(It.Key), FStreamableDelegate(), Priority);
            Asset.Failed = !Asset.Handle;
            ++InFlight;
            ++Reads;
            UE_LOG(LogTemp, Display, TEXT("GearRequest world=%llu users=%d issued=%d path=%s"),
                World, Asset.Users, int32(!Asset.Failed), *It.Key);
        }
    }

    const FPool::FSlot* FPool::Current(FTicket Ticket) const
    {
        const FSlot* Slot = Slots.Find(Ticket.Seat);
        return Slot && Slot->Ticket == Ticket ? Slot : nullptr;
    }

    int32 FPool::Users(const FString& Path) const
    {
        const auto* Asset = Assets.Find(Path);
        return Asset ? Asset->Users : 0;
    }

    UObject* FPool::Get(FTicket Ticket, const FString& Path) const
    {
        const auto* Slot = Current(Ticket);
        if (!Slot || Slot->Denied) return nullptr;
        const auto* Need = Slot->Request.Needs.FindByPredicate([&](const FNeed& N) { return N.Path == Path; });
        if (!Need) return nullptr;
        const auto& Asset = Assets.FindChecked(Path);
        if (Asset.Failed || !Asset.Handle || !Asset.Handle->HasLoadCompleted()) return nullptr;
        UObject* Object = Asset.Object.Get();
        return Matches(Object, Need->Kind) ? Object : nullptr;
    }

    EStatus FPool::Status(FTicket Ticket) const
    {
        const auto* Slot = Current(Ticket);
        if (!Slot) return EStatus::Expired;
        if (Slot->Denied) return EStatus::Failed;
        for (const auto& Need : Slot->Request.Needs)
        {
            if (Need.ReserveOnly) continue;
            const auto& Asset = Assets.FindChecked(Need.Path);
            if (Asset.Failed) return EStatus::Failed;
            if (!Asset.Loaded) return EStatus::Pending;
            if (!Get(Ticket, Need.Path)) return EStatus::Failed;
        }
        return EStatus::Ready;
    }
}
