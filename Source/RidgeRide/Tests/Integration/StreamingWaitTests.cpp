#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/RideSnapshot.h"
#include "Framework/RideStreaming.h"
#include "Framework/RidgeGameMode.h"
#include "HAL/FileManager.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Terrain/WorldDefinition.h"

namespace StreamWait
{
    using E=ERideAction;
    constexpr double Dt=FBikeSimulation::Step;
    constexpr uint64 Last=1080;
    constexpr uint64 BlockAt[]={2,32,120,963,975,981};
    constexpr double Delay[]={.004,.5,1.5};
    constexpr auto Encoding=FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM;

    struct FPair
    {
        FBikeSimulation Sim[2];
        TArray<FBikeSimulation*> Bikes;
        TArray<FRideInteraction> Events;
        FRideClock Clock{Dt};

        explicit FPair(bool Reverse=false)
        {
            Clock.Start(0.);
            for (int32 I=0;I<2;++I)
            {
                Sim[I].SetIdentity({uint64(101+I),uint64(201+I),uint32(I+1),1});
                Sim[I].Start(0.,FVector(0.,I ? 180. : -180.,0.));
                Sim[I].CaptureInput=true;
                Bikes.Add(&Sim[Reverse ? 1-I : I]);
            }
        }

        void Advance()
        {
            Events.Reset();
            for (auto* Bike : Bikes)
            {
                Bike->ConsumedInputs.Reset();
                Bike->AdvanceTo(Clock.NextStepTime(),FRideTuning{});
            }
            FBikeInteractions::Resolve(Bikes,{},&Events);
        }

        bool Row(FRideSnapshot& Snapshot,FString& Rows,FString& Inputs)
        {
            FString State,Event,Contact;
            if (!Snapshot.Sample(Bikes,State,Event,Contact,Events)) return false;
            const uint64 Step=Clock.StepIndex();
            Rows+=FString::Printf(TEXT("%llu,%s,%s,%s,%d\n"),Step,*State,*Event,*Contact,Events.Num());
            for (const auto& Bike : Sim)
            {
                if (!Bike.InputCursor().Pending.IsEmpty()) return false;
                for (const auto& Input : Bike.ConsumedInputs)
                {
                    if (Input.Time!=Step*Dt || Input.ConsumedStep!=Step) return false;
                    Inputs+=FString::Printf(TEXT("%llu,%u,%llu,%.17g,%.17g,%d,%.1f\n"),Step,Bike.GetIdentity().Seat,
                        Input.Sequence,Input.Capture,Input.Time,int32(Input.Action),double(Input.Value));
                }
            }
            return true;
        }
    };

    // All durations here are injected into the production clock. Live measures
    // the real async barrier separately, without a fixed wall-time assumption.
    bool Run(FAutomationTestBase& Test,bool Restore)
    {
        const FString Root=FPaths::ProjectSavedDir()/TEXT("Reports/Tests/StreamWait");
        if (!IFileManager::Get().MakeDirectory(*Root,true)) return false;
        FRideSnapshot Snapshot;
        if (!Snapshot.Bind(22001,22002,TEXT("split-wait"))) { Test.AddError(Snapshot.Error); return false; }
        const auto Error=[&](uint64 Step,const TCHAR* Field)
        {
            Test.AddError(FString::Printf(TEXT("DualWait step=%llu field=%s %s"),Step,Field,*Snapshot.Error));
            return false;
        };
        FPair Ref,Trial(Restore);
        FBikeSimulation::FStepJournal Journals[2];
        FString Rows=TEXT("step,state,events,contacts,interactions\n");
        FString Inputs=TEXT("step,seat,sequence,capture,logical,action,value\n");
        FString Waits=TEXT("step,begin,end,logical,rejected,snapshot_bytes,backlog\n");
        FString ExpectedRows=Rows,ExpectedInputs=Inputs;
        auto& Clock=Trial.Clock;
        int32 Index=0;
        double Wall=0.;
        for (uint64 Step=1;Step<=Last;++Step)
        {
            const double Due=Dt*Step;
            Wall+=Dt;
            const bool Wait=Index<int32(UE_ARRAY_COUNT(BlockAt)) && BlockAt[Index]==Step;
            const FString File=Root/FString::Printf(TEXT("safe-%llu.pb"),Step-1);
            if (Restore && Wait)
            {
                // Every wait is a separate checkpoint with both seats' edges
                // still pending. Restore at unrelated wall times in reverse order.
                TArray<uint8> Data,Again;
                Wall=800.+Index*300.;
                if (!FFileHelper::LoadFileToArray(Data,*File) || !Snapshot.Restore(Trial.Bikes,Clock,Wall,Data) ||
                    Clock.StepIndex()!=Step-1 || Clock.Blocked() || Clock.InputTime(Wall)!=(Step-1)*Dt ||
                    Clock.BeginFrame(Wall+.001)!=Step-1 || Clock.BeginFrame(Wall+.009)!=Step ||
                    !Snapshot.Capture(Trial.Bikes,Clock,Again) || Data!=Again) return Error(Step,TEXT("restore"));
                Wall+=Dt;
            }
            if (!Restore && Wait)
            {
                Wall+=.05; // already-due step detected in a late viewport frame
                const double Begin=Wall,Duration=Delay[Index%3];
                auto Edge=[&](int32 Seat,E Action,float Value,double Time)
                {
                    Trial.Sim[Seat].Enqueue({Clock.InputTime(Time),Action,Value,Time});
                    Ref.Sim[Seat].Enqueue({Due,Action,Value,Time});
                };
                for (int32 I=0;I<2;++I) Edge(I,E::Pedal,1.f,Begin);
                Clock.Block(Begin);
                for (int32 I=0;I<2;++I)
                {
                    Trial.Sim[I].FreezeLiveInputs(Begin);
                    Edge(I,E::Pedal,0.f,Begin+.25*Duration);
                    Edge(I,E::Clear,0.f,Begin+.5*Duration);
                    Edge(I,E::Brake,1.f,Begin+.6*Duration);
                    Edge(I,E::Brake,0.f,Begin+.7*Duration);
                }
                if (Step==2) Edge(0,E::Toss,1.f,Begin+.8*Duration);
                if (Step==963 || Step==975) Edge(1,E::Rewind,Step==963 ? 1.f : 0.f,Begin+.8*Duration);
                if (Step==981) Edge(0,E::Reset,1.f,Begin+.8*Duration);
                Wall+=Duration;
                Clock.Block(Wall); // repeated blockage cannot move the frozen boundary
                if (Clock.BeginFrame(Wall)!=Step || Clock.Blend()!=1. || Clock.InputTime(Wall)!=Due ||
                    Clock.StepIndex()!=Step-1) return Error(Step,TEXT("blocked"));
                for (auto* Bike : Trial.Bikes) Bike->ConsumedInputs.Reset();
                TArray<uint8> Before;
                if (!Snapshot.Capture(Trial.Bikes,Clock,Before)) return Error(Step,TEXT("capture"));
                for (int32 Attempt=0;Attempt<3;++Attempt)
                {
                    for (int32 I=0;I<2;++I) Journals[I].Stage(Trial.Sim[I]);
                    Trial.Advance();
                    if ((Step==2 || Step==32) && Trial.Events.Num()!=1) return Error(Step,TEXT("tentative event"));
                    for (int32 I=0;I<2;++I) Journals[I].Finish(Trial.Sim[I],false);
                    Trial.Events.Reset();
                    TArray<uint8> Again;
                    if (!Snapshot.Capture(Trial.Bikes,Clock,Again) || Before!=Again ||
                        !Trial.Sim[0].ConsumedInputs.IsEmpty() || !Trial.Sim[1].ConsumedInputs.IsEmpty() ||
                        Clock.StepIndex()!=Step-1 || !Clock.Blocked()) return Error(Step,TEXT("rollback"));
                }
                if (!FFileHelper::SaveArrayToFile(Before,*File)) return Error(Step,TEXT("save"));
                Clock.Resume(Wall);
                const uint64 Target=Clock.BeginFrame(Wall+.001);
                if (Target!=Step || Clock.InputTime(Begin+.5*Duration)!=Due) return Error(Step,TEXT("resume"));
                Waits+=FString::Printf(TEXT("%llu,%.17g,%.17g,%.17g,3,%d,%llu\n"),Step,Begin,Wall,Due,Before.Num(),Target-Step);
            }
            if (Wait) ++Index;
            for (int32 I=0;I<2;++I) Journals[I].Stage(Trial.Sim[I]);
            Trial.Advance();
            for (int32 I=0;I<2;++I) Journals[I].Finish(Trial.Sim[I],true);
            Clock.AdvanceStep();
            if (!Trial.Row(Snapshot,Rows,Inputs)) return Error(Step,TEXT("sample"));
            if (!Restore)
            {
                Ref.Advance();
                Ref.Clock.AdvanceStep();
                if (!Ref.Row(Snapshot,ExpectedRows,ExpectedInputs) || Rows!=ExpectedRows || Inputs!=ExpectedInputs)
                    return Error(Step,TEXT("continuous"));
            }
        }
        auto Save=[&](const TCHAR* Name,const FString& Data)
        {
            return FFileHelper::SaveStringToFile(Data,*(Root/Name),Encoding);
        };
        if (!Save(Restore ? TEXT("replay.csv") : TEXT("actual.csv"),Rows) ||
            !Save(Restore ? TEXT("restored_inputs.csv") : TEXT("inputs.csv"),Inputs)) return false;
        if (!Restore && (!Save(TEXT("reference.csv"),ExpectedRows) || !Save(TEXT("waits.csv"),Waits))) return false;
        UE_LOG(LogTemp,Display,TEXT("StreamDualWait restore=%d steps=%llu checkpoints=%d"),int32(Restore),Last,Index);
        return Index==int32(UE_ARRAY_COUNT(BlockAt));
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamDualCapture,"RidgeStreaming.DualCapture",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FStreamDualCapture::RunTest(const FString&) { return StreamWait::Run(*this,false); }

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamDualRestore,"RidgeStreaming.DualRestore",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FStreamDualRestore::RunTest(const FString&) { return StreamWait::Run(*this,true); }

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamDualLive,"RidgeStreaming.DualLive",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamDualLive::RunTest(const FString&)
{
    auto* Mode=GEngine->GameViewport->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!Mode || !Mode->Streaming || Mode->Riders.Num()!=2) return false;
    const auto Stream=Mode->Streaming;
    using Kind=FRideStreaming::ESource;
    struct FTrial
    {
        int32 Case=0,Phase=0,Discarded=0,Rollbacks=0;
        uint64 Last=0;
        double Start=FPlatformTime::Seconds(),Blocked=0.;
        FRideSnapshot Snapshot;
        TArray<uint8> Before;
        TSharedPtr<const FContactScene> Old;
        TArray<FBikeSimulation> Ref;
        TArray<FBikeSimulation*> Bikes;
        FRideClock Clock{FBikeSimulation::Step};
    };
    const auto T=MakeShared<FTrial>();
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        const auto P=Stream->Inspect();
        const auto Fail=[&](const TCHAR* Why)
        {
            Stream->DelayCompletion(0);
            AddError(FString::Printf(TEXT("StreamDualLive case=%d phase=%d safe=%llu %s %s"),
                T->Case,T->Phase,P.Safe,Why,*T->Snapshot.Error));
            return true;
        };
        auto& Clock=Mode->Clock;
        const double Now=FPlatformTime::Seconds();
        if (Now-T->Start>45. || P.Safe!=Clock.StepIndex() || P.Pending>1) return Fail(TEXT("clock or timeout"));
        if (!P.Safe) return false;
        TArray<FBikeSimulation*> Bikes;
        for (const auto& Rider : Mode->Riders)
        {
            if (!Rider.IsValid() || Rider->GetSimulation().GetStepIndex()!=P.Safe) return Fail(TEXT("seat step"));
            Bikes.Add(&Rider->GetSimulation());
        }
        if (Bikes.Num()!=2) return Fail(TEXT("seat count"));
        const bool Both=T->Case>=3;
        const double Delay=StreamWait::Delay[T->Case%3];
        auto Wall=[&](){return FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-Mode->RideStartCycles);};
        auto Area=[&](int32 Side,bool Replaced=false)
        {
            // Distinct populated cells from the G19 remote 64 x 32 brush grid.
            const int32 Column=Both ? 2*(T->Case-3)+int32(Side>0) : T->Case;
            const FVector Center(3980500.125+Column*3000.,-3610000.25+(Both ? (Replaced ? 9500. : 2500.) : 5500.),240.);
            return FBox(Center,Center).ExpandBy(200.);
        };
        auto Request=[&](bool Replaced)
        {
            for (int32 I=0;I<2;++I)
            {
                const int32 Seat=Replaced ? 2-I : I+1;
                const auto Box=Area(Seat==1 ? -1 : 1,Replaced);
                if (FRideStreaming::Covers(Box) || !Stream->Register({Kind::Return,uint64(Seat),Box,T->Last+2,true}))
                    return false;
            }
            return true;
        };
        auto Bind=[&](){return T->Snapshot.Bind(22003,22004,TEXT("split-live"));};
        if (T->Phase==0)
        {
            if (!P.Idle || P.Waiting || Clock.Blocked()) return false;
            T->Last=P.Safe;
            T->Discarded=P.Discarded;
            T->Rollbacks=P.Rollbacks;
            if (!Bind()) return Fail(TEXT("bind"));
            for (auto* Bike : Bikes) Bike->Enqueue({Clock.NextStepTime(),ERideAction::Pedal,1.f,Wall()});
            if (!T->Snapshot.Capture(Bikes,Clock,T->Before)) return Fail(TEXT("before"));
            Stream->DelayCompletion(1000000);
            if (Both)
            {
                if (!Request(false)) return Fail(TEXT("request"));
            }
            else if (T->Case==1) Stream->InjectMiss(Area(1)); // after interactions
            else Mode->InjectSecondSeatMiss=Area(1);
            ++T->Phase;
            return false;
        }
        if (T->Phase==1)
        {
            if (P.Safe!=T->Last) return Fail(TEXT("partial commit"));
            if (!P.Waiting || !Clock.Blocked()) return false;
            TArray<uint8> After;
            if (P.Rollbacks!=T->Rollbacks+int32(!Both) || Clock.BeginFrame(Wall())!=P.Safe+1 ||
                !T->Snapshot.Capture(Bikes,Clock,After) || After!=T->Before) return Fail(TEXT("rollback"));
            T->Blocked=Now;
            for (const auto& Rider : Mode->Riders)
            {
                if (!Rider->GetSimulation().ConsumedInputs.IsEmpty()) return Fail(TEXT("consumed before commit"));
                Rider->SubmitInput({Wall(),ERideAction::Pedal,0.f});
            }
            T->Old=FRideWorld::Get().Contacts.Published;
            T->Ref.SetNum(2);
            T->Bikes.Reset();
            for (int32 I=1;I>=0;--I)
            {
                T->Ref[I].SetIdentity(Bikes[I]->GetIdentity());
                T->Bikes.Add(&T->Ref[I]);
            }
            if (!T->Old || !T->Snapshot.Capture(Bikes,Clock,T->Before) ||
                !T->Snapshot.Restore(T->Bikes,T->Clock,0.,T->Before)) return Fail(TEXT("control"));
            ++T->Phase;
            return false;
        }
        if (P.Waiting)
        {
            TArray<uint8> Again;
            if (P.Safe!=T->Last || !Clock.Blocked() || Clock.InputTime(Wall())!=Clock.NextStepTime() ||
                !T->Snapshot.Capture(Bikes,Clock,Again) || Again!=T->Before) return Fail(TEXT("frozen seats"));
            if (T->Phase==2 && P.Pending)
            {
                if (Both)
                {
                    for (uint64 Seat : {1ull,2ull}) Stream->Release(Kind::Return,Seat);
                    if (!Request(true)) return Fail(TEXT("reentry"));
                }
                ++T->Phase;
                return false; // let Begin consume the replacements before completing the old read
            }
            if (T->Phase==3 && Now-T->Blocked>=Delay)
            {
                Stream->DelayCompletion(0);
                ++T->Phase;
            }
            return false;
        }
        if (T->Phase!=4 || Clock.Blocked() || P.Safe!=T->Last+1 || !FRideStreaming::Covers(Area(1,Both)) ||
            (Both && (!FRideStreaming::Covers(Area(-1,true)) || P.Discarded<=T->Discarded ||
                FRideStreaming::Covers(Area(1)) || FRideStreaming::Covers(Area(-1))))) return Fail(TEXT("barrier"));
        TArray<uint8> Actual,Expected;
        {
            // The reference must be bound to the same resident content digest.
            // Give it separate mutable slot storage, never touch the live table.
            FContactScene Control=FRideWorld::Get().Contacts.ForQuery();
            TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&Control);
            TMap<FContactScene::FObjectKey,int32> Slots;
            Control.HistoryKeys.Reset();
            for (int32 I=0;I<Control.Bodies.Num();++I)
            {
                const auto& B=Control.Bodies[I];
                Slots.Add({B.Id,B.PartId},I);
            }
            auto Loaded=[&](FBox Box)
            {
                return Control.Bodies.ContainsByPredicate([&](const auto& Body){return Body.Bounds.Intersect(Box);});
            };
            if (!Loaded(Area(1,Both)) || (Both && (!Loaded(Area(-1,true)) || Loaded(Area(1)) || Loaded(Area(-1)))))
                return Fail(TEXT("missing or cancelled body"));
            for (auto* Bike : T->Bikes)
            {
                Bike->RebindContacts(*T->Old,Control,Slots);
                Bike->AdvanceTo(T->Clock.NextStepTime(),FRideTuning{});
            }
            T->Old.Reset();
            FBikeInteractions::Resolve(T->Bikes,Mode->Nearby);
            T->Clock.AdvanceStep();
            if (!Bind() || !T->Snapshot.Capture(T->Bikes,T->Clock,Expected)) return Fail(TEXT("control step"));
        }
        RideSurface::ResetSupportCursor();
        if (!Bind() ||
            !T->Snapshot.Capture(Bikes,Clock,Actual) || Expected!=Actual ||
            !Bikes[0]->InputCursor().Pending.IsEmpty() || !Bikes[1]->InputCursor().Pending.IsEmpty())
            return Fail(TEXT("uninterrupted comparison"));
        UE_LOG(LogTemp,Display,TEXT("StreamDualLive case=%d seats=%d safe=%llu committed=%llu delay=%.3f wall=%.6f rejected=%d discarded=%d bytes=%d"),
            T->Case,Both ? 2 : 1,T->Last,P.Safe,Delay,Now-T->Blocked,P.Rollbacks-T->Rollbacks,
            P.Discarded-T->Discarded,Actual.Num());
        T->Phase=0;
        return ++T->Case==6;
    })));
    return true;
}
#endif
