#include "Modules/ModuleManager.h"
#include "Launch/RidgeLaunch.h"

class FRidgeRideModule final : public FDefaultGameModuleImpl
{
public:
    virtual void StartupModule() override
    {
        if (FApp::IsGame() && !IsRunningCommandlet()) FRidgeLaunch::Initialize();
    }
};

IMPLEMENT_PRIMARY_GAME_MODULE(FRidgeRideModule, RidgeRide, "RidgeRide");
