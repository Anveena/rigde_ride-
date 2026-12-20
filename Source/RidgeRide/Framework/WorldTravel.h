#pragma once

#include "CoreMinimal.h"

class URidgeViewport;
struct FResidentRide;

struct FRideDestination
{
    FString Scene;
    FString Mode; // Empty selects the catalog default.
    FString Spawn=TEXT("Start");
    FString Variant;
    int32 Players=1;
};

enum class ERideTravel : uint8 { Idle, Loading, Prepared, Traveling, Starting, Priming, Menu, Playing, Cancelled, Failed };

// Owned by the persistent game viewport. All operations run on the game thread.
// A nonzero ticket replaces any uncommitted request. Zero means busy or unavailable.
class FRideTravel
{
public:
    uint64 Load(const FRideDestination& Target);
    uint64 Rematch();
    uint64 ReturnToMenu();
    bool Cancel(uint64 Ticket);
    ERideTravel State() const { return Phase; }
    uint64 RequestId() const { return Serial; }
    static uint64 WorldId();
    uint64 RoundId() const { return Round; }
    const FString& Error() const { return Failure; }
    bool Busy() const { return Phase>=ERideTravel::Loading && Phase<=ERideTravel::Starting; }

private:
    friend class URidgeViewport;
    friend class ARidgeGameMode;
#if WITH_DEV_AUTOMATION_TESTS
    friend class FWorldCycle;
    FString FixtureDirectory;
    TWeakPtr<FResidentRide> ResidentForTest() const;
#endif
    uint64 Begin(bool Menu);
    bool Complete(uint64 Ticket);
    void Pump(URidgeViewport& View);
    void Install(UWorld& World);
    void Started();
    void Recover(const FString& Reason);
    void Shutdown();

    ERideTravel Phase=ERideTravel::Idle;
    uint64 Serial=0,Round=0;
    FRideDestination Destination,Home;
    FString Failure;
    TSharedPtr<FResidentRide> Pending;
    struct FPreferences
    {
        FString DebugPage;
        int32 Fps=0;
        bool Hud=true,Debug=false,Record=false;
    } Preferences;
    bool bReturning=false,bRecovering=false;
};
