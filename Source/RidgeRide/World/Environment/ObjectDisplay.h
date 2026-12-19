#pragma once

#include "CoreMinimal.h"

class UMaterialInterface;

namespace ObjectDisplay
{
    void Build(UWorld& World, UMaterialInterface* Material,TArray<TWeakObjectPtr<AActor>>& Actors);
#if WITH_DEV_AUTOMATION_TESTS
    int32 Count(const TArray<TWeakObjectPtr<AActor>>& Actors);
#endif
    void DrawContacts(UWorld& World);
}
