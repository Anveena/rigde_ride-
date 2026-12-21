#pragma once

#include "CoreMinimal.h"

class FBikeSimulation;
class UMaterialInterface;

// Registration lifetime is in committed steps, including the expiry step.
// A request is uniquely owned by (kind, owner). Read-only leases never gate play.
class FRideStreaming
{
public:
    enum class ESource : uint8 { Rider, Toss, Detached, Return, View, Camera, AI };
    struct FLease
    {
        ESource Source;
        uint64 Owner;
        FBox Bounds;
        uint64 Through;
        bool Required;
    };
    FRideStreaming(UWorld& World,UMaterialInterface* Material,int32 LocalViews=2);
    ~FRideStreaming();
    bool Register(const FLease& Request);
    void Release(ESource Source,uint64 Owner);
    void RosterChanged();
    void Pump(TArrayView<FBikeSimulation*> Bikes);
    bool Prime(TConstArrayView<FVector> Positions,TConstArrayView<FVector> Velocities={});
    bool Begin(TArrayView<FBikeSimulation*> Bikes,uint64 SafeStep);
    bool Finish(bool Valid=true);
    bool WaitingForRegion() const;
    // Check game-thread access without dispatching a task from a query.
    static bool Covers(const FBox& Range);
    static void Require(const FBox& Range);
private:
    struct FState;
    TUniquePtr<FState> State;
#if WITH_DEV_AUTOMATION_TESTS
    friend class FStreamCycle;
    friend class FGridRun;
    friend class FStreamMatrix;
    friend class FStreamDualLive;
    friend class FStreamView;
    friend class FStreamDemand;
    friend class FWorldCycle;
    void ReverseCompletion(bool Reverse);
    static inline thread_local void (*DecorateForTest)(struct FWorldVisual&)=nullptr;
    struct FProbe
    {
        uint64 Safe,Ticket;
        int32 Labels,Bodies,Visible,Pending,Discarded,Rollbacks;
        bool Waiting,Idle;
    };
    FProbe Inspect() const;
    void DelayCompletion(int32 Frames);
    void InjectMiss(FBox Range);
#endif
};
