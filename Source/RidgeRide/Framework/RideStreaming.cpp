#include "RideStreaming.h"
#include "RideVideoMemory.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Integration/SnapshotProbe.h"
#include "Algo/Reverse.h"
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

    void Include(FBoxes& Boxes,const FBox& Area)
    {
        if (Contains(Boxes,Area)) return;
        Boxes.RemoveAll([&](const FBox& B){return Area.IsInsideOrOn(B.Min) && Area.IsInsideOrOn(B.Max);});
        Boxes.Add(Area);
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
    FBoxes Required,Forecast,Views,Preview,Missing,Retry;
    bool Changed=false,Vacant=false;
    bool Locked=false,Waiting=false,Stopped=false,Staging=false,WantDetail=false,Exact=false;
    double WaitStart=0.,Slowest=.35;
    int32 WaitFrames=0,Quota=0;
    int64 CpuLimit=0,GpuLimit=0;
    uint64 PeakGpu=0,PeakWorld=0;
    int32 LocalViews=0;
    double Sight[2]{};
#if WITH_DEV_AUTOMATION_TESTS
    bool Reverse=false,OrderTest=false;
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
        const auto Limits=FRideMemoryBudget::Measure(PeakGpu,Budget);
        CpuLimit=Limits.Cpu;
        GpuLimit=Limits.Gpu;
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

    bool CoversStep(const FRegionData& A) const
    {
        return Complete(A.Boxes,Required) && Complete(A.Views,Views);
    }

    bool Ready() const { return Live && CoversStep(Live->Data); }
    bool Ahead() const
    {
        return Live && Complete(Live->Data.Boxes,Forecast) && Complete(Live->Data.Views,Preview);
    }

    void Plan()
    {
        Required.Reset();
        Forecast.Reset();
        Views.Reset();
        Preview.Reset();
        for (const auto& Range : Retry)
        {
            const auto B=Column(Range,2.);
            Include(Required,B);
            Include(Forecast,B);
        }
        for (const FLease& R : Leases)
        {
            // Auto leases describe the last complete seat plan until Begin
            // replaces it. External changes can arrive between two steps.
            if (R.Owner && R.Through<Safe) continue;
            const auto B=Column(R.Bounds);
            if (R.Required) Include(Required,B);
            Include(Forecast,B);
            if (R.Source==ESource::View || R.Source==ESource::Camera)
            {
                if (R.Required) Include(Views,B);
                Include(Preview,B);
            }
        }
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
    static bool Excess(TConstArrayView<FBox> Boxes,TConstArrayView<FBox> Needed)
    {
        for (const auto& B : Boxes)
        {
            bool Used=false;
            for (const auto& F : Needed)
            {
                if (!B.Intersect(F)) continue;
                if (B.GetSize().X<=F.GetSize().X+6500. && B.GetSize().Y<=F.GetSize().Y+6500.)
                    Used=true;
            }
            if (!Used) return true;
        }
        return false;
    }

    bool Excess(const FRegionData& A) const
    {
        return Excess(A.Boxes,Forecast) || Excess(A.Views,Preview);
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
        if (Decoration) A.Boxes=Live->Data.Views;
        else
        {
            A.LimitDisplay=true;
            const double Pad=Exact ? 3. : 1500.;
            for (const auto& B : (Exact ? Required : Forecast)) A.Boxes.Add(Column(B,Pad));
            for (const auto& B : (Exact ? Views : Preview)) A.Views.Add(Column(B,Pad));
#if WITH_DEV_AUTOMATION_TESTS
            if (Reverse) Algo::Reverse(A.Boxes);
            A.ReverseReads=Reverse;
            if (OrderTest && !Live)
                for (const auto& L : Leases)
                    if (!L.Owner && L.Source==ESource::View) A.Arrival.Add(Column(L.Bounds,Pad));
#endif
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
        auto& Next=Job->Data.Scene;
        const auto& Old=BaseScene.ForQuery();
        TMap<FContactScene::FObjectKey,int32> Slots;
        Slots.Reserve(Next.Bodies.Num());
        for (int32 I=0;I<Next.Bodies.Num();++I)
        {
            const auto& B=Next.Bodies[I];
            Slots.Add({B.Id,B.PartId},I);
        }
        for (auto* Bike : Bikes) Bike->RebindContacts(Old,Next,Slots);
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
        WantDetail=!Live->Data.Views.IsEmpty();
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
        if (Job && !Job->Data.DetailOnly && (!CoversStep(Job->Data) ||
            (Ready() && Excess(Job->Data) && Ahead()))) Cancel();
        if (Job && Job->Data.DetailOnly && (!Ready() || (!Exact && !Ahead()))) Cancel();
        Display.Pump(Quota,Quota);
        const auto& D=Display.Stats();
        if (D.Submitted || D.Released)
            UE_LOG(LogTemp,Display,TEXT("StreamDisplay safe=%llu active=%d staged=%d details=%d queued=%d retiring=%d submitted=%d released=%d ms=%.4f"),
                Safe,D.Active,D.Staged,D.Details,D.Queued,D.Retiring,D.Submitted,D.Released,D.ReleaseMs);
        if (Vacant && Display.Ready()) { Display.Publish(); Vacant=false; }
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
#if WITH_DEV_AUTOMATION_TESTS
                        if (DecorateForTest)
                            for (auto& V : Job->Data.Visuals) DecorateForTest(V);
#endif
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
        if (Need || (!Exact && (!Ahead() ||
            (Safe>=PublishedStep+60 && Excess(Live->Data))))) Start(false);
        else if (WantDetail) { WantDetail=false; Start(true); }
        if (Waiting && !Need) Waiting=false;
    }
};

thread_local FRideStreaming::FState* FRideStreaming::FState::Current=nullptr;
FRideStreaming::FRideStreaming(UWorld& World,UMaterialInterface* Material,int32 LocalViews)
    : State(MakeUnique<FState>(World,Material))
{
    State->LocalViews=FMath::Clamp(LocalViews,0,2);
}
FRideStreaming::~FRideStreaming()=default;

bool FRideStreaming::Register(const FLease& R)
{
    auto& S=*State;
    if (R.Required && (R.Source==ESource::Camera || R.Source==ESource::AI)) return false;
    if (S.Locked || S.Epoch!=FRideTravel::WorldId() || !R.Owner || R.Through<S.Safe || !R.Bounds.IsValid || R.Bounds.Min.ContainsNaN() ||
        R.Bounds.Min.GetAbsMax()>Edge || R.Bounds.Max.GetAbsMax()>Edge ||
        R.Bounds.Max.ContainsNaN() || R.Bounds.GetSize().GetMin()<0.) return false;
    S.Changed=true;
    for (auto& L : S.Leases)
        if (L.Source==R.Source && L.Owner==R.Owner) { L=R; return true; }
    S.Leases.Add(R);
    return true;
}

void FRideStreaming::Release(ESource Source,uint64 Owner)
{
    check(!State->Locked);
    State->Changed=true;
    State->Leases.RemoveAll([&](const FLease& L){return L.Source==Source && L.Owner==Owner;});
}

void FRideStreaming::RosterChanged()
{
    auto& S=*State;
    check(!S.Locked);
    // A rejected trial was speculative for the previous roster. Cancel it
    // before Pump can publish or fail an obsolete exact read.
    S.Cancel();
    S.Leases.RemoveAll([](const FLease& L){return !L.Owner;});
    S.Retry.Reset();
    S.Waiting=S.Exact=false;
    S.Changed=true;
}

void FRideStreaming::Pump(TArrayView<FBikeSimulation*> Bikes)
{
    // An external lease may have been replaced or cancelled since the last
    // simulation step, including on a frame in which no step is due.
    if (State->Changed) { State->Plan(); State->Changed=false; }
    State->Pump(Bikes);
}

bool FRideStreaming::Prime(TConstArrayView<FVector> Positions,TConstArrayView<FVector> Velocities)
{
    State->Leases.RemoveAll([](const FLease& L){return !L.Owner;});
    const auto& Launch=FRidgeLaunch::Get();
    const FVector Initial=FRotator(0.,Launch.Yaw.Get(RideSurface::StartYaw()),0.).Vector()*Launch.Speed;
    int32 Seat=0;
    for (const auto P : Positions)
    {
        const bool Local=Seat<State->LocalViews;
        const FVector Velocity=Velocities.IsValidIndex(Seat) ? Velocities[Seat] : Initial;
        const double Speed=Velocity.Size2D();
        const double Sight=1200.+.75*Speed+Speed*Speed/800.;
        if (Local) State->Sight[Seat]=Sight;
        ++Seat;
        const double Ahead=Local ? Sight+Speed*State->Slowest : Speed*(State->Slowest+.25);
        const auto B=FBox(P,P)+(P+Velocity.GetSafeNormal2D()*Ahead);
        State->Leases.Add({Local ? ESource::View : ESource::Rider,0,B.ExpandBy(1400.+Speed*(.25+.5*State->Slowest)),0,true});
    }
    return State->Gate();
}

bool FRideStreaming::Begin(TArrayView<FBikeSimulation*> Bikes,uint64 SafeStep)
{
    auto& S=*State;
    check(!S.Locked);
    if (S.Epoch!=FRideTravel::WorldId()) return false;
    S.Safe=SafeStep;
    S.Sight[0]=S.Sight[1]=0.;
    if (Bikes.IsEmpty())
    {
        S.Cancel();
        S.Leases.Reset();
        S.Retry.Reset();
        S.Plan();
        S.Waiting=S.WantDetail=S.Exact=false;
        if (S.Live)
        {
            RideSurface::ResetSupportCursor();
            FRideWorld::Get().Contacts.Published.Reset();
            S.Display.Stage(S.World,S.Material,{});
            S.Live.Reset();
            S.Detail.Reset();
            S.Vacant=true;
        }
        return false;
    }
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
        const bool Local=Seat>=1 && Seat<=S.LocalViews;
        if (Local) S.Sight[Seat-1]=Sight;
        const auto Add=[&](ESource Kind,FVector A,FVector B,double Margin,bool Hard=true)
        {
            S.Leases.Add({Kind,0,(FBox(A,A)+B).ExpandBy(Margin),SafeStep,Hard});
        };
        Add(ESource::Rider,P,P+Velocity*FBikeSimulation::Step,350.);
        const FRideTuning Defaults;
        const bool Rewind=Bike->IsRewinding();
        const FVector Tail=Rewind ? P-Velocity*FBikeSimulation::RewindRate*S.Slowest : P;
        if (Local)
        {
            Add(ESource::View,P,P+Dir*Sight,1200.+Speed*.25);
            // Landing can extend braking distance in one step. Anticipate it
            // in the optional corridor, including the fan swept while turning.
            const double Next=Speed+(R.bGrounded && !Rewind ? 0. : Defaults.CleanSpeedGain);
            const double Future=FMath::Max(Sight,1200.+.75*Next+Next*Next/800.);
            // The velocity heading lags the handlebar during turn-in. Allow
            // for a ramp from straight to full steering during a read, then
            // use the faster observed rotation. Only widen optional requests.
            const auto& Previous=Bike->GetPreviousState();
            const double Angle=FMath::Max(
                FMath::Abs(FMath::FindDeltaAngleDegrees(Previous.TravelYaw,R.TravelYaw)),
                FMath::Abs(FMath::FindDeltaAngleDegrees(Previous.Yaw,R.Yaw)));
            const double Rate=FMath::Max(.5*Defaults.SteerRate,Angle/FBikeSimulation::Step);
            const double Fan=Future*FMath::Sin(FMath::DegreesToRadians(FMath::Min(35.,Rate*S.Slowest)));
            const FVector Tip=P+Dir*(Future+Next*S.Slowest);
            const FVector Side=FVector(-Dir.Y,Dir.X,0.)*Fan;
            const FBox Corridor=(FBox(Tail,Tail)+P)+(Tip+Side)+(Tip-Side);
            S.Leases.Add({ESource::Camera,0,Corridor.ExpandBy(1400.+Next*(.25+.5*S.Slowest)),SafeStep,false});
        }
        else
        {
            // The next sweep and potential landing are mandatory. Forecast
            // through the measured load time without building a remote viewport.
            if (Air>0.) Add(ESource::Rider,P,P+Velocity*Air,350.);
            const double Jump=2.*Defaults.MaxJumpSpeed/Defaults.Gravity;
            Add(ESource::Rider,Tail,P+Velocity*(FMath::Max(Air,Jump)+S.Slowest+.25),500.+Speed*.25,false);
        }
        if (R.Toss.Active())
            Add(ESource::Toss,R.Toss.Phase==ETossPhase::Locked ? P : R.Toss.Location,R.Toss.Marker,200.);
        if (R.IsDown()) Add(ESource::Detached,R.Recovery.Rider,R.Recovery.Rider+R.Recovery.RiderSlide*FBikeSimulation::Step,350.);
        if (auto Destination=Bike->PendingDestination())
            Add(Local ? ESource::View : ESource::Return,*Destination,*Destination,1200.);
    }
    if (!S.Gate()) return false;
    S.Locked=true;
    S.Missing.Reset();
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
    if (!S || !S->Locked) return;
    // A legal sweep at the route end can extend beyond the index domain.
    // Retry only the intersection that the directory can actually cover.
    const FBox Domain{FVector(-Edge),FVector(Edge)};
    if (!Range.Intersect(Domain)) return;
    const FBox Inside=Range.Overlap(Domain);
    if (!Contains(S->Live->Data.Boxes,Inside)) Include(S->Missing,Inside);
}

bool FRideStreaming::WaitingForRegion() const { return State->Waiting; }

bool FRideStreaming::Finish(bool Valid)
{
    auto& S=*State;
    check(S.Locked);
#if WITH_DEV_AUTOMATION_TESTS
    if (S.Fault.IsValid) { Require(S.Fault); S.Fault.Init(); }
    if (!S.Missing.IsEmpty()) ++S.Rollbacks;
#endif
    S.Locked=false;
    if (!Valid || S.Epoch!=FRideTravel::WorldId()) return false;
    if (!S.Missing.IsEmpty())
    {
        for (const auto& B : S.Missing) Include(S.Retry,B);
        S.Plan();
        if (!S.Waiting) { S.Waiting=true; S.WaitStart=FPlatformTime::Seconds(); S.WaitFrames=0; }
        return false;
    }
    S.Retry.Reset();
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
            !S.Vacant && !S.Job && !S.Retired.IsValid() && !D.Retiring && !D.Queued && !S.WantDetail};
}
void FRideStreaming::ReverseCompletion(bool Reverse) { State->Reverse=Reverse; State->OrderTest=true; }
void FRideStreaming::DelayCompletion(int32 Frames) { State->Delay=Frames; }
void FRideStreaming::InjectMiss(FBox Range) { State->Fault=Range; }
#endif
