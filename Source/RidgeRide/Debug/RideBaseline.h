#pragma once

#include "CoreMinimal.h"

class UGameViewportClient;
class FBikeSimulation;
struct FRideWorld;

// Development diagnostics only. Keep sampling out of physics decisions.
namespace RideBaseline
{
#if WITH_DEV_AUTOMATION_TESTS
    enum class EPhase { Convert, Read, Parse, Reference, Index, Display, Mesh, Count };
    struct FPhase
    {
        explicit FPhase(EPhase Phase);
        ~FPhase();
        uint64 Start=0;
        EPhase Phase;
    };
    struct FQueries
    {
        int32 Support=0, Candidates=0, Triangles=0;
        int32 CacheHits=0, CacheMisses=0;
        int32 Malloc=0, Realloc=0, Free=0;
        int32 Parses=0, MeshLoads=0;
    };
    extern thread_local FQueries* Current;
    void Initialize();
#if UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
    TOptional<bool> ReadTrial(FRideWorld& World);
#endif
    void Ready(UGameViewportClient* Viewport, int32 Actors,int32 Visuals);
    void BeginStep();
    void AbortStep();
    bool PrepareCounters();
    int32 CapturedSteps();
    void RecordBlock(int32 Ordinal,int32 Count,uint64 Cycles);
    void EndStep(TArrayView<FBikeSimulation*> Bikes);
    void Finish();
#define RIDGE_PHASE(Name) RideBaseline::FPhase Scope##Name(RideBaseline::EPhase::Name)
#define RIDGE_COUNT(Key, Value) if (RideBaseline::Current) RideBaseline::Current->Key+=(Value)
#else
#define RIDGE_PHASE(Name)
#define RIDGE_COUNT(Key, Value)
#endif
}
