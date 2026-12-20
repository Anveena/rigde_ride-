#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideClock.h"
#include "Debug/RideInputStream.h"
#include "Player/Input/RideSeats.h"
#include "Tests/RidgeTestOutput.h"
#include "Misc/FileHelper.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideClockTest, "RidgeRide.Bike.FixedStepClock",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideClockTest::RunTest(const FString&)
{
    FRideClock Clock(FBikeSimulation::Step);
    auto Advance = [&](double Now)
    {
        const uint64 End = Clock.BeginFrame(Now);
        while (Clock.StepIndex() < End) Clock.AdvanceStep();
        return Clock.StepIndex();
    };

    Clock.Start(100.);
    TestEqual(TEXT("Half second at 120 Hz"), Advance(100.5), uint64(60));
    Clock.TogglePause(100.5);
    TestEqual(TEXT("Paused inputs use frozen time"), Clock.InputTime(110.), 100.5);
    TestEqual(TEXT("Pause does not advance"), Advance(110.), uint64(60));
    TestEqual(TEXT("Present last state while paused"), Clock.Blend(), 1.);
    Clock.SingleStep(110.);
    TestEqual(TEXT("One manual step"), Advance(111.), uint64(61));
    TestEqual(TEXT("Still paused after step"), Advance(112.), uint64(61));
    Clock.TogglePause(112.);
    Clock.ToggleSlowMotion(112.);
    TestEqual(TEXT("One second at quarter speed"), Advance(113.), uint64(91));
    const double SlowTime = Clock.InputTime(113.);
    Clock.ToggleSlowMotion(113.);
    TestEqual(TEXT("Resuming preserves input time"), Clock.InputTime(113.), SlowTime);
    TestEqual(TEXT("Normal speed restored"), Advance(113.5), uint64(151));

    Clock.Start(200.);
    TestEqual(TEXT("Restart clears interpolation"), Clock.Blend(), 0.);
    TestEqual(TEXT("Stall capped to 120 steps per frame"), Advance(202.), uint64(120));
    TestEqual(TEXT("Backlog survives frame boundary"), Advance(202.), uint64(240));
    Clock.Start(0.);
    TestTrue(TEXT("Zero-based ride started"),Clock.Running());
    TestEqual(TEXT("Arrive at streaming boundary"),Advance(.25),uint64(30));
    Clock.TogglePause(.25);
    TestEqual(TEXT("Wait freezes mapping"),Clock.InputTime(50.),.25);
    FBikeSimulation Waiting;
    Waiting.Start(0.,FVector::ZeroVector);
    Waiting.CaptureInput=true;
    Waiting.AdvanceTo(.25,FRideTuning{});
    Waiting.Enqueue({Clock.InputTime(10.),ERideAction::Pedal,1.f,10.});
    Waiting.Enqueue({Clock.InputTime(20.),ERideAction::Pedal,0.f,20.});
    Waiting.Enqueue({Clock.InputTime(40.),ERideAction::Clear,0.f,40.});
    Clock.TogglePause(50.);
    Waiting.AdvanceTo(Clock.InputTime(50.),FRideTuning{});
    TestTrue(TEXT("No consumption during wait"),Waiting.ConsumedInputs.IsEmpty());
    Waiting.AdvanceTo(Clock.InputTime(50.125),FRideTuning{});
    TestTrue(TEXT("Resume consumes once in acquisition order"),Waiting.ConsumedInputs.Num()==3 &&
        Waiting.ConsumedInputs[0].ConsumedStep==31 && Waiting.ConsumedInputs[1].ConsumedStep==31 &&
        Waiting.ConsumedInputs[2].ConsumedStep==31 && Waiting.ConsumedInputs[0].Capture==10. &&
        Waiting.ConsumedInputs[1].Capture==20. && Waiting.ConsumedInputs[2].Capture==40. &&
        Waiting.ConsumedInputs[2].Time==.25 && Waiting.InputCursor().Pending.IsEmpty());
    TestEqual(TEXT("No catch-up during wait"),Advance(50.),uint64(30));
    TestEqual(TEXT("Mapping resumes from last commit"),Clock.InputTime(50.125),.375);
    TestEqual(TEXT("Resume after wait"),Advance(50.125),uint64(45));

    FRideSeats Seats;
    const uint64 Ticks=uint64(FMath::RoundToInt64(.001/FPlatformTime::GetSecondsPerCycle64()));
    const double Relative=FPlatformTime::ToSeconds64(Ticks);
    for (uint64 Epoch : {8192ull,16384ull,32768ull,90000ull,524288ull})
    {
        const uint64 Base=Epoch*1000*Ticks;
        Seats.BeginRide(Base);
        TestTrue(TEXT("Tick delta independent of uptime"),Seats.Elapsed(Base+Ticks)==Relative);
    }

    FBikeSimulation A,B;
    const FRideTuning Tuning;
    for (auto* Bike : {&A,&B})
    {
        Bike->Start(0.,FVector::ZeroVector);
        Bike->CaptureInput=true;
        Bike->Enqueue({.001,ERideAction::Pedal,1.f,.001});
        Bike->AdvanceTo(Bike->Step,Tuning);
        Bike->ConsumedInputs.Reset();
    }
    A.Enqueue({.025,ERideAction::Steer,.375f,.025});
    A.Enqueue({.010,ERideAction::Jump,1.f,.010});
    const auto Before=A.InputCursor();
    B.RestoreInput(Before);
    const auto After=B.InputCursor();
    FString Rows=TEXT("stage,next,sequence,capture,time,action,value,step\n");
    auto Dump=[&](const TCHAR* Stage,const FBikeSimulation::FInputCursor& Cursor)
    {
        for (const auto& E : Cursor.Pending)
            Rows+=FString::Printf(TEXT("%s,%llu,%llu,%.17g,%.17g,%d,%.17g,%llu\n"),Stage,Cursor.NextSequence,
                E.Sequence,E.Capture,E.Time,int32(E.Action),double(E.Value),E.ConsumedStep);
    };
    Dump(TEXT("before"),Before);
    Dump(TEXT("restored"),After);
    TestTrue(TEXT("Queue and sequence restored"),After.Pending.Num()==2 && After.NextSequence==4 &&
        After.Pending[0].Sequence==3 && After.Pending[1].Sequence==2);
    for (auto* Bike : {&A,&B})
    {
        Bike->Enqueue({.016,ERideAction::Jump,0.f,.016});
        Bike->AdvanceTo(3*Bike->Step,Tuning);
        TestTrue(TEXT("Consumption order across steps"),Bike->ConsumedInputs.Num()==3 &&
            Bike->ConsumedInputs[0].Sequence==3 && Bike->ConsumedInputs[1].Sequence==4 &&
            Bike->ConsumedInputs[1].ConsumedStep==2 && Bike->ConsumedInputs[2].ConsumedStep==3 &&
            Bike->ConsumedInputs[2].Sequence==2 && Bike->InputCursor().NextSequence==5);
    }
    TestTrue(TEXT("Restored input result"),A.GetState().Position==B.GetState().Position &&
        A.GetState().VerticalSpeed==B.GetState().VerticalSpeed);
    UE_LOG(LogTemp,Display,TEXT("RidgeCursor %s"),*Rows);
    if (FPlatformProperties::RequiresCookedData())
    {
        const FString Session=FGuid::NewGuid().ToString(EGuidFormats::Digits);
        const FString Path=RidgeTestOutput::Directory()/(Session+TEXT(".pb"));
        FRideInputStream Writer;
        if (!TestTrue(TEXT("Create stream"),Writer.Open(Path,1,Session,A))) return false;
        TestTrue(TEXT("Write consumed inputs"),Writer.Append(A.ConsumedInputs) && Writer.Flush(false));
        TestFalse(TEXT("Missing final count"),FRideInputStream::Load(Path,1,B));
        TestTrue(TEXT("Close and reload"),Writer.Flush(true) && FRideInputStream::Load(Path,1,B));
        const auto RoundTrip=B.InputCursor();
        TestTrue(TEXT("Binary64 time and consumption fence"),RoundTrip.Replay && RoundTrip.Pending.Num()==3 &&
            RoundTrip.Pending[0].Time==.010 && RoundTrip.Pending[1].Time==.016 && RoundTrip.Pending[2].Value==.375f &&
            RoundTrip.Pending[0].ConsumedStep==2 && RoundTrip.Pending[2].ConsumedStep==3);
        FRideInputStream Conflict;
        TestFalse(TEXT("Refuse overwrite"),Conflict.Open(Path,1,Session,A));
        TestTrue(TEXT("Original recording intact"),FRideInputStream::Load(Path,1,B));
        TestTrue(TEXT("Open capacity control"),Conflict.Open(Path+TEXT(".burst"),1,Session,A));
        TArray<FRideInputEvent> Burst;
        Burst.Init(A.ConsumedInputs[0],FRideInputStream::Capacity+1);
        TestFalse(TEXT("Explicit overflow"),Conflict.Append(Burst));
        TestTrue(TEXT("Overflow rejected entire batch"),Conflict.Flush(true) &&
            FRideInputStream::Load(Path+TEXT(".burst"),1,B) && B.InputCursor().Pending.IsEmpty());
    }
    return true;
}
#endif
