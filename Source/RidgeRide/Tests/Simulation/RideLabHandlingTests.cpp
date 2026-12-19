#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/World/RideLabFixture.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/RideSurface.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabTurnaroundTest, "RidgeLab.Handling.Turnaround",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabTurnaroundTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Launch with --scene RideLab"), RideLab::Active())) return false;
    const double BufferEnd = RideLab::End - 65.;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    auto Ride = [&](int32 Hz, float Direction)
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector(BufferEnd - 100., 0., 0.));
        Bike.Enqueue({0., ERideAction::Pedal, 1});
        Bike.Enqueue({1.1, ERideAction::Steer, Direction});
        Bike.Enqueue({2.8, ERideAction::Steer, 0});
        for (int32 Frame = 1; Frame <= 4 * Hz; ++Frame)
        {
            Bike.AdvanceTo(double(Frame) / Hz, Tuning);
            const auto& S = Bike.GetState();
            if (Frame == Hz)
                TestTrue(TEXT("Stopped at the end of the runout"), S.Position.X == BufferEnd &&
                    S.Speed == 0. && S.bGrounded && !S.bDriving && !S.bSprinting);
        }
        return Bike.GetState();
    };
    for (float Direction : {-1.f, 1.f})
    {
        const auto Ref = Ride(120, Direction);
        AddInfo(FString::Printf(TEXT("From end stop: yaw %.2f, returned %.2f m, speed %.2f km/h"),
            Ref.Yaw, (BufferEnd - Ref.Position.X) * .01, Ref.Speed * .036));
        TestTrue(TEXT("Turn and ride back without resetting"), Ref.Position.X < BufferEnd - 100. &&
            Ref.Yaw * Direction > 90. && Ref.Speed > 250. && !Ref.bHillHold && !Ref.CrashStep);
        for (int32 Hz : {30, 60, 144, 317})
        {
            const auto Replay = Ride(Hz, Direction);
            TestTrue(TEXT("Turnaround is independent of display cadence"),
                Ref.Position == Replay.Position && Ref.Speed == Replay.Speed && Ref.Yaw == Replay.Yaw);
        }
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabCornerTest, "RidgeLab.Handling.Corner",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabCornerTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Launch with --scene RideLab"), RideLab::Active())) return false;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    const double BufferEnd = RideLab::End - 65.;
    const double Edge = RideSurface::ExtentY() - 40.;
    for (float Side : {-1.f, 1.f})
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector(BufferEnd - 100., Side * Edge, 0.));
        Bike.Enqueue({0., ERideAction::Pedal, 1});
        Bike.Enqueue({1.1, ERideAction::Steer, Side});
        Bike.Enqueue({2.8, ERideAction::Steer, 0});
        bool WithinBounds = true;
        for (int32 Tick = 1; Tick <= 5 * 120; ++Tick)
        {
            Bike.AdvanceTo(Tick * Bike.Step, Tuning);
            const FVector P = Bike.GetState().Position;
            WithinBounds &= FMath::Abs(P.Y) <= Edge && P.X <= BufferEnd;
        }
        const auto& S = Bike.GetState();
        AddInfo(FString::Printf(TEXT("Corner %.0f: yaw %.2f, returned %.2f m, speed %.2f km/h"),
            Side, S.Yaw, (BufferEnd - S.Position.X) * .01, S.Speed * .036));
        TestTrue(TEXT("Side clamp never forces the returning bike back into the end stop"),
            WithinBounds && S.Position.X < BufferEnd - 200. && FMath::Abs(S.Yaw) > 90. &&
            S.Speed > 250. && !S.bHillHold && !S.CrashStep);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabClimbTest, "RidgeLab.Handling.Climb",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabClimbTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Launch with --scene RideLab"), RideLab::Active())) return false;
    RideLab::FSetup Setup;
    Setup.Straight = 3;
    Setup.GravityIndex = 2;
    const auto Tuning = Setup.Tuning();
    FBikeSimulation Bike;
    Bike.Start(0., FVector(Setup.StartX() + 2000., 0., 0.));
    // Coast, carve uphill until momentum runs out, then point back down.
    Bike.Enqueue({0., ERideAction::Steer, 1});
    Bike.Enqueue({2., ERideAction::Steer, 0});
    Bike.Enqueue({4.01, ERideAction::Steer, -1});
    Bike.Enqueue({6., ERideAction::Steer, 0});
    const auto& S = Bike.GetState();
    for (int32 I = 1; I <= 4; ++I) Bike.AdvanceTo(I, Tuning);
    TestTrue(TEXT("Foot planted uphill on 45% grade"), S.bHillHold && !S.Speed && S.Grade > .12);
    const double StoppedX = S.Position.X;
    for (int32 I = 5; I <= 8; ++I) Bike.AdvanceTo(I, Tuning);
    TestTrue(TEXT("Steering alone releases the hold and resumes descending"),
        !S.bHillHold && S.Speed > 250. && S.Position.X > StoppedX + 200. && !S.CrashStep);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabLinkedJumps, "RidgeLab.Handling.LinkedJumps",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabLinkedJumps::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    RideLab::FSetup Setup;
    Setup.Jump = 0;
    Setup.Straight = INDEX_NONE;
    const auto Tuning = Setup.Tuning();
    for (float Side : {-1.f, 1.f})
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector(Setup.StartX(), -Side*190., 0.));
        Bike.Enqueue({0., ERideAction::Pedal, 1.f});
        int32 Landings = 0;
        for (int32 Tick = 1; Tick <= 30*120 && Landings < 3; ++Tick)
        {
            const double Time = Tick * Bike.Step;
            Bike.AdvanceTo(Time, Tuning);
            const auto& S = Bike.GetState();
            if (S.IsDown()) break;
            if (S.LandingStep != uint64(Tick)) continue;
            const double Lip = RideLab::FirstJump + Landings * RideLab::JumpSpacing + RideLab::Lip;
            // At speed the flat connector can itself launch the bike onto the next approach.
            if (S.Position.X < Lip)
            {
                AddInfo(FString::Printf(TEXT("Approach before jump %d: %.2f s flight, %.2f m to lip"),
                    Landings+1, (S.LandingStep-S.TakeoffStep)*Bike.Step, (Lip-S.Position.X)*.01));
                continue;
            }
            const float Direction = Landings == 1 ? -Side : Side;
            const auto Reading = RideLab::ReadJump(S.Position.X);
            AddInfo(FString::Printf(TEXT("HUD jump %d, %.2f m past lip"), Reading.Index+1, -Reading.MetresToLip));
            TestTrue(TEXT("Each landing displays its own jump number and distance"),
                Reading.Index == Landings && FMath::IsNearlyEqual(Reading.MetresToLip, (Lip-S.Position.X)*.01, .01));
            AddInfo(FString::Printf(TEXT("Jump %d landing %.2f m past lip, Y %.2f m at %.1f km/h"),
                Landings+1, (S.Position.X-Lip)*.01, S.Position.Y*.01, S.Speed*.036));
            TestTrue(TEXT("Landed on the expected runout in the alternate lane"),
                S.Position.X > Lip && S.Position.X < Lip + RideLab::JumpSpacing - RideLab::Lip &&
                S.Position.Y * Direction < -50. && S.Speed > 1500.);
            // Two equal steering pulses change lanes and straighten before the next lip.
            if (++Landings < 3)
            {
                Bike.Enqueue({Time + .2, ERideAction::Steer, Direction});
                Bike.Enqueue({Time + .4, ERideAction::Steer, 0.f});
                Bike.Enqueue({Time + .8, ERideAction::Steer, -Direction});
                Bike.Enqueue({Time + 1., ERideAction::Steer, 0.f});
            }
        }
        TestEqual(TEXT("Three successive jumps without falling or restarting"), Landings, 3);
        TestEqual(TEXT("Returning to the start restores the first ramp reading"),
            RideLab::ReadJump(Setup.StartX()).Index, 0);
    }
    return true;
}
#endif
