#if WITH_DEV_AUTOMATION_TESTS
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeGradeTest, "RidgeRide.Bike.GradeResponse",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeGradeTest::RunTest(const FString& Parameters)
{
    const FRideTuning Tuning;
    auto Sample = [&](double X)
    {
        FBikeSimulation Bike;
        Bike.Start(0, FVector(X,0,0));
        Bike.Enqueue({0,ERideAction::Pedal,1});
        Bike.AdvanceTo(.5, Tuning);
        const FRideState S = Bike.GetState();
        AddInfo(FString::Printf(TEXT("Grade %.2f%% after 0.5s accel %.3f m/s2 speed %.2f cap %.2f km/h"),
            S.Grade * 100, S.Acceleration * .01, S.Speed * .036, S.SpeedCap * .036));
        return S;
    };
    const auto Flat = Sample(-500), Down = Sample(800), Up = Sample(12250);
    TestTrue(TEXT("Slope changes acceleration and limit in both directions"),
        Up.Speed < Flat.Speed && Flat.Speed < Down.Speed && Up.SpeedCap < Flat.SpeedCap
        && Flat.SpeedCap < Down.SpeedCap && Down.Acceleration > Flat.Acceleration && Flat.Acceleration > Up.Acceleration);
    FBikeSimulation Run;
    Run.Start(0,FVector::ZeroVector);
    Run.Enqueue({0,ERideAction::Pedal,1});
    double Peak = 0.;
    bool bCoasted = false;
    for (int32 Step = 1; Step <= 1500; ++Step)
    {
        Run.AdvanceTo(Step * FBikeSimulation::Step,Tuning);
        const auto& S = Run.GetState();
        Peak = FMath::Max(Peak,S.Speed);
        if (S.Grade > .2 && S.Speed > S.SpeedCap && S.Acceleration < 0.) bCoasted = true;
    }
    TestTrue(TEXT("Real descent exceeds flat cap and carries speed up ramp"), Peak > Tuning.TopSpeed && bCoasted);
    AddInfo(FString::Printf(TEXT("Grade route peak %.2f km/h"),Peak * .036));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeRecoveryTest, "RidgeRide.Bike.Recovery",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeRecoveryTest::RunTest(const FString& Parameters)
{
    const FRideTuning Tuning;
    auto Prepare = [](FBikeSimulation& Bike)
    {
        Bike.Start(0, FVector::ZeroVector);
        Bike.Enqueue({.01, ERideAction::PreviewHelmet, 1});
        Bike.Enqueue({2., ERideAction::Pedal, 1});
        Bike.Enqueue({2.65, ERideAction::Pedal, 0});
        Bike.Enqueue({2.75, ERideAction::AttackLeft, 1});
        Bike.Enqueue({3., ERideAction::Jump, 1});
        Bike.Enqueue({3.1, ERideAction::Jump, 0});
    };
    FBikeSimulation Ref;
    Prepare(Ref);
    Ref.AdvanceTo(1., Tuning);
    Ref.AdvanceTo(1.95, Tuning);
    const auto& S = Ref.GetState();
    TestTrue(TEXT("No timed automatic recovery"), S.Recovery.Phase == ERecovery::Running && S.Stability == 0.
        && FVector::Dist2D(S.Position, S.Recovery.Rider) > Tuning.PickupRadius && S.Speed == 0.);
    for (int32 I = 235; I <= 600; ++I)
    {
        Ref.AdvanceTo(I * FBikeSimulation::Step,Tuning);
        if (S.Recovery.PickupStep == uint64(I))
        {
            const auto& Before = Ref.GetPreviousState();
            TestTrue(TEXT("Crossed pickup threshold from outside"), FVector::Dist2D(S.Position, S.Recovery.Rider) <= Tuning.PickupRadius
                && FVector::Dist2D(Before.Position, Before.Recovery.Rider) > Tuning.PickupRadius);
        }
    }
    const auto End = S.Recovery;
    AddInfo(FString::Printf(TEXT("Recovery crash %llu pickup %llu mounted %llu"),S.CrashStep, End.PickupStep,End.MountedStep));
    TestTrue(TEXT("Returned to riding exactly once"), !S.IsDown() && S.Stability == 100 && S.AttackWindup == 0.
        && S.TakeoffStep == 0 && End.PickupStep > 240 && End.MountedStep == End.PickupStep + 270);
    for (int32 Rate : {30,60,144})
    {
        FBikeSimulation Bike;
        Prepare(Bike);
        for (int32 I = 1; I <= 5 * Rate; ++I) Bike.AdvanceTo(double(I) / Rate,Tuning);
        const auto& Final = Bike.GetState();
        TestTrue(TEXT("Same crash, pickup, remount"), Final.CrashStep == S.CrashStep
            && Final.Recovery.PickupStep == End.PickupStep && Final.Recovery.MountedStep == End.MountedStep);
    }

    FBikeSimulation A, B;
    A.Start(0,FVector::ZeroVector);
    A.SetIdentity({101, 201, 1, 1});
    B.Start(0,FVector(620,180,0));
    B.SetIdentity({102, 202, 2, 1});
    A.SetCombatModifiers(300,0);
    A.Enqueue({.01,ERideAction::Toss,1});
    A.Enqueue({1.65,ERideAction::Toss,1});
    FBikeSimulation* Riders[] = {&A,&B};
    for (int32 I = 1; I <= 320; ++I)
    {
        for (auto* Bike : Riders) Bike->AdvanceTo(I * FBikeSimulation::Step,Tuning);
        FBikeInteractions::Resolve(Riders);
    }
    TestTrue(TEXT("Real toss depletion selects helmet reaction"), B.GetState().Hits == 2 && B.GetState().IsDown()
        && B.GetState().Recovery.Cause == EFallCause::Helmet && !A.GetState().IsDown());

    A.Start(0,FVector::ZeroVector);
    A.Enqueue({0, ERideAction::Pedal,1});
    const FRideCapsule Trees[] = {{FVector(650,0,0), FVector(650,0,340),15,true}};
    FBikeSimulation* Solo[] = {&A};
    for (int32 I = 1; I <= 260; ++I)
    {
        A.AdvanceTo(I * FBikeSimulation::Step,Tuning);
        FBikeInteractions::Resolve(Solo,Trees);
    }
    TestTrue(TEXT("Tree impact knocks rider off"), A.GetState().IsDown() && A.GetState().Recovery.Cause == EFallCause::Obstacle);
    AddInfo(FString::Printf(TEXT("Obstacle impact %llu"), A.GetState().CrashStep));
    if (!GIsEditor)
    {
        const auto Live = MakeShared<FBikeSimulation>();
        Prepare(*Live);
        const double Start = FPlatformTime::Seconds();
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]
        {
            Live->AdvanceTo(FMath::Min(5., FPlatformTime::Seconds() - Start),Tuning);
            if (Live->GetStepIndex() < 600) return false;
            const auto& Final = Live->GetState();
            TestTrue(TEXT("Uncapped recovery matches fixed intervals"),Final.CrashStep == S.CrashStep
                && Final.Recovery.PickupStep == End.PickupStep && Final.Recovery.MountedStep == End.MountedStep);
            return true;
        })));
    }
    return true;
}
#endif
