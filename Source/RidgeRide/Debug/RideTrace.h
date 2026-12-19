#pragma once
#include "CoreMinimal.h"
class FBikeSimulation;

// One trace per local seat. A fixed-size ring keeps five seconds at 120 Hz.
struct FRideTrace
{
    void Start(FBikeSimulation& Sim, int32 LocalSeat, double Origin);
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
        int32 Body;
        FName Part;
    };
    TArray<FFrame> Frames;
    int32 Next=0, Seat=0, Tail=0;
    uint64 LastStep=0;
    FString Folder, InputFile, Pending;
    bool Alarm=false;
    void Event(const FString& Message);
};
