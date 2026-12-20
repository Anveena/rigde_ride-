#include "StreamDisplay.h"
#include "ObjectDisplay.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/AssetManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/StreamableManager.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "Misc/Crc.h"
#include "World/Terrain/WorldDefinition.h"

struct FStreamDisplay::FState
{
    using FKey=TPair<uint64,uint64>;
    using FActor=TWeakObjectPtr<ARidgeObjectBatch>;
    struct FEntry
    {
        FActor Actor;
        uint32 Geometry;
        bool Model=false;
    };
    using FMap=TMap<FKey,FEntry>;

    FStats Counters;
    TWeakObjectPtr<UWorld> World;
    TWeakObjectPtr<UMaterialInterface> Material;
    FMap Current,Incoming,Decor;
    TArray<FActor> Retired;
    TConstArrayView<FWorldVisual> Candidate;
    int32 Next=0;
    bool Staging=false,Rejected=false,CanPublish=false;
    uint64 LastSubmitted=0;

    // The optional display layer can describe the same surface as a contact
    // layer under a different part key. Keep one depth-writing primitive.
    TSet<TPair<uint64,uint32>> Surfaces;
    TArray<FWorldVisual> Optional;
    TArray<FWorldVisual> Upgrades;
    struct FReplacement { FEntry Entry; uint64 Frame; };
    TMap<FKey,FReplacement> Replacing;
    TMap<FString,TSharedPtr<FStreamableHandle>> Handles;

    static uint32 Shape(const FWorldVisual& Data)
    {
        const auto& P=Data.Panel;
        if (P.Points.IsEmpty() || P.Indices.IsEmpty()) return 0;
        const uint32 Seed=FCrc::MemCrc32(P.Points.GetData(),P.Points.Num()*int32(sizeof(FVector)));
        return FCrc::MemCrc32(P.Indices.GetData(),P.Indices.Num()*int32(sizeof(int32)),Seed);
    }

    static bool Present(const FEntry& Entry)
    {
        auto* Actor=Entry.Actor.Get();
        if (!Actor || Actor->IsHidden()) return false;
        auto* Component=Cast<UPrimitiveComponent>(Actor->GetRootComponent());
        return Component && Component->IsRegistered() && Component->IsVisible() &&
            Component->GetCollisionEnabled()==ECollisionEnabled::NoCollision &&
            (!FApp::CanEverRender() || (Component->IsRenderStateCreated() && Component->GetSceneProxy()));
    }

    void Retire(FActor Actor)
    {
        if (auto* Batch=Actor.Get())
        {
            Batch->InstanceIds.Reset();
            Batch->SetActorHiddenInGame(true);
            Retired.Add(Actor);
        }
    }

    void Collect(int32 Budget)
    {
        const double Begin=FPlatformTime::Seconds();
        while (!Retired.IsEmpty() && Budget-- > 0)
        {
            if (auto* Batch=Retired.Pop(EAllowShrinking::No).Get()) Batch->Destroy();
            ++Counters.Released;
        }
        Counters.ReleaseMs=(FPlatformTime::Seconds()-Begin)*1000.;
    }

    void Refresh()
    {
        Counters.Active=Current.Num();
        Counters.Staged=Incoming.Num();
        Counters.Details=Decor.Num();
        Counters.Queued=Candidate.Num()-Next+Optional.Num()+Upgrades.Num()+Replacing.Num();
        Counters.Retiring=Retired.Num();
        Counters.PendingAssets=0;
        for (const auto& Pair : Handles)
            if (Pair.Value && !Pair.Value->HasLoadCompleted()) ++Counters.PendingAssets;
    }

    void TrimHandles()
    {
        TSet<FString> Wanted;
        for (const auto& Data : Upgrades) Wanted.Add(Data.Mesh);
        for (auto It=Handles.CreateIterator();It;++It)
            if (!Wanted.Contains(It.Key()))
            {
                if (It.Value() && !It.Value()->HasLoadCompleted()) It.Value()->CancelHandle();
                It.RemoveCurrent();
            }
    }

    // Poll, never wait. Replacing a panel is allowed only when the correctly
    // anchored mesh has its own render proxy. A failed detail leaves the panel.
    void Upgrade(int32& Budget)
    {
        // ISM proxy creation can follow registration by several frames. Retain
        // the old silhouette until the replacement has actually been rendered.
        for (auto It=Replacing.CreateIterator(); It && Budget>0; ++It)
        {
            const auto& Pending=It.Value();
            if (Present(Pending.Entry))
            {
                auto& Old=Current.FindChecked(It.Key());
                Retire(Old.Actor);
                Old=Pending.Entry;
                ++Counters.Models;
            }
            else if (GFrameCounter>Pending.Frame+120) Retire(Pending.Entry.Actor);
            else continue;
            It.RemoveCurrent();
            --Budget;
        }
        for (int32 I=Upgrades.Num()-1;I>=0 && Budget>0;--I)
        {
            const auto& Data=Upgrades[I];
            auto* Handle=Handles.Find(Data.Mesh);
            if (!Handle)
            {
                if (Handles.Num()>=2) continue;
                Handle=&Handles.Add(Data.Mesh,UAssetManager::GetStreamableManager().RequestAsyncLoad(FSoftObjectPath(Data.Mesh)));
                ++Counters.Requests;
            }
            if (*Handle && !(*Handle)->HasLoadCompleted()) continue;
            auto& Live=Current.FindChecked({Data.Id,Data.Part});
            if (auto* Mesh=*Handle ? (*Handle)->GetLoadedAsset<UStaticMesh>() : nullptr)
            {
                --Budget;
                ++Counters.Submitted;
                FEntry Item{ObjectDisplay::LoadedModel(*World.Get(),Data,*Mesh),Live.Geometry,true};
                if (Item.Actor.IsValid()) Replacing.Add({Data.Id,Data.Part},FReplacement{Item,GFrameCounter});
            }
            Upgrades.RemoveAtSwap(I,1,EAllowShrinking::No);
        }
        if (!Handles.IsEmpty()) TrimHandles();
    }

    ~FState()
    {
        for (auto& Item : Replacing) Retire(Item.Value.Entry.Actor);
        Upgrades.Reset();
        TrimHandles();
        for (auto& Item : Incoming) if (!Current.Contains(Item.Key)) Retire(Item.Value.Actor);
        for (auto& Item : Current) Retire(Item.Value.Actor);
        for (auto& Item : Decor) Retire(Item.Value.Actor);
        Collect(MAX_int32);
    }
};

FStreamDisplay::FStreamDisplay() : State(MakeUnique<FState>()) {}
FStreamDisplay::~FStreamDisplay()=default;

void FStreamDisplay::Stage(UWorld& World,UMaterialInterface* Material,TConstArrayView<FWorldVisual> Visuals)
{
    Cancel();
    auto& S=*State;
    S.Rejected=!Material || (S.World.IsValid() && S.World.Get()!=&World);
    if (S.Rejected) return;
    S.World=&World;
    S.Material=Material;
    S.Candidate=Visuals;
    S.Staging=true;
    S.Counters.Shared=0;
    S.Refresh();
}

void FStreamDisplay::Pump(int32 SubmitBudget,int32 ReleaseBudget)
{
    auto& S=*State;
    auto& C=S.Counters;
    C.Submitted=C.Released=0;
    S.Collect(ReleaseBudget);
    if (S.Staging || !S.Current.IsEmpty() || !S.Optional.IsEmpty())
        S.Rejected=S.Rejected || !S.World.IsValid() || !S.Material.IsValid();
    // A succession of cancellations must not grow the release queue without
    // bound. Drain the preceding batch before building another one.
    if (S.Rejected || S.Retired.Num()>ReleaseBudget)
    {
        S.Refresh();
        return;
    }
    if (S.Staging)
    {
        while (S.Next<S.Candidate.Num() && SubmitBudget>0)
        {
            const auto& Data=S.Candidate[S.Next++];
            const FState::FKey Key(Data.Id,Data.Part);
            if (S.Incoming.Contains(Key))
            {
                S.Rejected=true;
                break;
            }
            if (const auto* Existing=S.Current.Find(Key))
            {
                if (Existing->Geometry!=FState::Shape(Data))
                {
                    S.Rejected=true;
                    break;
                }
                S.Incoming.Add(Key,*Existing);
                ++C.Shared;
                continue;
            }
            auto* Actor=ObjectDisplay::Proxy(*S.World.Get(),Data,S.Material.Get());
            if (!Actor)
            {
                S.Rejected=true;
                break;
            }
            S.Incoming.Add(Key,FState::FEntry{Actor,FState::Shape(Data)});
            S.LastSubmitted=GFrameCounter;
            --SubmitBudget;
            ++C.Submitted;
        }
        S.CanPublish=!S.Rejected && S.Next==S.Candidate.Num() &&
            (S.Incoming.IsEmpty() || S.LastSubmitted<GFrameCounter);
        if (S.CanPublish)
        {
            for (const auto& Pair : S.Incoming)
                if (!S.Present(Pair.Value))
                {
                    S.CanPublish=false;
                    break;
                }
        }
    }
    else
    {
        S.Upgrade(SubmitBudget);
        while (SubmitBudget>0 && !S.Optional.IsEmpty())
        {
            const auto Data=S.Optional.Pop(EAllowShrinking::No);
            const FState::FKey Key(Data.Id,Data.Part);
            const uint32 Signature=FState::Shape(Data);
            if (S.Current.Contains(Key) || S.Decor.Contains(Key) || S.Surfaces.Contains({Data.Id,Signature})) continue;
            if (auto* Actor=ObjectDisplay::Proxy(*S.World.Get(),Data,S.Material.Get()))
            {
                S.Decor.Add(Key,FState::FEntry{Actor,Signature});
                --SubmitBudget;
                ++C.Submitted;
            }
        }
    }
    S.Refresh();
}

void FStreamDisplay::Publish()
{
    auto& S=*State;
    if (!Ready()) return;
    for (const auto& Pair : S.Current)
        if (!S.Incoming.Contains(Pair.Key)) S.Retire(Pair.Value.Actor);
    for (const auto& Pair : S.Decor) S.Retire(Pair.Value.Actor);
    S.Decor.Empty();
    for (auto& Item : S.Replacing) S.Retire(Item.Value.Entry.Actor);
    S.Replacing.Empty();
    S.Optional.Empty();
    S.Surfaces.Reset();
    S.Upgrades.Reset();
    S.Counters.Models=0;
    S.Current=MoveTemp(S.Incoming);
    for (const auto& V : S.Candidate)
    {
        const auto& Live=S.Current.FindChecked({V.Id,V.Part});
        S.Surfaces.Add({V.Id,Live.Geometry});
        if (Live.Model) ++S.Counters.Models;
        else if (!V.Mesh.IsEmpty())
        {
            auto& Upgrade=S.Upgrades.AddDefaulted_GetRef();
            Upgrade.Id=V.Id;
            Upgrade.Part=V.Part;
            Upgrade.Origin=V.Origin;
            Upgrade.Size=V.Size;
            Upgrade.Yaw=V.Yaw;
            Upgrade.Mesh=V.Mesh;
        }
    }
    S.TrimHandles();
    S.Candidate=TConstArrayView<FWorldVisual>();
    S.Next=0;
    S.Staging=S.CanPublish=false;
    S.Refresh();
}

void FStreamDisplay::Cancel()
{
    auto& S=*State;
    for (const auto& Pair : S.Incoming)
        if (!S.Current.Contains(Pair.Key)) S.Retire(Pair.Value.Actor);
    S.Incoming.Empty();
    S.Candidate=TConstArrayView<FWorldVisual>();
    S.Next=0;
    S.Staging=S.CanPublish=S.Rejected=false;
    S.Refresh();
}

void FStreamDisplay::Detail(TConstArrayView<FWorldVisual> Visuals)
{
    auto& S=*State;
    if (!Visuals.IsEmpty()) S.Optional.Append(Visuals.GetData(),Visuals.Num());
    S.Refresh();
}

bool FStreamDisplay::Ready() const { return State->CanPublish && !State->Rejected; }
bool FStreamDisplay::Failed() const { return State->Rejected; }
const FStreamDisplay::FStats& FStreamDisplay::Stats() const { return State->Counters; }
bool FStreamDisplay::Visible(uint64 Id,uint64 Part) const
{
    const auto* Entry=State->Current.Find({Id,Part});
    return Entry && FState::Present(*Entry);
}
