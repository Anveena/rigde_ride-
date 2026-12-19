#if WITH_DEV_AUTOMATION_TESTS
#include "Gameplay/Training/PracticeLayout.h"
#include "Player/Input/RideSeats.h"
#include "Simulation/Common/RideUnits.h"
#include "World/Terrain/RideSurface.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPracticeLayoutTest, "RidgeRide.Bike.PracticeLayouts",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FPracticeLayoutTest::RunTest(const FString& Parameters)
{
    using RidePractice::EGroup;
    using RidePractice::ELayout;
    auto CheckSequence = [&](EGroup Group, std::initializer_list<ELayout> Sequence)
    {
        ELayout Current = ELayout::Free;
        int32 Index = 0;
        for (ELayout Expected : Sequence)
        {
            Current = RidePractice::Next(Current, Group);
            const auto& Drill = RidePractice::Describe(Current);
            TestTrue(TEXT("Hotkey order"), Drill.Id == Expected && Drill.Group == Group);
            const auto Progress = RidePractice::Progress(Drill);
            TestEqual(TEXT("HUD position"), Progress.Index, ++Index);
            TestEqual(TEXT("HUD count"), Progress.Total, int32(Sequence.size()));
        }
        TestTrue(TEXT("Last station exits"), RidePractice::Next(Current, Group) == ELayout::Free);
    };
    CheckSequence(EGroup::Contact, {ELayout::StrikeRight, ELayout::StrikeLeft, ELayout::BikeContact});
    CheckSequence(EGroup::Range, {ELayout::Open, ELayout::Branch, ELayout::LongRange});
    CheckSequence(EGroup::Recovery, {ELayout::Fall, ELayout::Helmet, ELayout::Obstacle});
    CheckSequence(EGroup::Impact, {ELayout::Tap, ELayout::RearLift, ELayout::Glance, ELayout::Descent, ELayout::Climb, ELayout::HighSpeed});
    CheckSequence(EGroup::Style, {ELayout::Bike, ELayout::Board, ELayout::Skis});
    TestTrue(TEXT("Changing group starts at first station"), RidePractice::Next(ELayout::Board, EGroup::Impact) == ELayout::Tap);
    TestTrue(TEXT("Board rig"), RidePractice::Describe(ELayout::Board).Rig == ERideRig::Board);
    TestTrue(TEXT("Ski rig"), RidePractice::Describe(ELayout::Skis).Rig == ERideRig::Skis);
    const auto& Right = RidePractice::Describe(ELayout::StrikeRight);
    TestTrue(TEXT("Seats face opposite sides"), Right.StrikeRight(0) && !Right.StrikeRight(1));
    RideSurface::FCourse Course;
    Course.FirstAscent=12000.;
    const auto& Climb=RidePractice::Describe(ELayout::Climb);
    TestEqual(TEXT("Climb obstacle X"), Climb.StartX(Course) + Climb.TreeAhead, 12685.);
    Course.FirstAscent=27000.;
    TestEqual(TEXT("Climb follows the slope"), Climb.StartX(Course) + Climb.TreeAhead, 27685.);
    Course.FirstDescent=1500.;
    TestEqual(TEXT("Descent follows the slope"), RidePractice::Describe(ELayout::Descent).StartX(Course),1850.);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideSeatRoutingTest, "RidgeRide.Bike.SeatRouting",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideSeatRoutingTest::RunTest(const FString& Parameters)
{
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    const auto First = Mapper.AllocateNewInputDeviceId();
    const auto Second = Mapper.AllocateNewInputDeviceId();
    FRideSeats Seats;
    TestEqual(TEXT("First free seat"), Seats.SeatForJoin(First, true), 0);
    Seats.Bind(0, First);
    TestEqual(TEXT("Second pad joins right"), Seats.SeatForJoin(Second, true), 1);
    Seats.ClaimKeyboard();
    TestEqual(TEXT("Keyboard replaces first pad"), Seats.FindPad(First), INDEX_NONE);
    TestEqual(TEXT("Solo full"), Seats.SeatForJoin(First, false), INDEX_NONE);
    Seats.Bind(1, Second);
    Seats.BeginRide(100);
    TestTrue(TEXT("Queued retry blocked"), Seats.IsStale(99, INPUTDEVICEID_NONE, false));
    TestFalse(TEXT("Boundary accepted"), Seats.IsStale(100, Second, false));
    TestFalse(TEXT("Menu ignores ride boundary"), Seats.IsStale(99, Second, true));
    Seats.ConnectionChanged(1, false, 120);
    TestEqual(TEXT("Disconnected pad cannot drive"), Seats.ConnectedPadSeat(Second), INDEX_NONE);
    TestEqual(TEXT("Replacement can claim right"), Seats.SeatForJoin(First, true), 1);
    Seats.ConnectionChanged(1, true, 150);
    Seats.Bind(1, Second);
    TestTrue(TEXT("Rejoining preserves reconnect timestamp"), Seats.IsStale(149, Second, true));
    TestFalse(TEXT("Reconnect boundary accepted"), Seats.IsStale(150, Second, false));
    TestFalse(TEXT("Keyboard remains independent"), Seats.IsStale(149, INPUTDEVICEID_NONE, false));
    Seats.ReleaseSecond();
    TestTrue(TEXT("Solo keeps keyboard"), Seats.Connected(0) && !Seats.Connected(1));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideUnitsTest, "RidgeRide.Bike.UnitsAndLanding",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideUnitsTest::RunTest(const FString& Parameters)
{
    TestTrue(TEXT("36 km/h = 10 m/s"), FMath::IsNearlyEqual(RideUnits::FromKmh(36.), RideUnits::FromMeters(10.)));
    TestTrue(TEXT("Speed round trip"), FMath::IsNearlyEqual(RideUnits::ToKmh(RideUnits::FromKmh(114.9)), 114.9));
    TestEqual(TEXT("Signed coordinate"), RideUnits::ToMeters(-125.), -1.25);
    const RideSurface::FSurface Ramp{0., FVector2D(-.75, 0.)};
    TestEqual(TEXT("Parallel descent"), Ramp.ClosingSpeed(0., 1000., -750.), 0.);
    TestEqual(TEXT("Closing on slope"), Ramp.ClosingSpeed(0., 1000., -1000.), 200.);
    TestTrue(TEXT("Separating from slope"), Ramp.ClosingSpeed(0., 1000., -500.) < 0.);
    return true;
}
#endif
