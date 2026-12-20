#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/RidgeGameMode.h"
#include "Framework/RideSnapshot.h"
#include "Framework/RideStreaming.h"
#include "Framework/RideVideoMemory.h"
#include "Materials/MaterialInterface.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Simulation/Common/RideUnits.h"
#include "Tests/RidgeTestOutput.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Collision/WorldQuery.h"
#include "World/Protocol/SpatialAssembly.h"

namespace
{
    // The same five rosters and input streams run in the eager oracle, the
    // regular asynchronous pass and the delayed, reverse-completion pass.
    struct FStreamRoute
    {
        const TCHAR* Name;
        int32 Count;
        bool Spread;
        FVector Origin(int32 I) const
        {
            if (!Spread && Count==16) return {-900.+450.*(I%4),65.*(I/4-1.5),360.};
            if (I==0 || !Spread) return {0.,65.*I,360.};
            if (I==1) return {27500.,1550.,0.};
            if (I==2) return {12000.,3800.,0.}; // Cross the rail broadside.
            return {1700.*I, -3700.+(I%7)*1100.,0.};
        }
        double Heading(int32 I) const
        {
            if (Spread && I==2) return -90.;
            return Spread && I%2 ? 180. : 0.;
        }
    };
    constexpr FStreamRoute StreamRoutes[]={
        {TEXT("Solo"),1,false}, {TEXT("Shared"),2,false}, {TEXT("Separate"),2,true},
        {TEXT("Cluster"),16,false}, {TEXT("Spread"),16,true}
    };
    constexpr int32 RouteSteps=1200;

    struct FStreamTrace
    {
        FString Oracle=TEXT("route,step,state,events,contacts\n"),Actual=Oracle;
        FString Tracks=TEXT("route,step,seat,x,y,z,kmh,vz,yaw,grounded,down,life,rewind,takeoff,landing,crash,hit,id,part,slot\n");
        FString Controls=TEXT("route,step,seat,sequence,time,action,value\n");
        FString Resources=TEXT("route,frame,wall,step,ticket,labels,bodies,visible,pending,rollbacks,waiting,cpu,peak,gpu,deck,empty\n");
        FString Waits=TEXT("route,step,reason,begin,end,seconds,backlog\n");
        TArray<FString> Expected;
        bool Save(const TCHAR* File,const FString& Data) const
        {
            return FFileHelper::SaveStringToFile(Data,*(RidgeTestOutput::Directory()/File),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        }
        bool Flush() const
        {
            return Save(TEXT("matrix-stream.csv"),Actual) && Save(TEXT("matrix-tracks.csv"),Tracks) &&
                Save(TEXT("matrix-inputs.csv"),Controls) && Save(TEXT("matrix-resources.csv"),Resources) &&
                Save(TEXT("matrix-waits.csv"),Waits);
        }
    };

    struct FStreamRun
    {
        TArray<FBikeSimulation> Sims;
        TArray<FBikeSimulation*> Bikes;
        TArray<FBikeSimulation::FStepJournal> Journals;
        TArray<FRideInteraction> Events;
        TArray<FVector> Spawn,Velocity;
        FRideSnapshot Snapshot;
        FRideClock Clock{FBikeSimulation::Step};
        int32 Route=0;
        uint64 Binding=0;
        double Start=0.,WaitAt=0.;
        const TCHAR* Reason=nullptr;
        bool Injected=false,Leaving=false;

        void Prepare()
        {
            const auto& R=StreamRoutes[Route];
            Spawn.Reset();
            Velocity.Reset();
            for (int32 I=0;I<R.Count;++I)
            {
                Spawn.Add(R.Origin(I));
                Velocity.Add(FRotator(0.,R.Heading(I),0.).Vector()*RideUnits::FromKmh(250.));
            }
            Start=FPlatformTime::Seconds();
            WaitAt=0.;
            Reason=TEXT("spawn");
            Injected=Leaving=false;
            Clock.Start(0.);
            Clock.Block(0.,true);
        }

        void StartBikes(bool Reverse)
        {
            const auto& R=StreamRoutes[Route];
            Binding=0;
            Bikes.Reset();
            Sims.Reset();
            Sims.SetNum(R.Count);
            Journals.SetNum(R.Count);
            for (int32 J=0;J<R.Count;++J)
            {
                const int32 I=Reverse ? R.Count-1-J : J;
                auto& Bike=Sims[I];
                Bikes.Add(&Bike);
                Bike.SetIdentity({101u+I,201u+I,1u+I,1});
                Bike.Start(0.,R.Origin(I));
                Bike.SetSpawnHeading(R.Heading(I));
                Bike.ApplyStart(ERideRig::Bike,R.Origin(I),R.Heading(I),RideUnits::FromKmh(250.),0.);
                Bike.CaptureInput=true;
                auto At=[&](int32 Step,ERideAction Action,float Value)
                {
                    const double Time=(Step-.5)*FBikeSimulation::Step;
                    Bike.Enqueue({Time,Action,Value,Time});
                };
                using E=ERideAction;
                At(1+I,E::Pedal,1);
                At(150+I,E::Jump,1);
                At(198+I,E::Jump,0);
                At(330+I,E::Steer,I%2 ? -.25f : .25f);
                At(361,E::Steer,0);
                At(601,E::Rewind,1);
                At(896,E::Rewind,0);
                At(980+I,E::PreviewHelmet,1);
                At(1081,E::Reset,1);
                At(1160+I,E::Pedal,0);
            }
        }

        bool Advance(int32 Step,FRideStreaming* Stream)
        {
            Events.Reset();
            for (int32 I=0;I<Bikes.Num();++I)
            {
                auto& Bike=*Bikes[I];
                Bike.ConsumedInputs.Reset();
                if (Stream) Journals[I].Stage(Bike);
                Bike.AdvanceTo(Step*FBikeSimulation::Step,FRideTuning{});
            }
            FBikeInteractions::Resolve(Bikes,{},&Events);
            if (!Stream) return true;
            const bool Commit=Stream->Finish();
            for (int32 I=0;I<Bikes.Num();++I) Journals[I].Finish(*Bikes[I],Commit);
            if (!Commit) Events.Reset();
            return Commit;
        }

        bool Record(int32 Step,FStreamTrace& Out,bool Reference)
        {
            const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
            if (Binding!=Scene.Generation())
            {
                if (!Snapshot.Bind(2201,Route+1,TEXT("G22-matrix"))) return false;
                Binding=Scene.Generation();
            }
            FString State,Event,Contact;
            if (!Snapshot.Sample(Bikes,State,Event,Contact,Events)) return false;
            const auto* Name=StreamRoutes[Route].Name;
            FString Row=FString::Printf(TEXT("%s,%d,%s,%s,%s\n"),Name,Step,*State,*Event,*Contact);
            if (Reference)
            {
                Out.Oracle+=Row;
                Out.Expected.Add(MoveTemp(Row));
                return true;
            }
            Out.Actual+=Row;
            for (const auto& Bike : Sims)
            {
                const auto Seat=Bike.GetIdentity().Seat;
                const auto& S=Bike.GetState();
                const auto& H=S.WorldHit;
                const auto* Body=Scene.Resolve(Scene.Handle(H.Body));
                const auto* Old=Scene.Historical(H.Body);
                if (Bike.GetStepIndex()!=uint64(Step) || (H.Step==uint64(Step) && !Body)) return false;
                Out.Tracks+=FString::Printf(TEXT("%s,%d,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%d,%u,%d,%llu,%llu,%llu,%llu,%llu,%llu,%d\n"),
                    Name,Step,Seat,S.Position.X,S.Position.Y,S.Position.Z,RideUnits::ToKmh(S.Speed),S.VerticalSpeed,S.TravelYaw,
                    int32(S.bGrounded),int32(S.IsDown()),S.Life,int32(Bike.IsRewinding()),S.TakeoffStep,S.LandingStep,
                    S.CrashStep,H.Step,Body ? Body->Id : (Old ? Old->Key : uint64(0)),
                    Body ? Body->PartId : (Old ? Old->Value : uint64(0)),H.Body);
                for (const auto& E : Bike.ConsumedInputs)
                    Out.Controls+=FString::Printf(TEXT("%s,%llu,%u,%llu,%.17g,%d,%.9g\n"),
                        Name,E.ConsumedStep,Seat,E.Sequence,E.Time,int32(E.Action),double(E.Value));
            }
            const auto& Expected=Out.Expected[Route*RouteSteps+Step-1];
            if (Expected!=Row)
            {
                Snapshot.Error=TEXT("expected ")+Expected+TEXT("got ")+Row;
                return false;
            }

            if (Bikes.Num()==1 && (Step==1 || Step==895))
            {
                auto Sweep=[](const RideQuery::FQuery& Q)
                {
                    return Q.Sweep({0.,0.,450.},{0.,0.,50.},{1100.,0.,0.},10.,RideQuery::EUse::All);
                };
                auto Q=RideQuery::FQuery::Current();
                const auto Live=Sweep(Q);
                Q.Exhaustive=Q.Offline=true;
                const auto Whole=Sweep(Q);
                if (Live.Status!=RideQuery::EStatus::Ready || Whole.Status!=Live.Status ||
                    Live.Hits.Num()!=4 || Whole.Hits.Num()!=4) return false;
                for (int32 I=0;I<4;++I)
                {
                    const auto& A=Live.Hits[I];
                    const auto& B=Whole.Hits[I];
                    if (A.Id!=B.Id || A.Part!=B.Part || A.Face!=B.Face || A.Layer!=B.Layer || A.Material!=B.Material ||
                        A.Uses!=B.Uses || A.Time!=B.Time || A.Point!=B.Point || A.Normal!=B.Normal) return false;
                    UE_LOG(LogTemp,Display,TEXT("MatrixBridge step=%d index=%d id=%llu part=%llu time=%.17g"),
                        Step,I,A.Id,A.Part,A.Time);
                }
            }

            // Reload from a real snapshot after crossing out of the starting
            // region, then consume the remaining inputs and rewind the ring.
            if (Step==570 && Bikes.Num()<=2)
            {
                TArray<uint8> Bytes,Again;
                if (!Snapshot.Capture(Bikes,Clock,Bytes) ||
                    !FFileHelper::SaveArrayToFile(Bytes,*(RidgeTestOutput::Directory()/FString::Printf(TEXT("matrix-%s.pb"),Name))) ||
                    !Snapshot.Restore(Bikes,Clock,FPlatformTime::Seconds()-Start,Bytes) ||
                    !Snapshot.Capture(Bikes,Clock,Again) || Again!=Bytes) return false;
            }
            return true;
        }

        bool Resume(FStreamTrace& Out)
        {
            const double Now=FPlatformTime::Seconds()-Start;
            Clock.Resume(Now);
            const int64 Debt=int64(Clock.BeginFrame(Now))-int64(Clock.StepIndex());
            Out.Waits+=FString::Printf(TEXT("%s,%llu,%s,%.9f,%.9f,%.9f,%lld\n"),
                StreamRoutes[Route].Name,Clock.StepIndex(),Reason,WaitAt,Now,Now-WaitAt,Debt);
            Reason=nullptr;
            return Debt<=0;
        }
    };
}

IMPLEMENT_COMPLEX_AUTOMATION_TEST(FStreamMatrix,"RidgeStreaming.Matrix",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

void FStreamMatrix::GetTests(TArray<FString>& Names,TArray<FString>& Commands) const
{
    for (const TCHAR* Name : {TEXT("Forward"),TEXT("Reverse")})
    {
        Names.Add(Name);
        Commands.Add(Name);
    }
}

bool FStreamMatrix::RunTest(const FString& Case)
{
    auto* Mode=GEngine->GameViewport->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    const auto& World=FRideWorld::Get();
    if (!Mode || !Mode->Streaming || !World.Partition || Mode->Riders.Num()!=2) return false;
    const auto Trace=MakeShared<FStreamTrace>();
    const bool Reverse=Case==TEXT("Reverse");
    {
        WorldMessages::FAssembly All;
        All.Boxes.Emplace(FVector(-4000000.),FVector(4000000.));
        FString Error;
        if (!All.Load(*World.Partition,World.Contacts,Error) || All.Scene.Bodies.Num()!=2363)
        {
            AddError(TEXT("Expected complete G19 fixture ")+Error);
            return false;
        }
        TGuardValue<const FContactScene*> UseWhole(FContactScene::Probe,&All.Scene);
        FStreamRun Oracle;
        for (int32 I=0;I<UE_ARRAY_COUNT(StreamRoutes);++I)
        {
            Oracle.Route=I;
            Oracle.StartBikes(false);
            for (int32 Step=1;Step<=RouteSteps;++Step)
            {
                Oracle.Advance(Step,nullptr);
                if (!Oracle.Record(Step,*Trace,true))
                {
                    AddError(FString::Printf(TEXT("Whole route=%s step=%d %s"),StreamRoutes[I].Name,Step,*Oracle.Snapshot.Error));
                    return false;
                }
            }
        }
        RideSurface::ResetSupportCursor();
        if (!Trace->Save(TEXT("matrix-reference.csv"),Trace->Oracle)) return false;
    }

    // Temporarily lend the live streaming service to a controlled roster.
    // No actor inputs, game clocks or traces are mixed into its simulation.
    Mode->SetActorTickEnabled(false);
    for (auto& Rider : Mode->Riders) Rider->SetActorTickEnabled(false);
    Mode->Streaming.Reset();
    const auto Run=MakeShared<FStreamRun>();
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        auto& R=*Run;
        const auto* Name=StreamRoutes[R.Route].Name;
        auto End=[&](const TCHAR* Error)
        {
            if (Error) AddError(FString::Printf(TEXT("Matrix %s step=%llu %s %s"),Name,R.Clock.StepIndex(),Error,*R.Snapshot.Error));
            TestTrue(TEXT("Save raw matrix"),Trace->Flush());
            Mode->BeginRidePrototype();
            Mode->SetActorTickEnabled(true);
            return true;
        };
        if (!Mode->Streaming)
        {
            Mode->Streaming=MakeShared<FRideStreaming>(*Mode->GetWorld(),Mode->BlockMaterial);
            Mode->Streaming->ReverseCompletion(Reverse);
            R.Prepare();
        }
        auto& Stream=*Mode->Streaming;
        Stream.Pump(R.Bikes);
        const double Wall=FPlatformTime::Seconds()-R.Start;
        const auto P=Stream.Inspect();
        const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
        const bool Deck=Scene.Bodies.ContainsByPredicate([&](const FContactBody& B)
        {
            const auto* Part=Scene.PartNames.Find(B.PartId);
            return Part && *Part==TEXT("Deck");
        });
        const auto Memory=FPlatformMemory::GetStats();
        uint64 Budget;
        Trace->Resources+=FString::Printf(TEXT("%s,%llu,%.9f,%llu,%llu,%d,%d,%d,%d,%d,%d,%llu,%llu,%llu,%d,%d\n"),
            Name,uint64(GFrameCounter),Wall,P.Safe,P.Ticket,P.Labels,P.Bodies,P.Visible,P.Pending,P.Rollbacks,int32(P.Waiting),
            uint64(Memory.UsedPhysical),uint64(Memory.PeakUsedPhysical),RideVideoMemory(Budget),int32(Deck),int32(R.Leaving));
        if (Wall>40. || P.Safe!=R.Clock.StepIndex()) return End(TEXT("timeout or inconsistent step"));
        if (R.Leaving)
        {
            if (!P.Idle) return false;
            if (P.Bodies || P.Labels || P.Visible || P.Pending || Scene.Published ||
                FRideWorld::Get().Contacts.Published) return End(TEXT("retained world"));
            if (Reverse && !P.Rollbacks) return End(TEXT("late miss not exercised"));
            UE_LOG(LogTemp,Display,TEXT("StreamMatrix route=%s seats=%d reverse=%d steps=%llu elapsed=%.6f rollbacks=%d empty=1"),
                Name,StreamRoutes[R.Route].Count,int32(Reverse),P.Safe,Wall,P.Rollbacks);
            Mode->Streaming.Reset();
            if (++R.Route==UE_ARRAY_COUNT(StreamRoutes)) return End(nullptr);
            return false;
        }
        if (R.Bikes.IsEmpty())
        {
            if (!Stream.Prime(R.Spawn,R.Velocity)) return false;
            R.StartBikes(Reverse);
            if (!R.Resume(*Trace)) return End(TEXT("startup debt"));
            return false;
        }
        const uint64 Target=FMath::Min<uint64>(RouteSteps,R.Clock.BeginFrame(Wall));
        while (R.Clock.StepIndex()<Target)
        {
            const int32 Step=int32(R.Clock.StepIndex()+1);
            if (Reverse && Step==361 && !R.Injected)
            {
                const FVector Far(3980000.125,-3610000.25,240.);
                Stream.InjectMiss(FBox(Far,Far).ExpandBy(200.));
                Stream.DelayCompletion(12);
                R.Injected=true;
            }
            const bool Ready=Stream.Begin(R.Bikes,R.Clock.StepIndex());
            if (Ready && Step==350)
            {
                auto Q=RideQuery::FQuery::Current();
                Q.Speculative=true;
                const auto Read=Q.Support(FVector(3980000.125,-3610000.25,240.));
                if (Read.Status!=RideQuery::EStatus::Missing || !Read.Hits.IsEmpty()) return End(TEXT("speculative hit"));
            }
            if (!Ready || !R.Advance(Step,&Stream))
            {
                if (Ready && Step==350) return End(TEXT("speculation invalidated a step"));
                if (!R.Clock.Blocked())
                {
                    R.WaitAt=Wall;
                    R.Reason=Ready ? TEXT("rollback") : TEXT("preflight");
                    R.Clock.Block(Wall);
                }
                return false;
            }
            R.Clock.AdvanceStep();
            if (R.Clock.Blocked() && !R.Resume(*Trace)) return End(TEXT("wait debt"));
            if (!R.Record(Step,*Trace,false)) return End(TEXT("mismatch or restore failure"));
            if (Step==570 && R.Bikes.Num()<=2) break; // New snapshot clock anchor.
        }
        if (R.Clock.StepIndex()==RouteSteps)
        {
            R.Bikes.Reset();
            R.Sims.Reset();
            R.Leaving=true;
            if (Stream.Begin(R.Bikes,RouteSteps)) return End(TEXT("accepted empty roster"));
        }
        return false;
    })));
    return true;
}
#endif
