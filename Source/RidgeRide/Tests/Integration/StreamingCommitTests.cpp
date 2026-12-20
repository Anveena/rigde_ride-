#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideSnapshot.h"
#include "Misc/AutomationTest.h"
#include "World/Terrain/RideSurface.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStreamingCommitTest,"RidgeStreaming.Commit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStreamingCommitTest::RunTest(const FString&)
{
    using E=ERideAction;
    constexpr double Dt=FBikeSimulation::Step;
    FRideSnapshot Snapshot;
    if (!Snapshot.Bind(2101,2102,TEXT("step-journal")))
    {
        AddError(Snapshot.Error);
        return false;
    }
    FRideClock Clock(Dt);
    Clock.Start(0.);
    Clock.Block(0.,true);
    TestEqual(TEXT("Spawn barrier"),Clock.InputTime(90.),0.);
    Clock.Resume(91.);
    TestEqual(TEXT("No startup debt"),Clock.BeginFrame(91.),uint64(0));

    FBikeSimulation Stream,Continuous;
    for (auto* Bike : {&Stream,&Continuous})
    {
        Bike->SetIdentity({101,201,1,1});
        Bike->Start(0.,RideSurface::Start(0.));
        Bike->CaptureInput=true;
        Bike->ConsumedInputs.Reserve(16);
    }
    TArray<FBikeSimulation*> Riders{&Stream},Control{&Continuous};
    FBikeSimulation::FStepJournal Journal;
    FRideTuning Tuning;
    TArray<FRideInteraction> Events,Reference;
    double Wall=91.;
    int32 Rejected=0,Consumed=0;
    for (uint64 Step=1;Step<=1000;++Step)
    {
        Stream.ConsumedInputs.Reset();
        Continuous.ConsumedInputs.Reset();
        Events.Reset();
        Reference.Reset();
        Wall+=Dt;
        const double Due=Step*Dt;
        const bool Wait=Step==2 || Step==120 || Step==970 || Step==975 || Step==981;
        if (Wait)
        {
            // A press reached the viewport in the frame that stalled but
            // its original logical timestamp was later than the due step.
            Wall+=.1;
            Stream.Enqueue({Clock.InputTime(Wall),E::Pedal,1.f,Wall});
            Continuous.Enqueue({Due,E::Pedal,1.f,Wall});
            Clock.Block(Wall);
            Stream.FreezeLiveInputs(Wall);
            auto During=[&](E Action,float Value)
            {
                Wall+=.25;
                Stream.Enqueue({Clock.InputTime(Wall),Action,Value,Wall});
                Continuous.Enqueue({Due,Action,Value,Wall});
            };
            During(E::Pedal,0.f);
            During(E::Clear,0.f);
            if (Step==975) During(E::Rewind,1.f);
            if (Step==981) During(E::Reset,1.f);
            if (Step>=975 && !TestTrue(TEXT("Pending destination preflight"),Stream.PendingDestination().IsSet())) return false;
            Wall+=3.;
            TestEqual(TEXT("Only blocked step due"),Clock.BeginFrame(Wall),Step);
            TestEqual(TEXT("No step published"),Clock.StepIndex(),Step-1);
            TestEqual(TEXT("View frozen"),Clock.Blend(),1.);
            TArray<uint8> Before;
            if (!Snapshot.Capture(Riders,Clock,Before)) { AddError(Snapshot.Error); return false; }
            for (int32 Attempt=0;Attempt<3;++Attempt)
            {
                Journal.Stage(Stream);
                Stream.AdvanceTo(Due,Tuning);
                FBikeInteractions::Resolve(Riders,{},&Events);
                // Inject a missing destination after interaction resolution.
                Journal.Finish(Stream,false);
                Events.Reset();
                TArray<uint8> After;
                if (!Snapshot.Capture(Riders,Clock,After) || Before!=After || !Stream.ConsumedInputs.IsEmpty())
                {
                    AddError(FString::Printf(TEXT("Rollback step=%llu attempt=%d %s"),Step,Attempt,*Snapshot.Error));
                    return false;
                }
                ++Rejected;
            }
        }
        Journal.Stage(Stream);
        Stream.AdvanceTo(Due,Tuning);
        FBikeInteractions::Resolve(Riders,{},&Events);
        Journal.Finish(Stream,true);
        if (Wait) Clock.Resume(Wall);
        Clock.AdvanceStep();
        Continuous.AdvanceTo(Due,Tuning);
        FBikeInteractions::Resolve(Control,{},&Reference);
        FString A,B,C,D,F,G;
        if (!Snapshot.Sample(Riders,A,B,C,Events) || !Snapshot.Sample(Control,D,F,G,Reference) ||
            A!=D || B!=F || C!=G)
        {
            AddError(FString::Printf(TEXT("Continuous mismatch step=%llu %s"),Step,*Snapshot.Error));
            return false;
        }
        if (Wait)
        {
            TestEqual(TEXT("No stall catch-up"),Clock.BeginFrame(Wall+.001),Step);
            TestEqual(TEXT("Delayed device timestamp"),Clock.InputTime(Wall-3.),Due);
            for (const auto& Input : Stream.ConsumedInputs)
            {
                ++Consumed;
                TestTrue(TEXT("Resume step and acquisition order"),Input.Time==Due &&
                    Input.ConsumedStep==Step && Input.Sequence==uint64(Consumed));
                UE_LOG(LogTemp,Display,TEXT("RidgeStreamingWait step=%llu seq=%llu capture=%.17g logical=%.17g action=%d value=%.1f"),
                    Step,Input.Sequence,Input.Capture,Input.Time,int32(Input.Action),double(Input.Value));
            }
        }
    }
    TestEqual(TEXT("Rejected tentative steps"),Rejected,15);
    TestEqual(TEXT("Exactly once across waits"),Consumed,17);
    TestTrue(TEXT("No pending input"),Stream.InputCursor().Pending.IsEmpty());
    UE_LOG(LogTemp,Display,TEXT("RidgeStreamingCommit compared=1000 waits=5 rejected=%d consumed=%d"),Rejected,Consumed);
    return true;
}
#endif
