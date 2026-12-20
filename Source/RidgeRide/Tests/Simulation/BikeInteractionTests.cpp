#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Gameplay/StyleInputTest.h"

#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"

namespace
{
    struct FPairReplay
    {
        FBikeSimulation A, B;
        FRideTuning Tuning;
        int32 Step = 0;

        FPairReplay(double X, double Y)
        {
            A.Start(0, FVector::ZeroVector);
            A.SetIdentity({101, 201, 1, 1});
            B.Start(0, FVector(X, Y, 0));
            B.SetIdentity({102, 202, 2, 1});
        }

        void Advance(double Time)
        {
            FBikeSimulation* Bikes[] = {&A, &B};
            while (Step < FMath::FloorToInt(Time * 120. + 1e-7))
            {
                const double Now = ++Step * FBikeSimulation::Step;
                A.AdvanceTo(Now, Tuning);
                B.AdvanceTo(Now, Tuning);
                FBikeInteractions::Resolve(Bikes);
            }
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeStrikeTest, "RidgeRide.Bike.Strike",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeStrikeTest::RunTest(const FString& Parameters)
{
    const FRiderPose Pose(0, 0, 0);
    for (int32 Side : {-1, 1})
    {
        const ERideAction Attack = Side > 0 ? ERideAction::AttackRight : ERideAction::AttackLeft;
        FPairReplay Pair(0, Side * 92);
        Pair.A.Enqueue({.01, Attack, 1});
        Pair.A.Enqueue({.15, Attack, 1});
        Pair.Advance(.15);
        TestTrue(TEXT("Guarded windup"), Pair.A.GetState().AttackWindup > 0 && Pair.B.GetState().Hits == 0);
        TestTrue(TEXT("Opposite hand stays on bar"), Pose.Hand(-Side, Pair.A.GetState().Strike) == Pose.Grip(-Side));
        Pair.Advance(.20);
        TestTrue(TEXT("A single directional hit"), Pair.A.GetState().bHitConfirmed && Pair.B.GetState().Hits == 1
            && Pair.B.GetState().Stability == 80 && Side * Pair.B.GetState().PushVelocity.Y > 0);
        Pair.Advance(.55);
        TestTrue(TEXT("Return to grip, no repeated damage"), Pair.A.GetState().Strike == 0
            && Pair.B.GetState().Hits == 1 && Side * Pair.B.GetState().Position.Y > 115);
        AddInfo(FString::Printf(TEXT("Side %d: impact step %llu, separation %.2f cm at step 66"), Side,
            Pair.B.GetState().HitStep, FMath::Abs(Pair.B.GetState().Position.Y)));
    }
    for (const FVector& Offset : {FVector(0,-92,0), FVector(0,115,0), FVector(90,92,0)})
    {
        FPairReplay Miss(Offset.X, Offset.Y);
        Miss.A.Enqueue({.01, ERideAction::AttackRight, 1});
        Miss.Advance(.25);
        TestTrue(TEXT("Wrong side, too far or ahead miss"), Miss.B.GetState().Hits == 0 && !Miss.A.GetState().bHitConfirmed);
    }
    FPairReplay Hop(0,92);
    Hop.A.Enqueue({0, ERideAction::Pedal, 1});
    Hop.B.Enqueue({0, ERideAction::Pedal, 1});
    Hop.A.Enqueue({.2, ERideAction::Jump, 1});
    Hop.A.Enqueue({.5, ERideAction::AttackRight, 1});
    Hop.A.Enqueue({.58, ERideAction::Jump, 0});
    Hop.Advance(.8);
    TestTrue(TEXT("Takeoff interrupts windup"), !Hop.A.GetState().bGrounded && Hop.A.GetState().AttackSide == 0
        && Hop.B.GetState().Hits == 0);

    FPairReplay Both(0,92);
    Both.A.SetCombatModifiers(300, 300);
    Both.A.Enqueue({.01, ERideAction::AttackRight, 1});
    Both.B.Enqueue({.01, ERideAction::AttackLeft, 1});
    Both.Advance(.24);
    TestTrue(TEXT("Simultaneous hits apply both modifier ratios"), Both.A.GetState().Stability == 95 &&
        Both.B.GetState().Stability == 20 && Both.A.GetState().HitStep == Both.B.GetState().HitStep);

    // Two identical launches, both riders complete a trick. At rest a
    // tier-two strike with +300% against baseline empties the stability meter.
    FPairReplay Crash(0,92);
    Crash.A.SetCombatModifiers(300, 0);
    for (auto* Bike : {&Crash.A, &Crash.B})
    {
        Bike->Enqueue({0, ERideAction::Pedal, 1});
        Bike->Enqueue({.01, ERideAction::Jump, 1});
        Bike->Enqueue({.4, ERideAction::Jump, 0});
        Bike->Enqueue({.41, ERideAction::Pedal, 0});
        Bike->Enqueue({.42, ERideAction::Brake, 1});
        StyleTest::Chord(*Bike,.5,40);
    }
    Crash.A.Enqueue({2., ERideAction::AttackRight, 1});
    // Isolate tier setup from spinning rider volumes. Enable pair interaction
    // after both have landed and stopped on the flat.
    for (auto* Bike : {&Crash.A, &Crash.B})
    {
        Bike->AdvanceTo(1., Crash.Tuning);
        Bike->AdvanceTo(1.9, Crash.Tuning);
        TestTrue(TEXT("Ready at tier two"), Bike->GetState().CombatTier == 1 && Bike->GetState().Speed == 0);
    }
    Crash.Step = 228;
    Crash.Advance(2.35);
    TestTrue(TEXT("Instability crashes once and costs one tier"), Crash.B.GetState().Stability == 0
        && Crash.B.GetState().IsDown() && Crash.B.GetState().CombatTier == 0
        && Crash.B.GetState().CrashStep == Crash.B.GetState().HitStep);
    Crash.Advance(3.2);
    TestTrue(TEXT("Stays down until rider retrieves bike"), Crash.B.GetState().IsDown() && Crash.B.GetState().Hits == 1);
    Crash.B.Enqueue({3.25, ERideAction::Brake, 0});
    Crash.B.Enqueue({3.75, ERideAction::Pedal, 1});
    Crash.Advance(6.5);
    TestTrue(TEXT("Recovery refills stability after pickup"), !Crash.B.GetState().IsDown() && Crash.B.GetState().Stability == 100);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeCollisionTest, "RidgeRide.Bike.PlayerContact",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeCollisionTest::RunTest(const FString& Parameters)
{
    FPairReplay Side(0,55);
    Side.Advance(.3);
    const auto& First = Side.A.GetState();
    const auto& Second = Side.B.GetState();
    TestTrue(TEXT("Bar separation and no stability cost"), Second.Position.Y - First.Position.Y >= 73.99
        && First.Stability == 100 && First.Contacts == 1 && Second.Contacts == 1);
    AddInfo(FString::Printf(TEXT("Bar separation %.3f cm"), Second.Position.Y - First.Position.Y));
    FPairReplay Rear(360,0);
    Rear.A.Enqueue({0, ERideAction::Pedal, 1});
    Rear.Advance(1.4);
    const auto& Back = Rear.A.GetState();
    const auto& Front = Rear.B.GetState();
    AddInfo(FString::Printf(TEXT("Rear contact step %llu, separation %.3f cm"), Back.ContactStep, Front.Position.X - Back.Position.X));
    TestTrue(TEXT("No pass-through or repeated contact penalties"), Front.Position.X - Back.Position.X >= 184.99
        && Back.Contacts == 1 && Front.Contacts == 1 && Back.Speed < 450 && Front.Position.X > 360);
    TestTrue(TEXT("Still supported"), Front.Support.FrontGap < .02 && Front.Support.RearGap < .02);

    FPairReplay Over(400,0);
    Over.A.Enqueue({0, ERideAction::Pedal, 1});
    Over.A.Enqueue({.25, ERideAction::Jump, 1});
    Over.A.Enqueue({.75, ERideAction::Jump, 0});
    Over.Advance(1.25);
    TestTrue(TEXT("Jump clears wheel contact at height"), !Over.A.GetState().bGrounded
        && Over.A.GetState().Position.Z > 120 && Over.A.GetState().Contacts == 0);
    FPairReplay Same(0,0);
    Same.Advance(.1);
    TestTrue(TEXT("Coincident starts separate"), FVector::Distance(Same.A.GetState().Position, Same.B.GetState().Position) >= 73.99);

    auto Setup = [](FPairReplay& Pair)
    {
        Pair.A.Enqueue({.01, ERideAction::AttackRight, 1});
        Pair.A.Enqueue({.4, ERideAction::SteerRight, 1});
        Pair.A.Enqueue({.65, ERideAction::SteerRight, 0});
        Pair.A.Enqueue({0, ERideAction::Pedal, 1});
        Pair.B.Enqueue({0, ERideAction::Pedal, 1});
    };
    FPairReplay Ref(0,92);
    Setup(Ref);
    Ref.Advance(2.);
    const FRideState Expected = Ref.B.GetState();
    AddInfo(FString::Printf(TEXT("Replay hit %llu, contact %llu"), Expected.HitStep, Expected.ContactStep));
    TestTrue(TEXT("Replay includes a hit and a subsequent collision"), Expected.HitStep > 0 && Expected.ContactStep > Expected.HitStep);
    for (int32 Rate : {30,60,144})
    {
        FPairReplay Pair(0,92);
        Setup(Pair);
        for (int32 Frame = 1; Frame <= Rate * 2; ++Frame)
        {
            Pair.Advance(double(Frame) / Rate);
        }
        const auto& End = Pair.B.GetState();
        TestTrue(TEXT("Same hit and collision steps at fixed frame rates"), End.HitStep == Expected.HitStep
            && End.ContactStep == Expected.ContactStep && End.Position == Expected.Position);
    }
    if (!GIsEditor)
    {
        const auto Live = MakeShared<FPairReplay>(0,92);
        Setup(*Live);
        const double Start = FPlatformTime::Seconds();
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=, this]
        {
            Live->Advance(FMath::Min(2., FPlatformTime::Seconds() - Start));
            if (Live->Step < 240) return false;
            const auto& End = Live->B.GetState();
            TestTrue(TEXT("Live clock matches both event steps"), End.HitStep == Expected.HitStep
                && End.ContactStep == Expected.ContactStep && End.Position == Expected.Position);
            return true;
        })));
    }
    return true;
}
#if WITH_EDITOR
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeContactGridTest, "RidgeRide.Bike.ContactGrid",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FRidgeContactGridTest::RunTest(const FString& Parameters)
{
    // Eight independent pairs, with a complete restart to check stale events.
    FBikeSimulation Seats[16];
    TArray<FBikeSimulation*> Field;
    const FRideTuning Tuning;
    for (auto& Bike : Seats)
    {
        Field.Add(&Bike);
    }
    for (int32 Run = 0; Run < 2; ++Run)
    {
        for (int32 Index = 0; Index < 16; ++Index)
        {
            const int32 Pair = Index / 2;
            const bool bOdd = (Index % 2) == 1;
            const double Y = (Pair - 3.5) * 500;
            const double Gap = Pair < 4 ? 92. : 55.;
            Seats[Index].Start(0, FVector(0, Y + (bOdd ? Gap : 0.), 0));
            Seats[Index].SetIdentity({101u + Index, 201u + Index, 1u + Index, 1});
            if (Pair < 4)
            {
                Seats[Index].Enqueue({.01, bOdd ? ERideAction::AttackLeft : ERideAction::AttackRight, 1});
            }
        }
        for (int32 Step = 1; Step <= 120; ++Step)
        {
            for (auto& Bike : Seats)
            {
                Bike.AdvanceTo(Step * FBikeSimulation::Step, Tuning);
            }
            FBikeInteractions::Resolve(Field);
        }
        for (int32 Index = 0; Index < 16; ++Index)
        {
            const auto& S = Seats[Index].GetState();
            TestTrue(TEXT("Only paired riders interact, one event each"),
                Index < 8 ? S.Hits == 1 && S.Contacts == 0 && S.Stability == 80 :
                    S.Contacts == 1 && S.Hits == 0 && S.Stability == 100);
        }
    }
    FPairReplay Spin(0, 92);
    for (auto* Bike : {&Spin.A, &Spin.B})
    {
        Bike->Enqueue({0, ERideAction::Pedal, 1});
        Bike->Enqueue({.01, ERideAction::Jump, 1});
        Bike->Enqueue({.4, ERideAction::Jump, 0});
        Bike->Enqueue({.41, ERideAction::Pedal, 0});
        Bike->Enqueue({.42, ERideAction::Brake, 1});
        StyleTest::Chord(*Bike,.5,40);
    }
    Spin.Advance(1.9);
    AddInfo(FString::Printf(TEXT("Parallel rolls contact step %llu, landed separation %.2f cm"),
        Spin.A.GetState().ContactStep, FVector::Dist(Spin.A.GetState().Position, Spin.B.GetState().Position)));
    TestTrue(TEXT("Rotating rider volumes touch in flight"), Spin.A.GetState().ContactStep > Spin.A.GetState().TakeoffStep
        && Spin.A.GetState().ContactStep < Spin.A.GetState().LandingStep);
    return true;
}
#endif
#endif
