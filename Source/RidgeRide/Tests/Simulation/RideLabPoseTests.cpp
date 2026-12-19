#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/RideSurface.h"
#include "Misc/AutomationTest.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Vehicles/Bike/BikeMount.h"
#include "Tests/World/RideLabFixture.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabPoseTest, "RidgeLab.Pose",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabPoseTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Launch with --scene RideLab"), RideLab::Active())) return false;

    double Lowest = MAX_dbl;
    double Highest = 0.;
    const double Steep = RideLab::FirstStraight + 3. * RideLab::StraightSpacing;
    for (double X : {RideLab::FirstStraight, Steep + 500., Steep + RideLab::TimedLength - 2.,
                     Steep + RideLab::TimedLength + 2.})
    for (int32 Yaw = 0; Yaw < 360; Yaw += 15)
    for (int32 Side : {-1,1})
    {
        const FVector Target = BikeMount::Planted(FVector(X,-190.,0.),Yaw,Side);
        const FQuat Rotation = BikeMount::GroundRotation(Target,FRotator(0,Yaw,0).Vector());
        const FVector Boot = BikeMount::ClearSole(Target,Rotation);
        double Nearest = MAX_dbl;
        for (double Toe : {-13.,13.})
        for (double Edge : {-6.5,6.5})
        {
            const FVector P = Boot + Rotation.RotateVector(FVector(Toe,Edge,-5.));
            Nearest = FMath::Min(Nearest,P.Z - RideSurface::Sample(P.X,P.Y).Height);
        }
        Lowest = FMath::Min(Lowest,Nearest);
        Highest = FMath::Max(Highest,Nearest);
    }
    AddInfo(FString::Printf(TEXT("Planted sole gap %.3f to %.3f cm"),Lowest,Highest));
    TestTrue(TEXT("Both boots clear slopes and runout seams without floating"),Lowest >= -.001 && Highest <= 1.001);

    FBikeSimulation Bike;
    FRideTuning Tuning;
    Bike.Start(0.,FVector(RideLab::FirstStraight + 500.,-190.,0.));
    Bike.Enqueue({.01,ERideAction::PreviewHelmet,1});
    Bike.Enqueue({2.,ERideAction::Pedal,1});
    double PeakChange = 0.;
    double EntryGait = 0.;
    for (int32 Step = 1; Step <= 600; ++Step)
    {
        Bike.AdvanceTo(Step * FBikeSimulation::Step,Tuning);
        const FRecovery& From = Bike.GetPreviousState().Recovery;
        const FRecovery& To = Bike.GetState().Recovery;
        if (To.Phase != ERecovery::Lifting) continue;
        if (From.Phase == ERecovery::Running) EntryGait = To.Gait;
        PeakChange = FMath::Max(PeakChange,FMath::Abs(To.Gait-From.Gait));
    }
    AddInfo(FString::Printf(TEXT("Pickup gait %.3f, peak change per step %.3f"),EntryGait,PeakChange));
    TestTrue(TEXT("Run blends into pickup then remount"),EntryGait > .9 && PeakChange > 0. &&
        PeakChange <= 10. * FBikeSimulation::Step + 1.e-6 && Bike.GetState().Recovery.MountedStep > 0);

    const FVector Stop(RideLab::End - 65.,0.,RideSurface::Sample(RideLab::End - 65.,0.).Height);
    for (int32 Hz : {30,60,144,317})
    {
        Bike.Start(0.,Stop);
        Bike.Enqueue({0.,ERideAction::Pedal,1});
        Bike.Enqueue({.5,ERideAction::SteerRight,1});
        Bike.Enqueue({2.2,ERideAction::SteerRight,0});
        double PeakRate = 0.;
        FVector Previous = Stop + BikeMount::Pedal(-1);
        for (int32 Frame = 1; Frame <= 3 * Hz; ++Frame)
        {
            Bike.AdvanceTo(double(Frame) / Hz,Tuning);
            const double Alpha = FMath::Lerp(Bike.GetPreviousState().FootPlant,
                Bike.GetState().FootPlant,Bike.GetBlend());
            // Isolate the boot path from bike translation and crank rotation.
            FVector Foot = Stop + BikeMount::Pedal(-1);
            FQuat Rotation = FQuat::Identity;
            BikeMount::BalanceFoot(Stop,0.,Alpha,Foot,Rotation);
            PeakRate = FMath::Max(PeakRate,FVector::Dist(Foot,Previous) * Hz);
            if (Frame == Hz / 3)
                TestTrue(TEXT("Support foot clears the pedal and reaches ground"),
                    FMath::IsNearlyEqual(Foot.Z - Stop.Z,6.) && Foot.Y < -30.);
            Previous = Foot;
        }
        AddInfo(FString::Printf(TEXT("%d FPS support foot peak speed %.2f cm/s"),Hz,PeakRate));
        TestTrue(TEXT("Left boot steps smoothly down and back onto pedal"),
            PeakRate > 0. && PeakRate < 500. && Previous.Equals(Stop + BikeMount::Pedal(-1),.001));
    }
    Bike.Start(0.,Stop);
    Bike.Enqueue({0.,ERideAction::Pedal,1});
    Bike.AdvanceTo(5. * Bike.Step,Tuning);
    const double Partial = Bike.GetState().FootPlant;
    Bike.Enqueue({15.5 * Bike.Step,ERideAction::Rewind,1});
    Bike.AdvanceTo(20. * Bike.Step,Tuning);
    TestTrue(TEXT("Rewind restores partial support step"),Partial > 0. && Partial < 1.
        && Bike.GetState().FootPlant == Partial);
    return true;
}
#endif
