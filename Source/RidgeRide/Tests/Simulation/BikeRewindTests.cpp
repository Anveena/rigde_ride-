#if WITH_DEV_AUTOMATION_TESTS
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBikeRewindTest, "RidgeRide.Bike.Rewind",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FBikeRewindTest::RunTest(const FString& Parameters)
{
    using A = ERideAction;
    FRideTuning Tuning;
    Tuning.HardLandingSpeed = 180.;
    for (const int32 Rate : {30, 60, 144, 307})
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector::ZeroVector);
        Bike.Enqueue({.003, A::Pedal, 1});
        Bike.Enqueue({1.002, A::Jump, 1});
        Bike.Enqueue({1.004, A::Jump, 0});
        Bike.Enqueue({2.051, A::Rewind, 1});
        Bike.Enqueue({2.101, A::AttackRight, 1});
        Bike.Enqueue({2.301, A::Toss, 1});
        Bike.Enqueue({2.451, A::Rewind, 0});
        double Time = 0.;
        auto Advance = [&](double End)
        {
            for (; Time < End; Time += 1. / Rate) Bike.AdvanceTo(Time, Tuning);
            Bike.AdvanceTo(End, Tuning);
            return Bike.GetState();
        };
        const auto Air = Advance(1.25);
        const auto Fall = Advance(2.05);
        const auto Back = Advance(2.45);
        TestTrue(FString::Printf(TEXT("%d FPS restores an airborne rider after a crash"), Rate),
            !Air.bGrounded && Fall.IsDown() && Bike.IsRewinding() && !Back.IsDown()
            && Back.Position == Air.Position && Back.Speed == Air.Speed && Back.VerticalSpeed == Air.VerticalSpeed
            && Back.WheelAngle == Air.WheelAngle && Back.CrankAngle == Air.CrankAngle
            && Back.TakeoffStep == Air.TakeoffStep + 144 && Bike.GetStepIndex() == 294);
        const auto Again = Advance(3.25);
        TestTrue(TEXT("Same landing and recovery on the new timeline"),
            !Bike.IsRewinding() && Again.CrashStep == Fall.CrashStep + 144
            && Again.Position == Fall.Position && Again.Recovery.Rider == Fall.Recovery.Rider
            && Again.Recovery.Phase == Fall.Recovery.Phase && !Again.bTossPressed && !Again.AttackWindup);
    }

    FBikeSimulation Rider, Other;
    Rider.Start(0., FVector::ZeroVector);
    Rider.SetIdentity({101, 201, 1, 1});
    Rider.Enqueue({0., A::Pedal, 1});
    Rider.AdvanceTo(1., Tuning);
    const auto Oldest = Rider.GetState();
    for (int32 Second = 2; Second <= 9; ++Second) Rider.AdvanceTo(Second, Tuning);
    TestEqual(TEXT("History capped at eight seconds"), Rider.RewindSecondsLeft(), 8.);
    Rider.Enqueue({9.001, A::Rewind, 1});
    for (int32 Second = 10; Second <= 14; ++Second) Rider.AdvanceTo(Second, Tuning);
    Other.Start(14., Oldest.Position);
    Other.SetIdentity({102, 202, 2, 1});
    FBikeSimulation* Seats[] = {&Rider, &Other};
    FBikeInteractions::Resolve(Seats);
    TestTrue(TEXT("Oldest pose held without pushing another rider"), Rider.GetState().Position == Oldest.Position
        && Rider.RewindSecondsLeft() == 0. && !Other.GetState().Contacts && !Rider.GetState().Contacts);
    Rider.Enqueue({14.001, A::Clear, 0});
    Rider.AdvanceTo(14.1, Tuning);
    TestTrue(TEXT("Device loss releases rewind and pedal"), !Rider.IsRewinding() && !Rider.GetState().bDriving);
    Rider.Enqueue({14.101, A::Reset, 1});
    Rider.Enqueue({14.111, A::Rewind, 1});
    Rider.AdvanceTo(14.3, Tuning);
    TestTrue(TEXT("Cannot cross a reset"), Rider.GetState().Position.X == 0. && Rider.RewindSecondsLeft() == 0.);

    Rider.Start(0., FVector::ZeroVector);
    Rider.Enqueue({0., A::Pedal, 1});
    Rider.Enqueue({.501, A::SteerLeft, 1});
    Rider.AdvanceTo(1., Tuning);
    const double OldYaw = Rider.GetState().Yaw;
    Rider.Enqueue({1.001, A::Rewind, 1});
    Rider.Enqueue({1.101, A::SteerLeft, 0});
    Rider.Enqueue({1.201, A::SteerRight, 1});
    Rider.Enqueue({1.251, A::Rewind, 0});
    Rider.AdvanceTo(1.5, Tuning);
    const auto NewPath = Rider.GetState();
    Rider.AdvanceTo(1.75, Tuning);
    Rider.Enqueue({1.751, A::Rewind, 1});
    Rider.AdvanceTo(1.875, Tuning);
    TestTrue(TEXT("Second rewind follows the new path and live steering"), OldYaw < 0. && NewPath.Yaw > 0.
        && Rider.GetState().Position == NewPath.Position && Rider.GetState().Yaw == NewPath.Yaw);
    return true;
}
#endif
