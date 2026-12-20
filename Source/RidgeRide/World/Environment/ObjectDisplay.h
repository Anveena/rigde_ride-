#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ObjectDisplay.generated.h"

UCLASS(Transient)
class ARidgeObjectBatch : public AActor
{
    GENERATED_BODY()
public:
    // Same order as the component's instances, one element for a panel.
    TArray<uint64> InstanceIds;
};

class UMaterialInterface;
struct FWorldVisual;
class UStaticMesh;

namespace ObjectDisplay
{
    // Streamed variants never load assets. Critical panels also show the
    // underside of open collision meshes such as thin rails and overpasses.
    ARidgeObjectBatch* Proxy(UWorld& World,const FWorldVisual& Data,UMaterialInterface* Material);
    ARidgeObjectBatch* LoadedModel(UWorld& World,const FWorldVisual& Data,UStaticMesh& Asset);
    bool Build(UWorld& World, UMaterialInterface* Material,TArray<TWeakObjectPtr<AActor>>& Actors);
#if WITH_DEV_AUTOMATION_TESTS
    int32 Count(const TArray<TWeakObjectPtr<AActor>>& Actors);
#endif
    void DrawContacts(UWorld& World);
}
