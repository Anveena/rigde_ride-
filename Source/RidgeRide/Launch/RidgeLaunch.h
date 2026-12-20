#pragma once
#include "CoreMinimal.h"
#include "World/Terrain/WorldDefinition.h"

// Immutable during one residency. Do not retain references across travel.
enum class ERideMode : uint8 { Free, PhysicsLab, TrickPractice, SpeedTest, ContactPractice };

struct FRidgeLaunch
{
    FString Scene;
    FString Map, StudyKit;
    FRideWorld World;
    FString Spawn = TEXT("Start"), DebugPage = TEXT("physics"), Replay;
    FString ReplaySession;
    FString Rider[2], Vehicle[2];
    int32 Quick = 0, Fps = 0;
    bool DirectSession=false, MenuOnly=false;
    void SetMode(const FString& Name);
    ERideMode Mode=ERideMode::Free;
    FString ModeName;
    bool LabTools() const { return Mode==ERideMode::PhysicsLab; }
    bool Timing() const { return LabTools() || Mode==ERideMode::SpeedTest; }
    bool Review() const { return Mode==ERideMode::TrickPractice; }
    bool PracticeTools() const { return LabTools() || Mode==ERideMode::ContactPractice; }
    bool UseStations() const { return Review() && !World.Stations.IsEmpty(); }
    bool StartGate=false;
    bool Hud = true, Debug = false, Record = false, ExplicitQuick = false;
    double Speed = 0.;
    TOptional<double> Yaw;
    TOptional<FVector> Position;
    FString Error, Options;
    static const FRidgeLaunch& Get();
    static FRidgeLaunch Parse(const TCHAR* Line);
    static void Initialize();
    bool At(const TCHAR* Point) const { return Spawn.Equals(Point, ESearchCase::IgnoreCase); }
};
