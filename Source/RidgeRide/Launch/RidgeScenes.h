#pragma once

#include "CoreMinimal.h"

struct FRidgeLaunch;

namespace RidgeScenes
{
    bool LogCatalog();
    void ResolveCatalog(FRidgeLaunch& Config,const FString& Variant,const FString& Folder);
    void Resolve(FRidgeLaunch& Config, const TCHAR* Line, const FString& Variant);
}
