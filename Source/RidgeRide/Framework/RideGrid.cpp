#include "RideGrid.h"
#include "RidgeGameMode.h"
#include "RideStreaming.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Launch/RidgeLaunch.h"
#include "Loadout/RidgeCatalog.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RideDisplay.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/RideSurface.h"

struct FRideGrid
{
    struct FSlot
    {
        FRideEntrant Entry;
        TWeakObjectPtr<ARidgeBike> Pawn;
        const FRidgeItem *Body=nullptr,*Cycle=nullptr,*Snow=nullptr;
        RideAssets::FTicket Ticket;
        TWeakObjectPtr<UObject> Applied[2];
        const FRidgeItem* Gear=nullptr;
        FRideIdentity Guest;
    };
    TArray<FSlot> Slots;
    TWeakObjectPtr<URidgeViewport> View;
    uint64 Round=0,Submitted=0;
    int32 Locals=0;
};

bool ARidgeGameMode::HasInputSource(int32 Seat) const
{
    return Grid && Grid->Slots.IsValidIndex(Seat) && Grid->Slots[Seat].Entry.Source.IsValid();
}

bool ARidgeGameMode::BeginGrid(uint64 Round,TConstArrayView<FRideEntrant> Entries)
{
    auto* View=Cast<URidgeViewport>(GetGameInstance()->GetGameViewportClient());
    const int32 Local=GetGameInstance()->GetLocalPlayers().Num();
    const auto& Config=FRidgeLaunch::Get();
    if (!View || !View->Assets || !Round || (Grid && Round==Grid->Round) ||
        Local<1 || Local>2 || Entries.Num()<Local || Entries.Num()>16 ||
        PracticeMode!=RidePractice::ELayout::Free || Config.Mode!=ERideMode::Free ||
        !Config.Replay.IsEmpty() || bInspecting || !Clock.Running() || !InitialPositions.IsEmpty()) return false;

    auto Next=MakeShared<FRideGrid>();
    Next->View=View;
    Next->Round=Round;
    Next->Locals=Local;
    Next->Slots.SetNum(Entries.Num());
    TSet<uint64> Players,Equipment;
    for (const auto& E : Entries)
    {
        if (!E.Id.IsValid() || E.Id.Seat>uint32(Entries.Num()) || Players.Contains(E.Id.Player) ||
            Equipment.Contains(E.Id.Equipment) || E.Position.ContainsNaN() || !FMath::IsFinite(E.Yaw) ||
            !FMath::IsFinite(E.Speed) || E.Speed<0. || E.Position.X<RideSurface::MinX() ||
            E.Position.X>RideSurface::EndX() || FMath::Abs(E.Position.Y)>RideSurface::ExtentY()) return false;
        Players.Add(E.Id.Player);
        Equipment.Add(E.Id.Equipment);
        const int32 Index=E.Id.Seat-1;
        auto& Slot=Next->Slots[Index];
        if (Slot.Entry.Id.IsValid()) return false;
        if (Grid && Grid->Slots.IsValidIndex(Index) &&
            Grid->Slots[Index].Entry.Id.Generation>=E.Id.Generation) return false;
        TConstArrayView<FRideInputEvent> First;
        if (E.Source && !E.Source->At(Round,E.Id,1,First)) return false;
        Slot.Entry=E;
        Slot.Body=RidgeCatalog::Find(E.Rider);
        Slot.Cycle=RidgeCatalog::Find(E.Bike);
        Slot.Snow=E.Snow.IsEmpty() ? nullptr : RidgeCatalog::Find(E.Snow);
        if (!Slot.Body || Slot.Body->Kind!=ERidgeKind::Rider || Slot.Body->bDisplayOnly ||
            !Slot.Cycle || Slot.Cycle->Kind!=ERidgeKind::Bike || Slot.Cycle->bDisplayOnly ||
            (!E.Snow.IsEmpty() && (!Slot.Snow || Slot.Snow->bDisplayOnly ||
            (Slot.Snow->Kind!=ERidgeKind::Board && Slot.Snow->Kind!=ERidgeKind::Skis)))) return false;
        if (Index>=Local)
        {
            if (!E.Source) return false;
            continue;
        }
        const auto& Choice=View->GetSelection(Index);
        Slot.Pawn=View->FindBike(Index);
        if (!Slot.Pawn.IsValid() || !RideDisplay::HasProxy(*Slot.Pawn) ||
            Slot.Body!=&RidgeCatalog::At(ERidgeKind::Rider,Choice.Rider) ||
            Slot.Cycle!=&RidgeCatalog::At(ERidgeKind::Bike,Choice.Bike) ||
            Slot.Snow!=(Choice.Rig==ERideRig::Bike ? nullptr : &Choice.EquipmentItem())) return false;
    }

    // Build in caller order. No controller, local player or additional clock.
    // Retire the old roster only after every replacement has a usable proxy.
    for (const auto& E : Entries)
    {
        if (E.Id.Seat<=uint32(Local)) continue;
        auto& Slot=Next->Slots[E.Id.Seat-1];
        Slot.Pawn=GetWorld()->SpawnActor<ARidgeBike>(E.Position,FRotator(0.,E.Yaw,0.));
        if (!Slot.Pawn.IsValid() || !RideDisplay::HasProxy(*Slot.Pawn))
        {
            for (int32 I=Local;I<Next->Slots.Num();++I)
                if (auto* Actor=Next->Slots[I].Pawn.Get()) Actor->Destroy();
            return false;
        }
        Slot.Pawn->AddTickPrerequisiteActor(this);
    }
    CloseGrid();
    Grid=Next;
    Riders.Reset();
    for (const auto& E : Entries)
    {
        auto& Slot=Grid->Slots[E.Id.Seat-1];
        auto& Rider=*Slot.Pawn;
        Riders.Add(&Rider);
        auto& Sim=Rider.GetSimulation();
        Slot.Guest=Sim.GetIdentity();
        Sim=FBikeSimulation{};
        Sim.SetIdentity(E.Id);
        Sim.SetRiderProfile(Slot.Body->CoastRate,Slot.Body->bSpecial);
        Rider.SetCombatModifiers(Slot.Body->Attack,Slot.Body->Defense);
        Rider.SetLoadoutNames(Slot.Body->Name,Slot.Cycle->Name,Slot.Snow ? Slot.Snow->Name : FString(),
            !Slot.Snow ? ERideRig::Bike : Slot.Snow->Kind==ERidgeKind::Board ? ERideRig::Board : ERideRig::Skis);
        Rider.SetActorLocationAndRotation(E.Position,FRotator(0.,E.Yaw,0.));
    }
    BeginRide();
    return true;
}

bool ARidgeGameMode::LeaveGrid(uint64 Round,FRideIdentity Id)
{
    // Only between committed steps. Local player removal belongs to the viewport.
    if (!Grid || Round!=Grid->Round || !Id.IsValid() || Id.Seat<=uint32(Grid->Locals) ||
        Id.Seat>uint32(Grid->Slots.Num()) || !InitialPositions.IsEmpty()) return false;
    auto& Slot=Grid->Slots[Id.Seat-1];
    const auto& Current=Slot.Entry.Id;
    auto* Pawn=Slot.Pawn.Get();
    if (!Pawn || Current.Player!=Id.Player || Current.Equipment!=Id.Equipment ||
        Current.Generation!=Id.Generation) return false;
    if (auto* View=Grid->View.Get(); View && View->Assets && View->Assets->Epoch()==Slot.Ticket.World)
        View->Assets->Drop(Id.Seat-1);
    Slot.Ticket={};
    Slot.Entry.Source.Reset();
    Slot.Pawn.Reset();
    Riders.Remove(Pawn);
    for (auto& Other : Riders)
        if (Other.IsValid()) FBikeInteractions::RetireTarget(Other->GetSimulation(),Id);
    Pawn->Destroy();
    if (Streaming) Streaming->RosterChanged();
    return true;
}

void ARidgeGameMode::CloseGrid()
{
    if (!Grid) return;
    Riders.Reset();
    auto* View=Grid->View.Get();
    for (int32 I=0;I<Grid->Slots.Num();++I)
    {
        auto& Slot=Grid->Slots[I];
        auto* Pawn=Slot.Pawn.Get();
        if (I<Grid->Locals)
        {
            if (!Pawn) continue;
            Pawn->GetSimulation().SetIdentity(Slot.Guest);
            Pawn->GetSimulation().ClearToss();
            Pawn->SetActorTickEnabled(true);
            Riders.Add(Pawn);
        }
        else
        {
            if (View && View->Assets && View->Assets->Epoch()==Slot.Ticket.World) View->Assets->Drop(I);
            if (Pawn) Pawn->Destroy();
        }
    }
    Grid.Reset();
}

void ARidgeGameMode::PrimeGrid()
{
    // Prime expects the local camera corridors first, regardless of update order.
    for (const auto& Slot : Grid->Slots)
    {
        Slot.Pawn->SetActorTickEnabled(false);
        Slot.Pawn->Review={};
        const auto& E=Slot.Entry;
        InitialPositions.Add(E.Position);
        InitialVelocities.Add(FRotator(0.,E.Yaw,0.).Vector()*E.Speed);
    }
}

void ARidgeGameMode::StartGridRider(ARidgeBike& Rider)
{
    auto& Sim=Rider.GetSimulation();
    const auto& E=Grid->Slots[Sim.GetIdentity().Seat-1].Entry;
    Sim.SetSpawnHeading(E.Yaw);
    Sim.ApplyStart(ERideRig::Bike,E.Position,E.Yaw,E.Speed,0.);
}

bool ARidgeGameMode::QueueGridInput()
{
    const uint64 Step=Clock.StepIndex()+1;
    if (Grid->Submitted==Step) return true; // retry keeps the original queue
    TConstArrayView<FRideInputEvent> Pending[16];
    for (int32 I=0;I<Grid->Slots.Num();++I)
    {
        auto& Slot=Grid->Slots[I];
        if (!Slot.Pawn.IsValid())
        {
            if (I>=Grid->Locals && !Slot.Entry.Source) continue;
            return false;
        }
        const auto& Sim=Slot.Pawn->GetSimulation();
        const auto& Source=Slot.Entry.Source;
        if (Sim.GetStepIndex()!=Step-1 || (Source &&
            !Source->At(Grid->Round,Sim.GetIdentity(),Step,Pending[I]))) return false;
    }
    for (int32 I=0;I<Grid->Slots.Num();++I)
        for (const auto& Event : Pending[I]) Grid->Slots[I].Pawn->GetSimulation().Enqueue(Event);
    Grid->Submitted=Step;
    return true;
}

void ARidgeGameMode::UpdateGridDisplay()
{
    auto* View=Grid->View.Get();
    if (!View || !View->Assets) return;
    TArray<FVector,TInlineAllocator<2>> Eyes;
    for (int32 I=0;I<Grid->Locals;++I)
        if (auto* Local=Grid->Slots[I].Pawn.Get()) Eyes.Add(Local->GetBikeState().Position);
    for (int32 I=Grid->Locals;I<Grid->Slots.Num();++I)
    {
        auto& Slot=Grid->Slots[I];
        auto* Bike=Slot.Pawn.Get();
        if (!Bike) continue;
        const auto& State=Bike->GetBikeState();
        const bool Held=Slot.Ticket.Generation!=0;
        if (RideDisplay::NeedsDetail(State.Position,Eyes,Held)!=Held)
            Slot.Ticket=View->Assets->Ride(I,*Slot.Body,*Slot.Cycle,Slot.Snow,false,State.Position,Eyes);
        const auto* Gear=State.SnowRig() ? Slot.Snow : Slot.Cycle;
        if (Slot.Gear!=Gear) { Slot.Applied[1].Reset(); Slot.Gear=Gear; }
        const FRidgeItem* Items[]={Slot.Body,Gear};
        for (int32 K=0;K<2;++K)
        {
            if (!Items[K]) continue;
            auto* Mesh=View->Assets->Get(Slot.Ticket,Items[K]->Mesh);
            if (Slot.Applied[K].Get()==Mesh) continue;
            RideDisplay::Apply(*Bike,*Items[K],Mesh);
            Slot.Applied[K]=Mesh;
        }
    }
}
