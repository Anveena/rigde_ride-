#pragma once
#include "Commandlets/Commandlet.h"
#include "BakeRideFieldCommandlet.generated.h"

UCLASS()
class UBakeRideFieldCommandlet : public UCommandlet
{
    GENERATED_BODY()
public:
    virtual int32 Main(const FString& Params) override;
};
