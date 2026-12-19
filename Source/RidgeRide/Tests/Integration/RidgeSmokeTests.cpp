#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Gameplay/StyleInputTest.h"

#include "Simulation/Bike/BikeSimulation.h"
#include "HAL/PlatformTime.h"
#include "Misc/AutomationTest.h"
#include "World/Terrain/RideSurface.h"
#include "Tests/World/RideLabFixture.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeBikeReplayTest, "RidgeRide.Bike.FixedStepReplay",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeBikeReplayTest::RunTest(const FString& Parameters)
{
    const auto SetInputs = [](FBikeSimulation& Bike)
    {
        Bike.Start(0.0, FVector::ZeroVector);
        Bike.Enqueue({.003, ERideAction::Pedal, 1.0f});
        Bike.Enqueue({1.004, ERideAction::Jump, 0.0f});
        Bike.Enqueue({1.002, ERideAction::Jump, 1.0f});
        Bike.Enqueue({1.40, ERideAction::SteerRight, 1.0f});
        Bike.Enqueue({1.78, ERideAction::SteerRight, 0.0f});
        Bike.Enqueue({2.20, ERideAction::Brake, 1.0f});
        Bike.Enqueue({2.20, ERideAction::Pedal, 0.0f});
    };
    FRideTuning Tuning;
    Tuning.HardLandingSpeed = 180.0;
    const auto Replay = [&](FBikeSimulation& Bike, double FrameInterval)
    {
        SetInputs(Bike);
        TArray<FRideState> States;
        double Previous = 0.0;
        for (const double Checkpoint : {1.25, 2.05, 3.50})
        {
            for (double Time = Previous + FrameInterval; Time < Checkpoint; Time += FrameInterval)
            {
                Bike.AdvanceTo(Time, Tuning);
            }
            Bike.AdvanceTo(Checkpoint, Tuning);
            States.Add(Bike.GetState());
            Previous = Checkpoint;
        }
        return States;
    };

    FBikeSimulation Reference;
    const TArray<FRideState> Expected = Replay(Reference, 1.0 / 307.0);
    TestFalse(TEXT("Press and release in one simulation step still produce a jump"), Expected[0].bGrounded);
    TestTrue(TEXT("Hard landing enters recovery"), Expected[1].bGrounded && Expected[1].IsDown());
    TestTrue(TEXT("Braking brings the bike to a stop"), Expected[2].Speed == 0.0);

    AddInfo(FString::Printf(TEXT("Takeoff %llu landing %llu crash %llu"), Expected.Last().TakeoffStep,
        Expected.Last().LandingStep, Expected.Last().CrashStep));
    for (const int32 Rate : {30, 60, 144})
    {
        FBikeSimulation Candidate;
        const TArray<FRideState> Actual = Replay(Candidate, 1.0 / Rate);
        TestEqual(TEXT("Step count at the same elapsed time"), Candidate.GetStepIndex(), Reference.GetStepIndex());
        for (int32 Index = 0; Index < Expected.Num(); ++Index)
        {
            const FRideState& A = Actual[Index];
            const FRideState& B = Expected[Index];
            TestTrue(FString::Printf(TEXT("%d FPS: same state at checkpoint %d"), Rate, Index + 1),
                A.Position == B.Position && A.Yaw == B.Yaw && A.Speed == B.Speed
                && A.VerticalSpeed == B.VerticalSpeed && A.Recovery.Phase == B.Recovery.Phase && A.Pitch == B.Pitch
                && A.bGrounded == B.bGrounded && A.TakeoffStep == B.TakeoffStep
                && A.LandingStep == B.LandingStep && A.CrashStep == B.CrashStep);
        }
    }
    // Also drive the replay from actual client frame times with no frame limiter.
    if (!GIsEditor)
    {
        const TSharedRef<FBikeSimulation> Live = MakeShared<FBikeSimulation>();
        SetInputs(*Live);
        const double Start = FPlatformTime::Seconds();
        const FRideState End = Expected.Last();
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=, this]
        {
            Live->AdvanceTo(FMath::Min(3.5, FPlatformTime::Seconds() - Start), Tuning);
            if (Live->GetStepIndex() < 420)
            {
                return false;
            }
            const auto& Final = Live->GetState();
            TestTrue(TEXT("Live client frames match fixed rate replays"), Final.TakeoffStep == End.TakeoffStep
                && Final.LandingStep == End.LandingStep && Final.CrashStep == End.CrashStep
                && Final.Position == End.Position && Final.Speed == End.Speed);
            AddInfo(FString::Printf(TEXT("Live takeoff %llu landing %llu crash %llu"),
                Final.TakeoffStep, Final.LandingStep, Final.CrashStep));
            return true;
        })));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeLaneTraverseTest, "RidgeRide.Bike.LaneTraverse",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeLaneTraverseTest::RunTest(const FString& Parameters)
{
    // Traverse both verges on the measured downhill lane. Mesh seams and
    // wheel reach are checked directly in RidgeLab.Surface.
    constexpr int32 Lane = 2;
    const double X = RideLab::FirstStraight + Lane * RideLab::StraightSpacing + 1000.;
    TestTrue(TEXT("Constant measured grade across both verges"),
        FMath::IsNearlyEqual(RideSurface::Sample(X,-2600.).Gradient.X, RideLab::Grades[Lane]) &&
        RideSurface::Sample(X,-2600.).Height == RideSurface::Sample(X,2600.).Height);
    for (const double Side : {-1.0, 1.0})
    {
        FBikeSimulation Bike;
        Bike.Start(0.0, FVector(X, 0.0, RideSurface::Sample(X, 0.0).Height));
        Bike.Enqueue({0.01, ERideAction::Pedal, 1.0f});
        Bike.Enqueue({0.5, ERideAction::Steer, static_cast<float>(0.28 * Side)});
        Bike.Enqueue({2.5, ERideAction::Steer, 0.0f});
        const FRideTuning Tuning;
        for (int32 Frame = 1; Frame <= 480; ++Frame)
        {
            Bike.AdvanceTo(Frame / 60.0, Tuning);
        }
        const FRideState& State = Bike.GetState();
        TestTrue(TEXT("Rider crosses beyond the old lane boundary onto the verge"), Side * State.Position.Y > 1050.0);
        TestTrue(TEXT("Both wheels follow the training surface"), State.bGrounded
            && State.Support.FrontGap < .02 && State.Support.RearGap < .02
            && FMath::Abs(State.Position.Z - RideSurface::Sample(State.Position.X, State.Position.Y).Height) < 10.0);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeContactTest, "RidgeRide.Bike.WheelSupport",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeContactTest::RunTest(const FString& Parameters)
{
    // Independent dense tread sweep using the proxy transform, including
    // transverse slopes, a convex crest and the approach to the jump.
    double Penetration = 0.0;
    double Float = 0.0;
    int32 Count = 0;
    for (double X : {0., 650., 700., 750., 3700., 10800., 12200., 12750., 12800., 12850.})
    for (double Y : {-190., 0., 2540.})
    for (double Yaw : {0., 45., 90., 180.})
    for (double Lean : {-30., 0., 18.})
    for (double Lift : {-15., 0., 22.})
    {
        const FVector P(X, Y, 0);
        const auto Contact = BikeContact::Ground(P, Yaw, Lean, Lift);
        const FTransform Frame(FRotator(Contact.Pitch, Yaw, Contact.Roll), FVector(X, Y, Contact.Height + BikeContact::Radius));
        for (double Sign : {-1., 1.})
        {
            double Gap = 1e6;
            for (int32 Angle = 0; Angle < 360; ++Angle)
            {
                const double A = FMath::DegreesToRadians(double(Angle));
                for (double Side : {-1., -.5, 0., .5, 1.})
                {
                    const FVector Point = Frame.TransformPosition(FVector(
                        Sign * BikeContact::HalfBase + BikeContact::Radius * FMath::Sin(A),
                        Side * BikeContact::HalfWidth, BikeContact::Radius * FMath::Cos(A)));
                    Gap = FMath::Min(Gap, Point.Z - RideSurface::Sample(Point.X, Point.Y).Height);
                }
            }
            Penetration = FMath::Max(Penetration, -Gap);
            if (Sign * Lift <= 0)
            {
                Float = FMath::Max(Float, Gap);
            }
        }
        ++Count;
    }
    AddInfo(FString::Printf(TEXT("%d poses, worst penetration %.4f cm, unsupported gap %.4f cm"), Count, Penetration, Float));
    TestTrue(TEXT("Proxy tread within 1 mm of the support surface"), Penetration < .1 && Float < .1);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgePostureTest, "RidgeRide.Bike.Posture",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgePostureTest::RunTest(const FString& Parameters)
{
    const FRideTuning Tuning;
    auto Ride = [&](float Weight, bool bBrake)
    {
        FBikeSimulation Bike;
        Bike.Start(0, FVector::ZeroVector);
        Bike.Enqueue({0, ERideAction::Pedal, 1});
        Bike.Enqueue({3, ERideAction::Pedal, 0});
        Bike.Enqueue({3, ERideAction::Weight, Weight});
        if (bBrake)
        {
            Bike.Enqueue({3, ERideAction::Brake, 1});
        }
        for (int32 Frame = 1; Frame <= 420; ++Frame)
        {
            Bike.AdvanceTo(Frame * FBikeSimulation::Step, Tuning);
        }
        const FRideState State = Bike.GetState();
        AddInfo(FString::Printf(TEXT("Shift %.1f brake %d speed %.3f km/h gaps F/R %.3f/%.3f cm"),
            Weight, bBrake, State.Speed * .036, State.Support.FrontGap, State.Support.RearGap));
        return State;
    };
    const auto Neutral = Ride(0, false);
    const auto Tuck = Ride(-1, false);
    const auto Back = Ride(1, false);
    const auto Brake = Ride(-1, true);
    TestTrue(TEXT("Posture changes drag without pedaling"), Tuck.Speed > Neutral.Speed && Neutral.Speed > Back.Speed);
    TestTrue(TEXT("Tuck stays on two wheels"), Tuck.Support.RearGap < .02 && Tuck.Support.FrontGap < .02);
    TestTrue(TEXT("Manual supported by rear"), Back.Support.FrontGap > 25 && Back.Support.RearGap < .02);
    TestTrue(TEXT("Stoppie supported by front"), Brake.Support.RearGap > 15 && Brake.Support.FrontGap < .02);
    for (float Direction : {-1.f, 1.f})
    {
        FBikeSimulation Bike;
        Bike.Start(0, FVector::ZeroVector);
        Bike.Enqueue({0, ERideAction::Pedal, 1});
        Bike.Enqueue({.5, ERideAction::Jump, 1});
        Bike.Enqueue({.9, ERideAction::Jump, 0});
        Bike.Enqueue({1.1, ERideAction::Weight, Direction * .5f});
        for (int32 Step = 1; Step <= 360; ++Step)
        {
            Bike.AdvanceTo(Step * FBikeSimulation::Step, Tuning);
            const auto& State = Bike.GetState();
            if (State.LandingStep)
            {
                const auto& C = State.Support;
                TestTrue(TEXT("First tire ends flight"), Direction * (C.FrontGap - C.RearGap) > 10
                    && FMath::Min(C.FrontGap, C.RearGap) < .02);
                break;
            }
        }
        TestTrue(TEXT("Landing observed"), Bike.GetState().LandingStep > 0);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeBikeActionsTest, "RidgeRide.Bike.CoreActions",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeBikeActionsTest::RunTest(const FString& Parameters)
{
    const FRideTuning Tuning;
    FBikeSimulation Bike;
    Bike.Start(0.0, FVector::ZeroVector);
    Bike.Enqueue({.01, ERideAction::Pedal, 1.0f});
    Bike.Enqueue({.05, ERideAction::Sprint, 1.0f});
    Bike.Enqueue({.55, ERideAction::SteerRight, 1.0f});
    Bike.Enqueue({.55, ERideAction::WeightBack, 1.0f});
    Bike.Enqueue({.55, ERideAction::Drift, 1.0f});
    Bike.Enqueue({.72, ERideAction::SteerRight, 0.0f});
    Bike.Enqueue({.72, ERideAction::Drift, 0.0f});
    Bike.Enqueue({.72, ERideAction::WeightBack, 0.0f});
    Bike.Enqueue({.73, ERideAction::Jump, 1.0f});
    Bike.Enqueue({1.10, ERideAction::Jump, 0.0f});
    StyleTest::Chord(Bike,1.15,40);
    Bike.Enqueue({2.40, ERideAction::AttackRight, 1.0f});

    Bike.AdvanceTo(.70, Tuning);
    TestTrue(TEXT("Sprint consumes energy"), Bike.GetState().bSprinting && Bike.GetState().Energy < 1.0);
    TestTrue(TEXT("Back weight raises pitch"), Bike.GetState().Pitch > 10.0);
    TestTrue(TEXT("Drift separates wheel heading and travel heading"), Bike.GetState().bDrifting
        && FMath::Abs(Bike.GetState().Yaw - Bike.GetState().TravelYaw) > 2.0);
    Bike.AdvanceTo(1.07, Tuning);
    TestTrue(TEXT("Bike stays grounded while the hop is charging"), Bike.GetState().bGrounded && Bike.GetState().JumpCharge > .95);
    Bike.AdvanceTo(1.13, Tuning);
    TestTrue(TEXT("Charged release launches the bike"), !Bike.GetState().bGrounded && Bike.GetState().VerticalSpeed > 420.0);
    Bike.AdvanceTo(1.90, Tuning);
    Bike.AdvanceTo(2.55, Tuning);
    TestTrue(TEXT("Completed trick earns score and upgrade on landing"), Bike.GetState().bGrounded
        && Bike.GetState().TrickScore == 100 && Bike.GetState().CombatTier == 1);
    TestTrue(TEXT("Upgraded attack announces its side before the hit"), Bike.GetState().AttackWindup > 0.0 && Bike.TakeAttack() == 0);
    Bike.AdvanceTo(2.75, Tuning);
    TestEqual(TEXT("Attack emits one right-hand hit"), Bike.TakeAttack(), 1);
    TestEqual(TEXT("Attack cannot be applied twice"), Bike.TakeAttack(), 0);
    TestTrue(TEXT("Releasing an attack keeps earned tier"), Bike.GetState().CombatTier == 1);
    return true;
}

#endif
