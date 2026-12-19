#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideClock.h"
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
    return true;
}
#endif
