#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Tests/Gameplay/StyleInputTest.h"
#include "Tests/World/RideLabFixture.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabRewindTest, "RidgeLab.Rewind",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabRewindTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    FBikeSimulation Bike;
    RideLab::FRun Run;
    RideLab::FSetup Setup;
    auto Start = [&]
    {
        Run = {};
        Bike.Start(0., FVector(Setup.StartX(), -190., 0.));
        Bike.Enqueue({0., ERideAction::Pedal, 1});
    };
    auto Ride = [&](int32 Steps, bool Rewind = false)
    {
        Bike.Enqueue({Bike.GetStepIndex() * Bike.Step, ERideAction::Rewind, Rewind ? 1.f : 0.f});
        for (int32 I = 0; I < Steps; ++I)
        {
            Bike.AdvanceTo((Bike.GetStepIndex() + 1) * Bike.Step, Setup.Tuning());
            Run.Record(Bike, Setup.Straight >= 0);
        }
    };
    Start();
    Ride(120 * 4);
    const double Peak = Run.Peak;
    Ride(120 * 6);
    const double Hundred = Run.Hundred;
    TestTrue(TEXT("Crossed 100 m"), Hundred > 0. && Run.ToSixty > 0.);
    Ride(120 * 3, true);
    TestTrue(TEXT("Rewind across 100 m and 60 km/h removes both splits and restores peak"),
        !Run.Hundred && !Run.ToSixty && Run.Peak == Peak);
    Ride(120 * 28);
    TestEqual(TEXT("Replay excludes discarded time"), Run.Hundred, Hundred);
    const double Finish = Run.Finish;
    TestTrue(TEXT("Crossed 600 m"), Finish > 0.);
    Ride(120, true);
    TestTrue(TEXT("Backing up before the finish reopens timing"), !Run.Finish);
    Ride(240);
    TestEqual(TEXT("Same finish after replay"), Run.Finish, Finish);

    Setup.Straight = INDEX_NONE;
    Setup.Jump = 0;
    Start();
    Ride(120 * 7);
    const double Air = Run.Air;
    TestTrue(TEXT("First landing recorded"), Air > 0.);
    Ride(120 * 4, true);
    TestTrue(TEXT("Holding rewind at spawn clears the discarded jump"), !Run.Air && !Run.Height && !Run.Peak);
    Ride(120 * 7);
    TestEqual(TEXT("Replayed jump duration"), Run.Air, Air);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabRewindFlightTest, "RidgeLab.FlightRewind",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabRewindFlightTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    RideLab::FSetup Setup;
    Setup.Jump = 2;
    Setup.Straight = INDEX_NONE;
    const auto Tuning = Setup.Tuning();
    FBikeSimulation Bike;
    RideLab::FRun Run;
    Bike.Start(0., FVector(Setup.StartX(), -190., 0.));
    Bike.Enqueue({0., ERideAction::Pedal, 1.f});
    auto Advance = [&](int32 Steps, bool Rewind = false)
    {
        if (Rewind != Bike.IsRewinding())
            Bike.Enqueue({Bike.GetStepIndex() * Bike.Step, ERideAction::Rewind, Rewind ? 1.f : 0.f});
        for (int32 I = 0; I < Steps; ++I)
        {
            Bike.AdvanceTo((Bike.GetStepIndex() + 1) * Bike.Step, Tuning);
            Run.Record(Bike, false);
        }
    };
    const auto& S = Bike.GetState();
    while (!S.TakeoffStep && Bike.GetStepIndex() < 720) Advance(1);
    if (!TestTrue(TEXT("Natural launch from the third ramp"), S.TakeoffStep != 0)) return false;
    StyleTest::Chord(Bike, Bike.GetStepIndex() * Bike.Step + .05, 3);
    while (!S.LandingStep && Bike.GetStepIndex() < 1200) Advance(1);
    if (!TestTrue(TEXT("Tabletop scored on landing"), S.LandingStep && !Run.Failed && S.TrickScore > 0))
        return false;
    const FRideState Landed = S;
    const RideLab::FMeasurements Result = Run;
    const int32 Flight = int32(S.LandingStep-S.TakeoffStep);
    const int32 Rate = FBikeSimulation::RewindRate;
    // Cross the landing, then return deeper into the same flight and resume mid-pose.
    for (int32 Back : {1, (Flight-40)/Rate})
    {
        Advance(Back, true);
        TestTrue(TEXT("Landing reward and measurements are withdrawn"),
            !S.bGrounded && !S.LandingStep && !Run.Air && !Run.Height && !S.TrickScore && !S.Meter);
        TestTrue(TEXT("Restore the completed or in-progress trick according to the rewind depth"),
            Back == 1 ? S.PendingScore == Landed.TrickScore : S.TrickFrames > 0 && S.TrickPose > 0.);
        Advance(Back*Rate);
        AddInfo(FString::Printf(TEXT("Replayed %d steps: flight %.3fs, height %.2fm, score %d, meter %d"),
            Back*Rate, Run.Air, Run.Height, S.TrickScore, S.Meter));
        TestTrue(TEXT("Replay lands on the original step with one reward"),
            S.LandingStep == Bike.GetStepIndex() && S.Position == Landed.Position && S.Speed == Landed.Speed &&
            S.TrickScore == Landed.TrickScore && S.Meter == Landed.Meter && S.CombatTier == Landed.CombatTier &&
            Run.Air == Result.Air && Run.Height == Result.Height && Run.ElapsedSteps == Result.ElapsedSteps);
    }
    const int32 BeforeLip = Flight/Rate + 1;
    Advance(BeforeLip, true);
    TestTrue(TEXT("Crossing the lip removes the launch and the trick"),
        S.bGrounded && !S.TakeoffStep && !S.TrickFrames && !S.PendingScore && !S.TrickScore);
    Advance(BeforeLip*Rate);
    TestTrue(TEXT("Repeating the jump without new trick input earns no points"),
        S.LandingStep == Bike.GetStepIndex() && Run.Air == Result.Air && Run.ElapsedSteps == Result.ElapsedSteps &&
        !S.TrickScore && !S.Meter && !Run.Failed);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabComboRewindTest, "RidgeLab.ComboRewind",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabComboRewindTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    RideLab::FSetup Setup;
    Setup.Jump = 2;
    Setup.Straight = INDEX_NONE;
    const auto Tuning = Setup.Tuning();
    FBikeSimulation Bike;
    RideLab::FRun Run;
    Bike.Start(0., FVector(Setup.StartX(), -190., 0.));
    Bike.SetPracticeLevel(2);
    Bike.Enqueue({0., ERideAction::Pedal, 1.f});
    const auto& S = Bike.GetState();
    auto Advance = [&](int32 Count)
    {
        for (int32 I = 0; I < Count; ++I)
        {
            Bike.AdvanceTo((Bike.GetStepIndex()+1)*Bike.Step, Tuning);
            Run.Record(Bike, false);
        }
    };
    while (!S.TakeoffStep && Bike.GetStepIndex() < 720) Advance(1);
    if (!TestTrue(TEXT("Launch for the combo"), S.TakeoffStep != 0)) return false;
    const double Start = S.TakeoffStep * Bike.Step;
    StyleTest::Chord(Bike, Start + .05, 1);
    StyleTest::Chord(Bike, Start + .50, 1);
    Advance(120);
    // Change only the third move. A late signature crashes, another repeat pays
    // half, then a different move restores full points on the surviving route.
    for (int32 Code : {31, 1, 4})
    {
        if (Code != 31)
        {
            const int32 Back = int32(Bike.GetStepIndex()-S.TakeoffStep-120)/Bike.RewindRate;
            Bike.Enqueue({Bike.GetStepIndex()*Bike.Step, ERideAction::Rewind, 1.f});
            Advance(Back);
            Bike.Enqueue({Bike.GetStepIndex()*Bike.Step, ERideAction::Rewind, 0.f});
        }
        if (!TestTrue(TEXT("Two moves pending, full meter, no earlier result"),
            !S.bGrounded && !S.CrashStep && !Run.Failed && !Run.Air && S.Meter == 300 &&
            S.PendingScore == 105 && S.ComboCount == 2 && !S.TrickScore && S.Repeats == 1)) return false;
        StyleTest::Chord(Bike, Bike.GetStepIndex()*Bike.Step + .03, uint8(Code));
        for (int32 I = 0; !S.LandingStep && I < 240; ++I) Advance(1);
        AddInfo(FString::Printf(TEXT("Third move %d: failed %d, combo %d, score %d, meter %d, air %.3fs"),
            Code, int32(Run.Failed), S.LastCombo, S.TrickScore, S.Meter, Run.Air));
        if (!TestTrue(TEXT("Landed and resolved the whole chain"), S.LandingStep && !S.PendingScore)) return false;
        if (Code == 31)
            TestTrue(TEXT("Failed signature spends the meter and loses the chain"),
                Run.Failed && S.IsDown() && !S.TrickScore && !S.Meter);
        else
            TestTrue(TEXT("Only the retained three moves score, with the correct repeat penalty"),
                !Run.Failed && !S.IsDown() && S.LastCombo == 3 && S.TrickScore == (Code == 1 ? 135 : 175));
    }
    return true;
}
#endif
