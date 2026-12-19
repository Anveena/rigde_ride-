#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/RideSurface.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Vehicles/Bike/BikeMount.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeImpactTest, "RidgeRide.Bike.ImpactResponse",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeImpactTest::RunTest(const FString& Parameters)
{
    struct FResult
    {
        FRideState Last;
        double Gap = 0., FrontGap = 0., Drift = 0.;
        uint64 First = 0, Settled = 0;
    };
    const auto Run = [](double Start, double Distance, double Offset, int32 Rate)
    {
        FResult Result;
        FBikeSimulation Bike;
        FBikeSimulation* Solo[] = {&Bike};
        const FRideTuning Tuning;
        Bike.Start(0,FVector(Start,-190,0));
        Bike.Enqueue({0,ERideAction::Pedal,1});
        const FVector Base(Start + Distance,-190 + Offset,RideSurface::Sample(Start+Distance,-190+Offset).Height);
        const FRideCapsule Tree[] = {{Base, Base + FVector(0,0,340),15,true}};
        int32 Tick = 0;
        for (int32 Frame = 1; Frame <= Rate * 5; ++Frame)
        {
            while (Tick < Frame * 120 / Rate)
            {
                Bike.AdvanceTo(++Tick * FBikeSimulation::Step,Tuning);
                FBikeInteractions::Resolve(Solo,Tree);
                const auto& S = Bike.GetState();
                if (!S.Impact.Step) continue;
                if (!Result.First)
                {
                    Result.First = S.Impact.Step;
                    Bike.Enqueue({(Tick + 1) * FBikeSimulation::Step, ERideAction::Pedal,0});
                }
                if (S.Impact.Pivoting())
                {
                    Result.Gap = FMath::Max(Result.Gap,S.Support.RearGap);
                    Result.FrontGap = FMath::Max(Result.FrontGap,S.Support.FrontGap);
                    const FVector Axle = S.Position + FRotator(S.Support.Pitch,S.Yaw,0).Vector() * BikeContact::HalfBase;
                    Result.Drift = FMath::Max(Result.Drift,FVector::Dist2D(Axle,S.Impact.FrontAxle));
                }
                else if (!Result.Settled) Result.Settled = Tick;
            }
        }
        Result.Last = Bike.GetState();
        return Result;
    };
    const auto Probe = [&](double X, double Distance, double Offset, EImpact Expected)
    {
        const auto R = Run(X,Distance,Offset,60);
        const auto& S = R.Last;
        AddInfo(FString::Printf(TEXT("Impact x%.0f d%.0f type %d slope %.2f normal %.2f km/h load %.2f peak %.2f rear %.2f cm front %.3f drift %.3f steps %llu-%llu separation %.1f cm"),
            X, Distance,int32(S.Impact.Kind),S.Impact.SlopeAngle,S.Impact.NormalSpeed*.036,S.Impact.Load,S.Impact.Peak,
            R.Gap,R.FrontGap,R.Drift,R.First,R.Settled,S.IsDown() ? FVector::Dist2D(S.Position,S.Recovery.Rider) : 0.));
        TestTrue(TEXT("Only one expected impact"), R.First && R.First == S.Impact.Step && S.Impact.Kind == Expected);
        if (Expected == EImpact::RearLift)
        {
            TestTrue(TEXT("Axle remains planted, tail rises and returns"),R.FrontGap < .02 && R.Drift < .1 && R.Gap > 5.
                && S.Support.RearGap < .02 && S.Support.FrontGap < .02 && !S.IsDown() && R.Settled > R.First);
        }
        return R;
    };
    const auto Tap = Probe(0,129,0,EImpact::Tap);
    TestTrue(TEXT("Tap keeps both wheels"),!Tap.Last.IsDown() && Tap.Gap == 0.);
    const auto Lift = Probe(0,235,0,EImpact::RearLift);
    const auto Scrape = Probe(0,560,-35,EImpact::Scrape);
    TestTrue(TEXT("Glancing contact preserves motion"),Scrape.Last.Position.Y > -170. && Scrape.Last.Speed > 150.);
    const auto Down = Probe(1150,235,0,EImpact::RearLift);
    const auto Up = Probe(12300,385,0,EImpact::RearLift);
    TestTrue(TEXT("Ascending, level and descending lift differ"), Up.Gap < Lift.Gap && Lift.Gap < Down.Gap);
    const auto Fall = Probe(0,650,0,EImpact::Fall);
    const auto Hard = Probe(1150,1560,0,EImpact::Ejection);
    TestTrue(TEXT("High impact carries beyond obstacle, ordinary fall stays short"),
        Fall.Last.IsDown() && Fall.Last.Recovery.Rider.X < Fall.Last.Position.X
        && Hard.Last.IsDown() && Hard.Last.Recovery.Rider.X > Hard.Last.Position.X + 300.);
    for (int32 Rate : {30,144})
    {
        const auto Replay = Run(0,235,0,Rate);
        TestTrue(TEXT("Identical lift timing and height"), Replay.First == Lift.First
            && Replay.Settled == Lift.Settled && Replay.Gap == Lift.Gap);
    }
    // Continued pedaling cannot create new impact events against the same post.
    FBikeSimulation Held;
    Held.Start(0.,FVector::ZeroVector);
    Held.Enqueue({0.,ERideAction::Pedal,1});
    Held.Enqueue({2.1,ERideAction::SteerRight,1});
    FBikeSimulation* Single[] = {&Held};
    const FRideCapsule Post[] = {{FVector(235,0,0),FVector(235,0,340),15,true}};
    for (int32 Step=1; Step<=420; ++Step)
    {
        Held.AdvanceTo(Step * FBikeSimulation::Step, FRideTuning{});
        FBikeInteractions::Resolve(Single,Post);
        if (Step == 250)
            TestTrue(TEXT("Pedaling against the trunk cannot replay the bounce"),
                Held.GetState().Impact.Step == Lift.First && Held.GetState().Support.RearGap < .02);
    }
    TestTrue(TEXT("Turn clear after a stop"), !Held.GetState().IsDown() && Held.GetState().Position.Y > 50.);
    const double Angle = FMath::DegreesToRadians(15.);
    TestTrue(TEXT("Equal closing speed, opposite slopes and posture"),
        FImpact::FrontLoad(420.,-Angle,0.) > FRideTuning{}.ObstacleFallSpeed
        && FImpact::FrontLoad(420.,Angle,0.) < 420.
        && FImpact::FrontLoad(420.,-Angle,1.) < FRideTuning{}.ObstacleFallSpeed);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeMountTest, "RidgeRide.Bike.Mount",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeMountTest::RunTest(const FString& Parameters)
{
    for (double X : {0.,1150.,12450.})
    {
        const FVector P(X,-190,0);
        const auto Support = BikeContact::Ground(P,0.,0.,0.);
        const FVector Pivot(0,0,BikeContact::Radius);
        const FRotator Rot(Support.Pitch,0,Support.Roll);
        const FTransform Frame(Rot,P + FVector(0,0,Support.Height) + Pivot - Rot.RotateVector(Pivot));
        const FVector Stand(X+11,-246,RideSurface::Sample(X+11,-246).Height);
        double MaxReach = 0., Low = 999.;
        bool bSupport = true;
        for (int32 Tick = 0; Tick <= 120; ++Tick)
        {
            const auto Pose = BikeMount::Pose(Frame,Stand,0,Tick/120.);
            const FVector Right = Frame.InverseTransformPosition(Pose.Right);
            if (Tick <= 31) bSupport &= Pose.Right.Equals(BikeMount::Planted(Stand,0,1),.001);
            if (Tick >= 32) bSupport &= Pose.Left.Equals(Frame.TransformPosition(BikeMount::Pedal(-1)),.001);
            if (FMath::Abs(Right.Y) < 15.) Low = FMath::Min(Low, Right.Z - BikeMount::Seat().Z);
            MaxReach = FMath::Max(MaxReach,FVector::Dist(Pose.Hip + FVector(0,11,0),Pose.Right));
            MaxReach = FMath::Max(MaxReach,FVector::Dist(Pose.Hip - FVector(0,11,0),Pose.Left));
        }
        const auto End = BikeMount::Pose(Frame,Stand,0,1.);
        AddInfo(FString::Printf(TEXT("Mount x%.0f seat margin %.2f cm reach %.2f cm"),X,Low,MaxReach));
        TestTrue(TEXT("Planted foot, high crossing and both pedals"),bSupport && Low > 17. && Low < 100.
            && End.Right.Equals(Frame.TransformPosition(BikeMount::Pedal(1)),.001)
            && End.Left.Equals(Frame.TransformPosition(BikeMount::Pedal(-1)),.001)
            && MaxReach <= 86.);
    }
    return true;
}
#endif
