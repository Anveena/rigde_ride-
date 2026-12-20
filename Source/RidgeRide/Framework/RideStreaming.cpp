#include "RideStreaming.h"
#include "RideVideoMemory.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Integration/SnapshotProbe.h"
#endif
#include "WorldTravel.h"
#include "Async/Async.h"
#include "Launch/RidgeLaunch.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Environment/StreamDisplay.h"
#include "World/Protocol/SpatialAssembly.h"
#include "World/Protocol/SpatialStore.h"

namespace
{
    using FRegionData=WorldMessages::FAssembly;
    using FBoxes=TArray<FBox,TInlineAllocator<32>>;
    constexpr double Edge=4000000.;
    constexpr int64 MiB=1024*1024;
    // The support solver can look indefinitely below the wheel. Keep full columns.
    FBox Column(FBox B,double Pad=0.)
    {
        B=B.ExpandBy(Pad);
        B.Min=B.Min.ComponentMax(FVector(-Edge));
        B.Max=B.Max.ComponentMin(FVector(Edge));
        B.Min.Z=-Edge;
        B.Max.Z=Edge;
        return B;
    }

    bool Contains(TConstArrayView<FBox> Boxes,const FBox& B)
    {
        for (const FBox& Box : Boxes)
            if (Box.IsInsideOrOn(B.Min) && Box.IsInsideOrOn(B.Max)) return true;
        return false;
    }

    bool Complete(TConstArrayView<FBox> Boxes,TConstArrayView<FBox> Needed)
    {
        for (const auto& B : Needed) if (!Contains(Boxes,B)) return false;
        return true;
    }

    struct FReadBatch
    {
        uint64 Serial=0;
        double Start=FPlatformTime::Seconds();
        FRegionData Data;
        FString Error;
        bool Ok=false;
    };
}

struct FRideStreaming::FState
{
    static thread_local FState* Current;
    UWorld& World;
    UMaterialInterface* Material;
    uint64 Epoch=FRideTravel::WorldId(),Serial=0,Safe=0,PublishedStep=0;
    TSharedPtr<const WorldMessages::FSpatialStore> Store=FRideWorld::Get().Partition;
    TSharedPtr<FContactScene> Base=MakeShared<FContactScene>();
    TSharedPtr<FReadBatch> Live,Detail,Job;
    TFuture<void> Task;
    TFuture<double> Retired;
    FStreamDisplay Display;
    TArray<FLease,TInlineAllocator<32>> Leases;
    FBoxes Required,Forecast;
    FBox Missing{ForceInit},Retry{ForceInit};
    bool Locked=false,Waiting=false,Stopped=false,Staging=false,WantDetail=false,Exact=false;
    double WaitStart=0.,Slowest=.35;
    int32 WaitFrames=0,Quota=0;
    int64 CpuLimit=0,GpuLimit=0;
    uint64 PeakGpu=0,PeakWorld=0;
    double Sight[2]{};
#if WITH_DEV_AUTOMATION_TESTS
    int32 Delay=0,Discarded=0,Rollbacks=0;
    FBox Fault{ForceInit};
#endif

    FState(UWorld& W,UMaterialInterface* M) : World(W),Material(M)
    {
        check(Store && !Current);
        Current=this;
        const auto& C=FRideWorld::Get().Contacts;
        Base->Materials=C.Materials;
        Base->Trails=C.Trails;
        const auto Mem=FPlatformMemory::GetStats();
        uint64 Budget;
        PeakGpu=RideVideoMemory(Budget);
        CpuLimit=FMath::Min<int64>(1024*MiB,FMath::Min(Mem.AvailableVirtual,Mem.AvailablePhysical)/4);
        GpuLimit=Budget ? FMath::Min<int64>(512*MiB,(Budget-FMath::Min(Budget,PeakGpu))/4) : 128*MiB;
        Quota=CpuLimit>=512*MiB && GpuLimit>=256*MiB ? 64 : 16;
        UE_LOG(LogTemp,Display,TEXT("StreamBudget world=%llu cpu=%lld gpu=%lld quota=%d reads=1 process=%llu video=%llu budget=%llu"),
            Epoch,CpuLimit,GpuLimit,Quota,uint64(Mem.UsedPhysical),PeakGpu,Budget);
    }

    void Cancel()
    {
        if (!Job || Job->Data.Cancelled->load()) return;
        Job->Data.Cancelled->store(true);
        if (Staging) { Display.Cancel(); Staging=false; }
        UE_LOG(LogTemp,Display,TEXT("StreamQueue cancel world=%llu safe=%llu ticket=%llu"),Epoch,Safe,Job->Serial);
    }

    ~FState()
    {
        Cancel();
        if (Epoch==FRideTravel::WorldId())
        {
            RideSurface::ResetSupportCursor();
            FRideWorld::Get().Contacts.Published.Reset();
        }
        if (Current==this) Current=nullptr;
        UE_LOG(LogTemp,Display,TEXT("StreamQueue close world=%llu safe=%llu tickets=%llu peakWorld=%llu peakGpu=%llu"),
            Epoch,Safe,Serial,PeakWorld,PeakGpu);
    }

    void Fail(const FString& Reason)
    {
        if (Stopped) return;
        Stopped=true;
        Cancel();
        UE_LOG(LogTemp,Error,TEXT("StreamQueue failed world=%llu safe=%llu ticket=%llu depth=%d waitFrames=%d reason=%s"),
            Epoch,Safe,Serial,int32(Job.IsValid()),WaitFrames,*Reason);
        FPlatformMisc::RequestExitWithStatus(false,3);
    }

    bool Ready() const { return Live && Complete(Live->Data.Boxes,Required); }

    void Plan()
    {
        Required.Reset();
        Forecast.Reset();
        if (Retry.IsValid) Required.Add(Column(Retry,2.));
        for (const FLease& R : Leases)
        {
            if (R.Through<Safe) continue;
            const auto B=Column(R.Bounds);
            if (R.Required && !Contains(Required,B)) Required.Add(B);
            if (!Contains(Forecast,B)) Forecast.Add(B);
        }
        if (Retry.IsValid) Forecast.Add(Column(Retry,2.));
    }

    bool Gate()
    {
        if (Stopped || Epoch!=FRideTravel::WorldId()) return false;
        Plan();
        if (!Ready())
        {
            if (!Waiting) { Waiting=true; WaitStart=FPlatformTime::Seconds(); WaitFrames=0; }
            return false;
        }
        Waiting=false;
        return true;
    }

    // Hysteresis avoids rebuilding just because the rider is close to a
    // boundary. Drop a detached lease or a long braking corridor after 0.5 s.
    bool Excess(TConstArrayView<FBox> Boxes) const
    {
        for (const auto& B : Boxes)
        {
            bool Used=false;
            for (const auto& F : Forecast)
            {
                if (!B.Intersect(F)) continue;
                if (B.GetSize().X<=F.GetSize().X+6500. && B.GetSize().Y<=F.GetSize().Y+6500.)
                    Used=true;
            }
            if (!Used) return true;
        }
        return false;
    }

    void Start(bool Decoration)
    {
        Job=MakeShared<FReadBatch>();
        Job->Serial=++Serial;
        auto& A=Job->Data;
        A.DetailOnly=Decoration;
        A.CriticalOnly=!Decoration;
        A.Cancelled=MakeShared<std::atomic<bool>>(false);
        // Reserve one generation for replacement, including in-flight expansion.
        A.Budget=Decoration ? CpuLimit/8 : CpuLimit*3/8;
        if (Decoration) A.Boxes=Live->Data.Boxes;
        else for (const auto& B : (Exact ? Required : Forecast))
        {
            const auto Area=Column(B,Exact ? 3. : 1500.);
            if (!Contains(A.Boxes,Area)) A.Boxes.Add(Area);
        }
        const auto& Box=A.Boxes[0];
        UE_LOG(LogTemp,Display,TEXT("StreamQueue request world=%llu safe=%llu ticket=%llu depth=1 detail=%d exact=%d boxes=%d x=%.3f..%.3f y=%.3f..%.3f"),
            Epoch,Safe,Serial,int32(Decoration),int32(Exact),A.Boxes.Num(),Box.Min.X,Box.Max.X,Box.Min.Y,Box.Max.Y);
        Task=Async(EAsyncExecution::ThreadPool,[Request=Job,Directory=Store,Materials=Base]()
        {
            Request->Ok=Request->Data.Load(*Directory,*Materials,Request->Error);
        });
    }

    void Report(const FReadBatch& Batch)
    {
        const auto& A=Batch.Data;
        for (int32 I=0;I<=8;++I)
        {
            const auto& L=A.Layers[I];
            UE_LOG(LogTemp,Display,TEXT("StreamLayer ticket=%llu layer=%d read=%lld pages=%lld items=%lld resident=%lld"),
                Batch.Serial,I,int64(L.ReadBytes),int64(L.Pages),int64(L.Items),int64(L.ResidentBytes));
        }
        uint64 Budget;
        const uint64 Gpu=RideVideoMemory(Budget);
        PeakGpu=FMath::Max(Gpu,PeakGpu);
        const auto Mem=FPlatformMemory::GetStats();
        int64 Overlap=Live ? A.OverlapBytes(Live->Data) : 0;
        if (Detail && Live)
            Overlap+=Detail->Data.OverlapBytes(Live->Data)+Detail->Data.OverlapBytes(A,&Live->Data);
        const int64 Resident=A.Bytes+2*A.PanelBytes+(Live ? Live->Data.Bytes+2*Live->Data.PanelBytes-Overlap : 0)
            +(Detail ? Detail->Data.Bytes+2*Detail->Data.PanelBytes : 0);
        PeakWorld=FMath::Max(PeakWorld,uint64(Resident));
        UE_LOG(LogTemp,Display,TEXT("StreamReady ticket=%llu bytes=%lld panel=%lld graphics=%lld definitions=%d shared=%lld overlap=%lld worldBytes=%lld process=%llu peak=%llu video=%llu peakGpu=%llu ms=%.4f"),
            Batch.Serial,A.Bytes,int64(A.PanelBytes),A.GraphicsBytes,A.Definitions,A.SharedHits,Overlap,Resident,
            uint64(Mem.UsedPhysical),uint64(Mem.PeakUsedPhysical),Gpu,PeakGpu,(FPlatformTime::Seconds()-Batch.Start)*1000.);
    }

    void Publish(TArrayView<FBikeSimulation*> Bikes)
    {
        const auto& BaseScene=FRideWorld::Get().Contacts;
        const auto& Next=Job->Data.Scene;
        const auto& Old=BaseScene.ForQuery();
        for (auto* Bike : Bikes) Bike->RebindContacts(Old,Next);
        RideSurface::ResetSupportCursor();
        BaseScene.Published=TSharedPtr<const FContactScene>(Job,&Next);
        Display.Publish();
        if (Live)
        {
#if WITH_DEV_AUTOMATION_TESTS
            FSnapshotProbe::RegionPublished();
#endif
            UE_LOG(LogTemp,Display,TEXT("StreamQueue release world=%llu safe=%llu ticket=%llu labels=%d"),
                Epoch,Safe,Live->Serial,Live->Data.Scene.Instances.Num());
            Retired=Async(EAsyncExecution::ThreadPool,[Previous=MoveTemp(Live),Extras=MoveTemp(Detail)]() mutable
            {
                const double T=FPlatformTime::Seconds();
                Previous.Reset();
                Extras.Reset();
                return (FPlatformTime::Seconds()-T)*1000.;
            });
        }
        Live=MoveTemp(Job);
        const double Elapsed=FPlatformTime::Seconds()-Live->Start;
        Slowest=FMath::Max(Slowest,Elapsed);
        PublishedStep=Safe;
        Staging=false;
        WantDetail=true;
        const auto& D=Display.Stats();
        UE_LOG(LogTemp,Display,TEXT("StreamQueue publish world=%llu safe=%llu ticket=%llu depth=0 labels=%d bodies=%d visible=%d shared=%d frames=%d wait=%.6f prepare=%.6f view1=%.2f view2=%.2f names=%d"),
            Epoch,Safe,Live->Serial,Next.Instances.Num(),Next.Bodies.Num(),D.Active,D.Shared,Waiting ? WaitFrames : 0,
            Waiting ? FPlatformTime::Seconds()-WaitStart : 0.,Elapsed,Sight[0],Sight[1],FName::GetNumAnsiNames()+FName::GetNumWideNames());
    }

    void Pump(TArrayView<FBikeSimulation*> Bikes)
    {
        check(!Locked);
        if (Stopped || Epoch!=FRideTravel::WorldId()) return;
        if (Waiting)
        {
            ++WaitFrames;
            if (FPlatformTime::Seconds()-WaitStart>15.) return Fail(TEXT("required region timeout"));
        }
        if (Retired.IsValid() && Retired.IsReady())
        {
            const double Ms=Retired.Get();
            Retired=TFuture<double>();
            UE_LOG(LogTemp,Display,TEXT("StreamRelease world=%llu safe=%llu cpuMs=%.4f"),Epoch,Safe,Ms);
        }
        if (Job && !Job->Data.DetailOnly && (!Complete(Job->Data.Boxes,Required) ||
            (Ready() && Excess(Job->Data.Boxes) && Complete(Live->Data.Boxes,Forecast)))) Cancel();
        if (Job && Job->Data.DetailOnly && (!Ready() || (!Exact && !Complete(Live->Data.Boxes,Forecast)))) Cancel();
        Display.Pump(Quota,Quota);
        const auto& D=Display.Stats();
        if (D.Submitted || D.Released)
            UE_LOG(LogTemp,Display,TEXT("StreamDisplay safe=%llu active=%d staged=%d details=%d queued=%d retiring=%d submitted=%d released=%d ms=%.4f"),
                Safe,D.Active,D.Staged,D.Details,D.Queued,D.Retiring,D.Submitted,D.Released,D.ReleaseMs);
        if (Display.Failed()) return Fail(TEXT("key geometry unavailable"));
        if (Job)
        {
            if (!Task.IsReady()) return;
#if WITH_DEV_AUTOMATION_TESTS
            if (Delay>0) { --Delay; return; }
#endif
            const auto& A=Job->Data;
            if (A.Cancelled->load())
            {
#if WITH_DEV_AUTOMATION_TESTS
                ++Discarded;
#endif
                UE_LOG(LogTemp,Display,TEXT("StreamQueue discard world=%llu safe=%llu ticket=%llu"),Epoch,Safe,Job->Serial);
                Job.Reset();
            }
            else if (!Staging)
            {
                const int64 Limit=A.DetailOnly ? GpuLimit/8 : GpuLimit*3/8;
                if (!Job->Ok || A.GraphicsBytes>Limit || A.Bytes+2*A.PanelBytes>A.Budget)
                {
                    const FString Reason=Job->Ok ? TEXT("expanded region exceeds budget") : Job->Error;
                    if (Exact && !A.DetailOnly) return Fail(Reason);
                    UE_LOG(LogTemp,Warning,TEXT("StreamQueue defer world=%llu safe=%llu ticket=%llu reason=%s"),Epoch,Safe,Job->Serial,*Reason);
                    if (!A.DetailOnly) { Exact=true; PublishedStep=Safe; }
                    Job.Reset();
                }
                else
                {
                    Report(*Job);
                    if (A.DetailOnly)
                    {
                        Display.Detail(A.Visuals);
                        Detail=MoveTemp(Job);
                    }
                    else
                    {
                        Display.Stage(World,Material,A.Visuals);
                        Staging=true;
                    }
                }
            }
            if (Staging && Display.Ready() && !Retired.IsValid()) Publish(Bikes);
        }
        if (Job || Required.IsEmpty() || Retired.IsValid()) return;
        const bool Need=!Ready();
        if (Exact && Safe>=PublishedStep+60) Exact=false;
        if (Need || (!Exact && (!Complete(Live->Data.Boxes,Forecast) ||
            (Safe>=PublishedStep+60 && Excess(Live->Data.Boxes))))) Start(false);
        else if (WantDetail) { WantDetail=false; Start(true); }
        if (Waiting && !Need) Waiting=false;
    }
};

thread_local FRideStreaming::FState* FRideStreaming::FState::Current=nullptr;
FRideStreaming::FRideStreaming(UWorld& World,UMaterialInterface* Material) : State(MakeUnique<FState>(World,Material)) {}
FRideStreaming::~FRideStreaming()=default;

bool FRideStreaming::Register(const FLease& R)
{
    auto& S=*State;
    if (S.Locked || !R.Owner || R.Through<S.Safe || !R.Bounds.IsValid || R.Bounds.Min.ContainsNaN() ||
        R.Bounds.Min.GetAbsMax()>Edge || R.Bounds.Max.GetAbsMax()>Edge ||
        R.Bounds.Max.ContainsNaN() || R.Bounds.GetSize().GetMin()<0.) return false;
    for (auto& L : S.Leases)
        if (L.Source==R.Source && L.Owner==R.Owner) { L=R; return true; }
    S.Leases.Add(R);
    return true;
}

void FRideStreaming::Release(ESource Source,uint64 Owner)
{
    check(!State->Locked);
    State->Leases.RemoveAll([&](const FLease& L){return L.Source==Source && L.Owner==Owner;});
}

void FRideStreaming::Pump(TArrayView<FBikeSimulation*> Bikes) { State->Pump(Bikes); }

bool FRideStreaming::Prime(TConstArrayView<FVector> Positions)
{
    State->Leases.Reset();
    const auto& Launch=FRidgeLaunch::Get();
    const double Speed=Launch.Speed;
    const double Sight=1200.+.75*Speed+Speed*Speed/800.;
    const FVector Dir=FRotator(0.,Launch.Yaw.Get(RideSurface::StartYaw()),0.).Vector();
    int32 Seat=0;
    for (const auto P : Positions)
    {
        if (Seat<2) State->Sight[Seat++]=Sight;
        const auto B=FBox(P,P)+(P+Dir*(Speed>0. ? Sight+Speed*State->Slowest : 0.));
        State->Leases.Add({ESource::Return,0,B.ExpandBy(1400.+Speed*(.25+.5*State->Slowest)),0,true});
    }
    return State->Gate();
}

bool FRideStreaming::Begin(TArrayView<FBikeSimulation*> Bikes,uint64 SafeStep)
{
    auto& S=*State;
    S.Safe=SafeStep;
    S.Leases.RemoveAll([&](const FLease& L){return L.Through<SafeStep || !L.Owner;});
    for (const auto* Bike : Bikes)
    {
        const auto& R=Bike->GetState();
        const FVector P=R.Position;
        const FVector Velocity=FRotator(0.,R.TravelYaw,0.).Vector()*R.Speed+R.PushVelocity;
        const double Speed=Velocity.Size2D();
        const FVector Dir=Velocity.GetSafeNormal2D();
        // 750 ms reaction, 4 m/s^2 braking allowance. Include the ballistic
        // landing corridor even when its downrange extent exceeds stopping range.
        const double Vz=R.VerticalSpeed;
        const double Air=R.bGrounded ? 0. : (Vz+FMath::Sqrt(Vz*Vz+1960.*FMath::Max(0.,R.FlightGap)))/980.;
        const double Sight=1200.+FMath::Max(.75*Speed+Speed*Speed/800.,Speed*Air);
        const int32 Seat=int32(Bike->GetIdentity().Seat);
        if (Seat>=1 && Seat<=2) S.Sight[Seat-1]=Sight;
        const auto Add=[&](ESource Kind,FVector A,FVector B,double Margin,bool Hard=true)
        {
            S.Leases.Add({Kind,0,(FBox(A,A)+B).ExpandBy(Margin),SafeStep,Hard});
        };
        Add(ESource::Rider,P,P+Velocity*FBikeSimulation::Step,350.);
        Add(ESource::View,P,P+Dir*Sight,1200.+Speed*.25);
        Add(ESource::Camera,P,P+Dir*(Sight+Speed*S.Slowest),1400.+Speed*(.25+.5*S.Slowest),false);
        if (R.Toss.Active()) Add(ESource::Toss,R.Toss.Location,R.Toss.Marker,200.);
        if (R.IsDown()) Add(ESource::Detached,R.Recovery.Rider,R.Recovery.Rider+R.Recovery.RiderSlide*FBikeSimulation::Step,350.);
        if (auto Destination=Bike->PendingDestination()) Add(ESource::Return,*Destination,*Destination,1200.);
    }
    if (!S.Gate()) return false;
    S.Locked=true;
    S.Missing.Init();
    return true;
}

bool FRideStreaming::Covers(const FBox& Range)
{
    const auto* S=FState::Current;
    return S && S->Live && S->Epoch==FRideTravel::WorldId() && Contains(S->Live->Data.Boxes,Range);
}

void FRideStreaming::Require(const FBox& Range)
{
    auto* S=FState::Current;
    if (S && S->Locked && !Contains(S->Live->Data.Boxes,Range)) S->Missing+=Range;
}

bool FRideStreaming::Finish()
{
    auto& S=*State;
    check(S.Locked);
#if WITH_DEV_AUTOMATION_TESTS
    if (S.Fault.IsValid) { Require(S.Fault); S.Fault.Init(); }
    if (S.Missing.IsValid) ++S.Rollbacks;
#endif
    S.Locked=false;
    if (S.Missing.IsValid || S.Epoch!=FRideTravel::WorldId())
    {
        S.Retry+=S.Missing;
        S.Plan();
        if (!S.Waiting) { S.Waiting=true; S.WaitStart=FPlatformTime::Seconds(); S.WaitFrames=0; }
        return false;
    }
    S.Retry.Init();
    ++S.Safe;
    return true;
}

#if WITH_DEV_AUTOMATION_TESTS
FRideStreaming::FProbe FRideStreaming::Inspect() const
{
    const auto& S=*State;
    const auto& D=S.Display.Stats();
    const auto& C=FRideWorld::Get().Contacts.ForQuery();
    int32 Visible=0;
    for (const auto& B : C.Bodies) Visible+=S.Display.Visible(B.Id,B.PartId);
    return {S.Safe,S.Live ? S.Live->Serial : 0,C.Instances.Num(),C.Bodies.Num(),Visible,
            int32(S.Job.IsValid()),S.Discarded,S.Rollbacks,S.Waiting,
            !S.Job && !S.Retired.IsValid() && !D.Retiring && !D.Queued && !S.WantDetail};
}
void FRideStreaming::DelayCompletion(int32 Frames) { State->Delay=Frames; }
void FRideStreaming::InjectMiss(FBox Range) { State->Fault=Range; }
#endif
