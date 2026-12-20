#include "RideBaseline.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/GameViewportClient.h"
#include "HAL/FileManager.h"
#include "HAL/UnrealMemory.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Simulation/Bike/BikeSimulation.h"
#if UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
#include "Tests/World/ObjectTrial.h"
#endif

#if MALLOC_GT_HOOKS
// UE Core exposes this diagnostic hook in STATS builds (HAL/UnrealMemory.cpp).
extern CORE_API TFunction<void(int32)>* GGameThreadMallocHook;
#endif
DEFINE_LOG_CATEGORY_STATIC(LogRideBaseline, Warning, All);

namespace RideBaseline
{
    thread_local FQueries* Current=nullptr;
    static bool Enabled=false;
    static uint64 Cycles[int32(EPhase::Count)]{};
    static double ElapsedMs() { return (FPlatformTime::Seconds()-GStartTime)*1000.; }
    static double Ms(EPhase Phase) { return FPlatformTime::ToSeconds64(Cycles[int32(Phase)])*1000.; }

    FPhase::FPhase(EPhase InPhase) : Phase(InPhase)
    {
        if (Current && InPhase==EPhase::Parse) ++Current->Parses;
        if (Current && InPhase==EPhase::Mesh) ++Current->MeshLoads;
        if (IsInGameThread() && Enabled) Start=FPlatformTime::Cycles64();
    }
    FPhase::~FPhase()
    {
        if (Start) Cycles[int32(Phase)]+=FPlatformTime::Cycles64()-Start;
    }

    struct FState
    {
        uint64 Index;
        FVector Position;
        double Speed, Vz, Yaw;
        bool Grounded;
    };
    struct FStep
    {
        FQueries Queries;
        uint64 Duration=0;
        TArray<FState,TInlineAllocator<2>> States;
    };
    struct FFrame { int32 Steps; double Time; uint64 WorkingSet; };
    static TArray<FStep> Steps;
    int32 CapturedSteps() { return Steps.Num(); }
    static TArray<FFrame> Frames;
    struct FBlock { int32 Ordinal, Count; uint64 Duration; };
    static TArray<FBlock> Blocks;
    void RecordBlock(int32 Ordinal,int32 Count,uint64 Duration)
    {
        if (Enabled) Blocks.Add(FBlock{Ordinal,Count,Duration});
    }
    static uint64 Started;
    static double ReadyMs;
    static int32 ActorCount,VisualCount;
    static FVector2D Size=FVector2D::ZeroVector;
    static TWeakObjectPtr<UGameViewportClient> Client;
    static FDelegateHandle DrawHandle;
    static bool Calibrated=false;
#if MALLOC_GT_HOOKS
    static TFunction<void(int32)> CountCalls=[](int32 Kind)
    {
        if (!Current) return;
        if (Kind==0) ++Current->Malloc;
        if (Kind==1) ++Current->Realloc;
        if (Kind==2) ++Current->Free;
    };
#endif

    void Initialize()
    {
        Enabled=UE_LOG_ACTIVE(LogRideBaseline,Verbose);
    }

#if UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
    TOptional<bool> ReadTrial(FRideWorld& World)
    {
        if (Enabled) return ObjectTrial::Load(World);
        return {};
    }
#endif

    void Ready(UGameViewportClient* Viewport, int32 Actors,int32 Visuals)
    {
        if (!Enabled || !Viewport || DrawHandle.IsValid()) return;
        ReadyMs=ElapsedMs();
        ActorCount=Actors;
        VisualCount=Visuals;
        Client=Viewport;
        Steps.Reserve(720);
        Frames.Reserve(4096);
        DrawHandle=Viewport->OnEndDraw().AddLambda([]()
        {
            if (Frames.Num()>=4096) return;
            const double Time=ElapsedMs();
            if (Frames.IsEmpty() && Client.IsValid()) Client->GetViewportSize(Size);
            const bool Sample=!Frames.IsEmpty() && Steps.Num()/60>Frames.Last().Steps/60;
            Frames.Add(FFrame{Steps.Num(),Time,Sample ? uint64(FPlatformMemory::GetStats().UsedPhysical) : 0});
        });
    }

    bool PrepareCounters()
    {
        if (!Enabled || !DrawHandle.IsValid() || Current) return false;
#if MALLOC_GT_HOOKS
        if (!GGameThreadMallocHook)
        {
            GGameThreadMallocHook=&CountCalls;
            FQueries Test;
            Current=&Test;
            void* Block=FMemory::Malloc(16);
            Block=FMemory::Realloc(Block,64);
            FMemory::Free(Block);
            Current=nullptr;
            Calibrated=Test.Malloc==1 && Test.Realloc==1 && Test.Free==1;
        }
        return Calibrated && GGameThreadMallocHook==&CountCalls;
#else
        return false;
#endif
    }

    void BeginStep()
    {
        if (!Enabled || !DrawHandle.IsValid() || Steps.Num()>=720) return;
        if (!Steps.Num()) PrepareCounters();
        Current=&Steps.AddDefaulted_GetRef().Queries;
        Started=FPlatformTime::Cycles64();
    }

    void AbortStep()
    {
        if (!Current) return;
        Current=nullptr;
        Steps.Pop(EAllowShrinking::No);
    }

    void EndStep(TArrayView<FBikeSimulation*> Bikes)
    {
        if (!Current) return;
        const uint64 Duration=FPlatformTime::Cycles64()-Started;
        Current=nullptr;
        auto& Row=Steps.Last();
        Row.Duration=Duration;
        for (const auto* Bike : Bikes)
        {
            const auto& S=Bike->GetState();
            Row.States.Add(FState{Bike->GetStepIndex(),S.Position,S.Speed,S.VerticalSpeed,S.TravelYaw,S.bGrounded});
        }
    }

    void Finish()
    {
        if (!Enabled || !DrawHandle.IsValid()) return;
        Enabled=false;
#if MALLOC_GT_HOOKS
        if (GGameThreadMallocHook==&CountCalls) GGameThreadMallocHook=nullptr;
#endif
        if (Client.IsValid())
        {
            Client->OnEndDraw().Remove(DrawHandle);
        }
        const auto Memory=FPlatformMemory::GetStats();
        const FString Path=FPaths::ProjectSavedDir()/TEXT("Reports/Tests/WorldData");
        IFileManager::Get().MakeDirectory(*Path,true);
        auto Save=[&](const TCHAR* File,const FString& Text)
        {
            if (!FFileHelper::SaveStringToFile(Text,*(Path/File),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
                UE_LOG(LogRideBaseline,Error,TEXT("Cannot save %s"),File);
        };
        // Disjoint scopes: child timers are included in their parent exactly once.
        const double Convert=Ms(EPhase::Convert)-Ms(EPhase::Read)-Ms(EPhase::Parse)-Ms(EPhase::Reference)-Ms(EPhase::Index);
        FString Metrics=TEXT("read_ms,parse_ms,reference_ms,convert_ms,index_ms,mesh_ms,create_ms,ready_ms,actors,visuals,width,height,hook,peak_bytes,end_bytes\n");
        Metrics+=FString::Printf(TEXT("%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%.0f,%.0f,%d,%llu,%llu\n"),
            Ms(EPhase::Read),Ms(EPhase::Parse),Ms(EPhase::Reference),Convert,Ms(EPhase::Index),Ms(EPhase::Mesh),
            Ms(EPhase::Display)-Ms(EPhase::Mesh),ReadyMs,ActorCount,VisualCount,Size.X,Size.Y,int32(Calibrated),
            uint64(Memory.PeakUsedPhysical),uint64(Memory.UsedPhysical));
        Save(TEXT("load.csv"),Metrics);
        if (!Blocks.IsEmpty())
        {
            FString Chunks=TEXT("ordinal,count,us\n");
            for (const auto& B : Blocks)
                Chunks+=FString::Printf(TEXT("%d,%d,%.4f\n"),B.Ordinal,B.Count,FPlatformTime::ToSeconds64(B.Duration)*1.e6);
            Save(TEXT("blocks.csv"),Chunks);
        }
        FString Times=TEXT("steps,draw_ms,working_set_bytes\n");
        for (const auto& F : Frames) Times+=FString::Printf(TEXT("%d,%.6f,%llu\n"),F.Steps,F.Time,F.WorkingSet);
        Save(TEXT("frames.csv"),Times);
        FString Samples=TEXT("step,us,support,candidates,triangles,malloc,realloc,free,cache_hits,cache_misses\n");
        FString States=TEXT("step,seat,index,x_cm,y_cm,z_cm,speed_cm_s,vz_cm_s,yaw_deg,grounded\n");
        int32 Index=0;
        for (const auto& Row : Steps)
        {
            const auto& Q=Row.Queries;
            Samples+=FString::Printf(TEXT("%d,%.4f,%d,%d,%d,%d,%d,%d,%d,%d\n"),++Index,
                FPlatformTime::ToSeconds64(Row.Duration)*1.e6,Q.Support,Q.Candidates,Q.Triangles,Q.Malloc,Q.Realloc,Q.Free,Q.CacheHits,Q.CacheMisses);
            int32 Seat=0;
            for (const auto& S : Row.States)
                States+=FString::Printf(TEXT("%d,%d,%llu,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d\n"),
                    Index,++Seat,S.Index,S.Position.X,S.Position.Y,S.Position.Z,S.Speed,S.Vz,S.Yaw,int32(S.Grounded));
        }
        Save(TEXT("steps.csv"),Samples);
        Save(TEXT("states.csv"),States);
#if UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
        ObjectTrial::Audit(Path);
#endif
    }
}
#endif
