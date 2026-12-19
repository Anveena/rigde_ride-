#pragma once
#include "CoreMinimal.h"

struct FRideWorld;

namespace ObjectTrial
{
    TOptional<bool> Load(FRideWorld& World);
    void Audit(const FString& Path);
}
