#include "ObjectDisplay.h"
#include "ModelPlacement.h"
#include "Debug/RideBaseline.h"
#include "World/Terrain/WorldDefinition.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/AssetManager.h"
#include "Engine/StreamableManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"

namespace
{
    using FGroup=TArray<const FWorldVisual*>;

    ARidgeObjectBatch* Models(UWorld& World,UStaticMesh* Mesh,const FGroup& Group)
    {
        if (!Mesh) return nullptr;
        ObjectDisplay::FModelPlacement Placement(Mesh->GetBounds());
        auto* Actor=World.SpawnActor<ARidgeObjectBatch>();
        if (!Actor) return nullptr;
        auto* Component=NewObject<UInstancedStaticMeshComponent>(Actor);
        Actor->SetRootComponent(Component);
        Component->SetMobility(EComponentMobility::Static);
        Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Component->SetCanEverAffectNavigation(false);
        Component->SetStaticMesh(Mesh);
        TArray<FTransform> Instances;
        Instances.Reserve(Group.Num());
        Actor->InstanceIds.Reserve(Group.Num());
        double LargestAxisCm=0.;
        FBox Centers(ForceInit);
        for (const auto* Data : Group)
        {
            LargestAxisCm=FMath::Max(LargestAxisCm,Data->Size.GetMax());
            Centers+=Data->Origin;
            Instances.Add(Placement.At(Data->Origin,Data->Size,Data->Yaw));
            Actor->InstanceIds.Add(Data->Id); // Immutable instance index -> placement ID.
        }
        // Only spatially extended batches need a per-view distance limit. Use the
        // largest member so smaller instances cannot hide a larger one. At 90 deg
        // horizontal FOV the end distance represents ~4 pixels at 1600 px width.
        // UE applies its normal view-distance scale. All instances remain registered.
        const double EndCm=FMath::Max(35000.,200.*LargestAxisCm);
        if (Centers.GetSize().GetMax()>EndCm)
            Component->SetCullDistances(FMath::RoundToInt(EndCm*.8),FMath::RoundToInt(EndCm));
        Component->AddInstances(Instances,false,false,false);
        Component->RegisterComponent();
        return Actor;
    }

    ARidgeObjectBatch* Panel(UWorld& World,const FWorldVisual& Data,UMaterialInterface* Material,bool Streamed=false)
    {
        const FContactMesh& Surface=Data.Panel;
        auto* Actor=World.SpawnActor<ARidgeObjectBatch>();
        if (!Actor) return nullptr;
        auto* Mesh=NewObject<UProceduralMeshComponent>(Actor);
        Actor->SetRootComponent(Mesh);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        if (Streamed) Mesh->SetCanEverAffectNavigation(false);
        else Mesh->RegisterComponent();
        const FVector Anchor=Streamed ? Surface.Points[0] : FVector::ZeroVector;
        if (Streamed) Mesh->SetWorldLocation(Anchor);
        TArray<FVector> Points,Normals;
        TArray<int32> Indices;
        for (int32 I=0;I<Surface.Indices.Num();I+=3)
        {
            const FVector A=Surface.Points[Surface.Indices[I]];
            const FVector B=Surface.Points[Surface.Indices[I+1]];
            const FVector C=Surface.Points[Surface.Indices[I+2]];
            const FVector Normal=((B-A)^(C-A)).GetSafeNormal();
            const int32 J=Points.Num();
            Points.Append({A-Anchor,C-Anchor,B-Anchor});
            Normals.Append({Normal,Normal,Normal});
            Indices.Append({J,J+1,J+2});
            if (Streamed)
            {
                Points.Append({A-Anchor,B-Anchor,C-Anchor});
                Normals.Append({-Normal,-Normal,-Normal});
                Indices.Append({J+3,J+4,J+5});
            }
        }
        Mesh->CreateMeshSection_LinearColor(0,Points,Indices,Normals,{},{},{},false);
        const FVector Color=Data.Color;
        auto* Tint=Mesh->CreateDynamicMaterialInstance(0,Material);
        if (!Tint)
        {
            Actor->Destroy();
            return nullptr;
        }
        Tint->SetVectorParameterValue(TEXT("Color"),FLinearColor(Color.X,Color.Y,Color.Z));
        if (Streamed) Mesh->RegisterComponent();
        Actor->InstanceIds.Add(Data.Id);
        return Actor;
    }
}

ARidgeObjectBatch* ObjectDisplay::Proxy(UWorld& World,const FWorldVisual& Data,UMaterialInterface* Material)
{
    if (!Material || Data.Panel.Points.IsEmpty() || Data.Panel.Indices.IsEmpty() ||
        Data.Panel.Indices.Num()%3 || Data.Panel.Indices.Num()>MAX_int32/2) return nullptr;
    for (int32 Index : Data.Panel.Indices) if (!Data.Panel.Points.IsValidIndex(Index)) return nullptr;
    return Panel(World,Data,Material,true);
}

ARidgeObjectBatch* ObjectDisplay::LoadedModel(UWorld& World,const FWorldVisual& Data,UStaticMesh& Asset)
{
    if (Asset.GetBounds().BoxExtent.GetMin()<=0. || Data.Size.GetMin()<=0.) return nullptr;
    return Models(World,&Asset,{&Data});
}

bool ObjectDisplay::Build(UWorld& World,UMaterialInterface* Material,TArray<TWeakObjectPtr<AActor>>& Actors)
{
    RIDGE_PHASE(Display);
    // All models currently use their mesh materials and the same visibility policy.
    // Procedural panels have independent geometry and per-panel colours.
    TMap<FString,FGroup> Groups;
    FGroup* Last=nullptr;
    for (const auto& Data : FRideWorld::Get().Visuals)
    {
        if (!Data.Mesh.IsEmpty())
        {
            // Consecutive placements need no path hash. FindOrAdd may move
            // the map's storage, so always replace Last when touching it.
            if (!Last || !Data.Mesh.Equals(Last->Last()->Mesh,ESearchCase::CaseSensitive))
                Last=&Groups.FindOrAdd(Data.Mesh);
            Last->Add(&Data);
            continue;
        }
        auto* Actor=Panel(World,Data,Material);
        if (!Actor) return false;
        Actors.Add(Actor);
    }
    if (Groups.IsEmpty()) return true;

    // Submit all unique paths before waiting. Keep the handle alive until the
    // components own the meshes. No request escapes this synchronous build.
    TSharedPtr<FStreamableHandle> Batch;
    TArray<UStaticMesh*> Meshes;
    {
        RIDGE_PHASE(Mesh);
        TArray<FSoftObjectPath> Paths;
        Paths.Reserve(Groups.Num());
        for (const auto& Group : Groups) Paths.Emplace(Group.Key);
        Batch=UAssetManager::GetStreamableManager().RequestSyncLoad(Paths);
        if (!Batch || !Batch->HasLoadCompleted() || Batch->HasError()) return false;

        // The streamable manager can deduplicate paths. Never pair components
        // to assets by completion order or publish a partial set of models.
        Meshes.Reserve(Paths.Num());
        for (const auto& Path : Paths)
        {
            auto* Mesh=Cast<UStaticMesh>(Path.ResolveObject());
            if (!IsValid(Mesh)) return false;
            Meshes.Add(Mesh);
        }
    }
    int32 Index=0;
    for (const auto& Group : Groups)
    {
        if (auto* Actor=Models(World,Meshes[Index++],Group.Value)) Actors.Add(Actor);
        else return false;
    }
    return true;
}

#if WITH_DEV_AUTOMATION_TESTS
int32 ObjectDisplay::Count(const TArray<TWeakObjectPtr<AActor>>& Actors)
{
    int32 Total=0;
    for (const auto& Actor : Actors)
    {
        if (!Actor.IsValid()) return INDEX_NONE;
        const auto* Component=Cast<UInstancedStaticMeshComponent>(Actor->GetRootComponent());
        const int32 Count=Component ? Component->GetInstanceCount() : 1;
        const auto* Batch=Cast<ARidgeObjectBatch>(Actor.Get());
        if (!Batch || Count!=Batch->InstanceIds.Num()) return INDEX_NONE;
        Total+=Count;
    }
    return Total;
}
#endif

void ObjectDisplay::DrawContacts(UWorld& World)
{
    for (const auto& Body : FRideWorld::Get().Contacts.ForQuery().Bodies)
    {
        const FColor Tint=Body.Role==EContactRole::Solid ? FColor::Red :
            Body.Role==EContactRole::Support ? FColor::Cyan : FColor::Green;
        for (int32 I=0;I<Body.Indices.Num();I+=3)
        for (int32 J=0;J<3;++J)
            DrawDebugLine(&World,Body.Points[Body.Indices[I+J]],Body.Points[Body.Indices[I+(J+1)%3]],
                          Tint,false,0.f,1,1.4f);
    }
}
