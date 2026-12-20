#pragma once
#include "CoreMinimal.h"
#include "Debug/RideInputStream.h"
class FBikeSimulation;

// One trace per local seat. A fixed-size ring keeps five seconds at 120 Hz.
struct FRideTrace
{
    bool Start(FBikeSimulation& Sim, int32 LocalSeat, uint64 StartCycles, const FString& Session = {});
    void Capture(const FBikeSimulation& Sim);
    void FlushIfDue() { if (LastStep-FlushedStep>=120) Flush(); }
    void Close();
    void Sample(FBikeSimulation& Sim);
    void Flush();
    void Save(const TCHAR* Reason) const;
    FString ActiveSpawn;
    FString LastEvent, LastLaunch, LastImpact, LastInput;
    TArray<FString> Events;

private:
    struct FFrame
    {
        uint64 Step;
        FVector Position;
        double Speed, Vz, Ground, FrontGap, RearGap, Grade, Yaw;
        bool Grounded;
        uint64 Generation;
        int32 Body;
        FName Part;
    };
    TArray<FFrame> Frames;
    int32 Next=0, Seat=0, Tail=0;
    uint64 LastStep=0;
    FString Folder;
    FRideInputStream Stream;
    uint64 FlushedStep=0, WallStart=0;
    bool Failed=false;
    bool Fail(const TCHAR* Reason);
#if WITH_DEV_AUTOMATION_TESTS
    bool Audit=false;
    FString Consumed, Detail;
    void AuditStep(const FBikeSimulation& Sim);
#endif
    bool Alarm=false;
    void Event(const FString& Message);
};
