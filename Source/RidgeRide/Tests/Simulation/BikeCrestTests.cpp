#if WITH_DEV_AUTOMATION_TESTS
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/RideSurface.h"
#include "Tests/World/RideLabFixture.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeCrestTest, "RidgeRide.Bike.NaturalCrest",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeCrestTest::RunTest(const FString& Parameters)
{
    const FRideTuning Tuning;
    for (ERideRig Rig : {ERideRig::Bike, ERideRig::Board, ERideRig::Skis})
    {
        FBikeSimulation Sim;
        Sim.Start(0., FVector::ZeroVector, Rig, Rig != ERideRig::Bike);
        Sim.Enqueue({0., ERideAction::Pedal, 1.f});
        double Gap = 0., Speed = 0., Rise = 0., GravityError = 0., LastVz = 0.;
        bool bDownhillGlide = false, bFlatFlight = false;
        uint64 Launch = 0, Land = 0;
        for (int32 I = 1; I <= 1800; ++I)
        {
            Sim.AdvanceTo(I * FBikeSimulation::Step, Tuning);
            const auto& S = Sim.GetState();
            if (S.Position.X > 11000. && S.Position.X < 12000. && !S.bGrounded) bFlatFlight = true;
            if (S.Position.X >= 4000. && S.Position.X < 4200. && !S.bGrounded)
                bDownhillGlide = S.VerticalSpeed < 0.;
            if (!S.bGrounded && S.Position.X >= RideLab::EntryLip - 100. && !S.IsDown())
            {
                if (!Launch)
                {
                    Launch = S.TakeoffStep;
                    Speed = S.Speed;
                    Rise = S.VerticalSpeed + Tuning.Gravity * FBikeSimulation::Step;
                }
                else GravityError = FMath::Max(GravityError, FMath::Abs(S.VerticalSpeed - LastVz + Tuning.Gravity * FBikeSimulation::Step));
                LastVz = S.VerticalSpeed;
                Gap = FMath::Max(Gap, S.Position.Z - S.Support.Height);
            }
            if (Launch && S.LandingStep >= Launch)
            {
                Land = S.LandingStep;
                break;
            }
        }
        const auto& End = Sim.GetState();
        AddInfo(FString::Printf(TEXT("Crest rig %d speed %.2f km/h rise %.2f m/s steps %llu-%llu air %.3f s gap %.2f m X %.1f m exit %.2f km/h"),
            int(Rig), Speed*.036, Rise*.01, Launch, Land, (double(Land)-Launch)*FBikeSimulation::Step, Gap*.01, End.Position.X*.01, End.Speed*.036));
        TestFalse(TEXT("Flat run-in stays supported at speed"), bFlatFlight);
        TestTrue(TEXT("Pedal alone clears the ramp and returns to support"), Launch && Land > Launch + 60 && Gap > 50. && End.bGrounded && !End.IsDown() && !End.SnowRecovery);
        TestTrue(TEXT("No pop impulse, outgoing tangent and normal gravity"), Speed > 0. && FMath::Abs(Rise - Speed*RideLab::EntryGrade) < .1 && GravityError < .001);
        if (Rig != ERideRig::Bike) continue;
        TestTrue(TEXT("Steepening descent releases without an upward kick"), bDownhillGlide);
        for (int32 Hz : {30,60,144,327})
        {
            FBikeSimulation Replay;
            Replay.Start(0., FVector::ZeroVector);
            Replay.Enqueue({0., ERideAction::Pedal, 1.f});
            for (int32 Frame=1; Frame<=12*Hz; ++Frame) Replay.AdvanceTo(double(Frame)/Hz,Tuning);
            TestTrue(TEXT("Render cadence preserves launch and landing"), Replay.GetState().TakeoffStep == Launch && Replay.GetState().LandingStep == Land);
        }
    }
    for (double Y : {-190.,190.})
    {
        FBikeSimulation Seat;
        Seat.Start(0., FVector(0.,Y,0.));
        Seat.Enqueue({0.,ERideAction::Pedal,1.f});
        double Gap = 0.;
        for (int32 I=1; I<=1440; ++I)
        {
            Seat.AdvanceTo(I*FBikeSimulation::Step,Tuning);
            const auto& S = Seat.GetState();
            if (!S.bGrounded && S.Position.X > RideLab::EntryLip) Gap = FMath::Max(Gap, S.Position.Z-S.Support.Height);
        }
        const auto& S = Seat.GetState();
        AddInfo(FString::Printf(TEXT("Crest seat %.0f launch %llu land %llu gap %.2f m crash %llu"), Y, S.TakeoffStep, S.LandingStep, Gap*.01, S.CrashStep));
        TestTrue(TEXT("Default lane clears the crest and rides away"), Gap > 100. && S.bGrounded && !S.CrashStep && S.Speed > 0.);
    }
    FBikeSimulation Crawl;
    Crawl.Start(0., FVector(RideLab::EntryLip - 250.,0.,0.));
    Crawl.Enqueue({0., ERideAction::Pedal, 1.f});
    for (int32 I=1; I<=270; ++I) Crawl.AdvanceTo(I*FBikeSimulation::Step,Tuning);
    TestTrue(TEXT("Slow crest keeps contact"), Crawl.GetState().Position.X > RideLab::EntryLip && !Crawl.GetState().TakeoffStep);
    return true;
}
#endif
