#pragma once

#include "CoreMinimal.h"

struct FRidgeLaunch;

namespace RidgeScenes
{
    bool LogCatalog();
    void Resolve(FRidgeLaunch& Config, const TCHAR* Line, const FString& Variant);
}
