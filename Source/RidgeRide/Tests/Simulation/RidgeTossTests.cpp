#if WITH_DEV_AUTOMATION_TESTS
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"

namespace
{
    struct FTossReplay
    {
        FBikeSimulation Player, First, Second;
        TArray<FRideCapsule> Branches;
        FRideTuning Tuning;
        int32 Step = 0;

        FTossReplay(FVector A = FVector(620,180,0), FVector B = FVector(950,-480,0))
        {
            Player.Start(0, FVector::ZeroVector);
            Player.SetIdentity({101, 201, 1, 1});
            First.Start(0, A);
            First.SetIdentity({102, 202, 2, 1});
            Second.Start(0, B);
            Second.SetIdentity({103, 203, 3, 1});
            Player.Enqueue({.01, ERideAction::Toss, 1});
            Player.Enqueue({.13, ERideAction::Toss, 1});
            Player.Enqueue({.55, ERideAction::Toss, 1});
        }

        void Advance(double Time)
        {
            FBikeSimulation* Riders[] = {&Player, &First, &Second};
            while (Step < FMath::FloorToInt(120 * Time + 1e-7))
            {
                ++Step;
                for (auto* Bike : Riders)
                {
                    Bike->AdvanceTo(Step * FBikeSimulation::Step, Tuning);
                }
                FBikeInteractions::Resolve(Riders, Branches);
            }
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeTossTest, "RidgeRide.Bike.Toss",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeTossTest::RunTest(const FString& Parameters)
{
    FTossReplay Open;
    Open.Advance(.1);
    const auto& Token = Open.Player.GetState().Toss;
    TestTrue(TEXT("Nearest rider marked before release"), Token.Phase == ETossPhase::Locked && Token.Target == 1);
    Open.Advance(.5);
    TestTrue(TEXT("Arc visible before scoring"), Token.Phase == ETossPhase::Flying && Token.Location.Z > 205
        && Open.First.GetState().Hits == 0);
    Open.Advance(1.);
    TestTrue(TEXT("Only one helmet tag"), Token.Phase == ETossPhase::Hit && Open.First.GetState().Hits == 1
        && Open.Second.GetState().Hits == 0 && Token.Location.Equals(Token.Marker));
    AddInfo(FString::Printf(TEXT("Toss lock %llu release %llu hit %llu"), Token.LockStep, Token.ReleaseStep, Token.EndStep));

    FTossReplay Blocked;
    Blocked.Branches.Add({FVector(330,30,233), FVector(330,420,233), 11});
    Blocked.Advance(1.);
    const auto& Result = Blocked.Player.GetState().Toss;
    TestTrue(TEXT("Branch intercepts without retargeting"), Result.Phase == ETossPhase::Blocked && Result.Target == 1
        && Blocked.First.GetState().Hits == 0 && Blocked.Second.GetState().Hits == 0);
    AddInfo(FString::Printf(TEXT("Toss blocked %llu"), Result.EndStep));

    FTossReplay Overtake(FVector(620,180,0), FVector(0,-650,0));
    Overtake.First.Enqueue({0,ERideAction::Pedal,1});
    Overtake.Advance(.6);
    TestTrue(TEXT("Nearer rider appears in flight"), Overtake.First.GetState().Position.Size() > 650);
    Overtake.Advance(1.);
    TestTrue(TEXT("Moving helmet keeps lock"), Overtake.First.GetState().Hits == 1 && Overtake.Second.GetState().Hits == 0);

    FTossReplay Lost;
    Lost.First.Enqueue({.4,ERideAction::Reset,1});
    Lost.Advance(1.);
    TestTrue(TEXT("Reset invalidates lock"), Lost.Player.GetState().Toss.Phase == ETossPhase::Lost
        && Lost.First.GetState().Hits == 0 && Lost.Second.GetState().Hits == 0);

    FTossReplay Far(FVector(0,1201,0),FVector(0,-1300,0));
    Far.Advance(.9);
    TestTrue(TEXT("Beyond maximum"), Far.Player.GetState().Toss.Phase == ETossPhase::OutOfRange
        && Far.Player.GetState().Toss.ReleaseStep == 0 && Far.First.GetState().Hits == 0);

    FTossReplay Tie(FVector(0,1200,0),FVector(0,-1200,0));
    Tie.Advance(1.);
    TestTrue(TEXT("Inclusive limit and stable seat tie"), Tie.First.GetState().Hits == 1 && Tie.Second.GetState().Hits == 0);

    for (int32 Rate : {30,60,144})
    {
        FTossReplay Pair;
        Pair.Branches = Blocked.Branches;
        for (int32 Frame = 1; Frame <= Rate; ++Frame) Pair.Advance(double(Frame) / Rate);
        const auto& Replay = Pair.Player.GetState().Toss;
        TestTrue(TEXT("Lock, release and interception independent of frame interval"),
            Replay.LockStep == Result.LockStep && Replay.ReleaseStep == Result.ReleaseStep &&
            Replay.EndStep == Result.EndStep && Replay.Phase == ETossPhase::Blocked);
    }
    if (!GIsEditor)
    {
        const auto Live = MakeShared<FTossReplay>();
        Live->Branches = Blocked.Branches;
        const double Start = FPlatformTime::Seconds();
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=, this]
        {
            Live->Advance(FMath::Min(1., FPlatformTime::Seconds() - Start));
            if (Live->Step < 120) return false;
            const auto& Replay = Live->Player.GetState().Toss;
            TestTrue(TEXT("Live toss matches fixed intervals"), Replay.LockStep == Result.LockStep
                && Replay.ReleaseStep == Result.ReleaseStep && Replay.EndStep == Result.EndStep
                && Replay.Phase == ETossPhase::Blocked);
            return true;
        })));
    }
    return true;
}
#endif
