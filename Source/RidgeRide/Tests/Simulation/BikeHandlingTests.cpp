#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/RideSurface.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Player/Camera/RideCamera.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideHandlingTest,"RidgeRide.Bike.PadAndHill",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideHandlingTest::RunTest(const FString& Parameters)
{
    using A = ERideAction;
    FRideTuning T;
    FBikeSimulation Sim;
    const auto& S = Sim.GetState();
    Sim.Start(0.,FVector::ZeroVector);
    Sim.Enqueue({0.,A::Pedal,1});
    Sim.AdvanceTo(.5,T);
    const double Seated = S.Speed;
    TestTrue(TEXT("RT seated with full energy"),S.bDriving && S.Stand==0. && S.Energy==1.);
    Sim.Start(0.,FVector::ZeroVector);
    Sim.Enqueue({0.,A::PadBottom,1});
    Sim.AdvanceTo(.5,T);
    const double Burn = S.Energy;
    TestTrue(TEXT("A alone drives faster"),S.bDriving && S.Stand==1. && Burn<1. && S.Speed>Seated);
    Sim.Enqueue({.501,A::Pedal,1});
    Sim.Enqueue({.501,A::PadBottom,0});
    Sim.AdvanceTo(.85,T);
    TestTrue(TEXT("RT takes over without drain or jump"),S.bDriving && S.Stand==0. && S.Energy==Burn && !S.TakeoffStep);
    Sim.Enqueue({.86,A::PadTop,1});
    Sim.AdvanceTo(1.2,T);
    TestTrue(TEXT("Y coasts low and recovers"),!S.bDriving && S.bTucked && S.WeightShift<-.9 && S.Energy>Burn);
    Sim.Enqueue({1.21,A::PadTop,0});
    Sim.Enqueue({1.21,A::Jump,1});
    Sim.Enqueue({1.58,A::Jump,0});
    Sim.Enqueue({1.62,A::PadRight,1});
    Sim.Enqueue({1.63,A::PadTop,1});
    Sim.AdvanceTo(1.75,T);
    TestTrue(TEXT("Face buttons cannot auto-cast"),!S.bGrounded && !S.TrickFrames && !S.AttackWindup);
    Sim.Enqueue({1.76,A::PadTop,0});
    Sim.Enqueue({1.78,A::PadJump,1});
    Sim.Enqueue({1.80,A::PadPedal,1});
    Sim.Enqueue({1.82,A::PadJump,0});
    Sim.Enqueue({1.83,A::PadPedal,0});
    Sim.AdvanceTo(1.9,T);
    TestTrue(TEXT("LB plus RT gives Nac Nac"),S.TrickFrames && S.Move().Id==EAirMove::Nac);
    Sim.AdvanceTo(2.7,T);
    TestTrue(TEXT("Air key cannot latch a ground tuck"),!S.bTucked);
    Sim.Start(0.,FVector(12325,0,0));
    T.PedalAcceleration=150.;
    Sim.Enqueue({0.,A::Pedal,1});
    Sim.AdvanceTo(.5,T);
    TestTrue(TEXT("Underpowered uphill holds"),S.bHillHold && S.Speed==0. && !S.bDriving);
    Sim.Enqueue({.51,A::SteerRight,1});
    Sim.AdvanceTo(1.5,T);
    Sim.AdvanceTo(2.5,T);
    TestTrue(TEXT("Turn across slope and leave under power"),!S.bHillHold && S.Speed>12. && S.Yaw>45.);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideTouchdownTest,"RidgeRide.Bike.CleanLanding",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideTouchdownTest::RunTest(const FString& Parameters)
{
    auto Ride = [](int32 Hz, double Bonus, bool Tilt)
    {
        FRideTuning T;
        T.CleanSpeedGain = Bonus;
        FBikeSimulation Sim;
        Sim.Start(0.,FVector::ZeroVector);
        Sim.Enqueue({0.,ERideAction::Pedal,1});
        if (Tilt) Sim.Enqueue({9.,ERideAction::Weight,.15f});
        for (int32 I=1; I<=11*Hz; ++I) Sim.AdvanceTo(double(I)/Hz,T);
        return Sim.GetState();
    };
    const auto Ref = Ride(120,280.,false);
    const auto Off = Ride(120,0.,false);
    const auto Tilt = Ride(120,280.,true);
    AddInfo(FString::Printf(TEXT("Clean step %llu gap %.2f m speed gain %.2f km/h tilted failure %llu"),
        Ref.PerfectStep,Ref.FlightGap*.01,(Ref.Speed-Off.Speed)*.036,Tilt.CrashStep));
    TestTrue(TEXT("High, aligned touchdown rewards once"),Ref.PerfectStep && Ref.PerfectStep==Ref.LandingStep &&
        Ref.LandingBoost>0. && Ref.Speed>Off.Speed+150. && Ref.FlightGap>=FRideTuning{}.CleanDrop);
    TestTrue(TEXT("A tilted touchdown cannot earn a boost"),Tilt.LandingStep && !Tilt.CrashStep && !Tilt.PerfectStep && !Tilt.LandingBoost);
    for (int32 Hz : {30,60,144,317})
    {
        const auto Replay = Ride(Hz,280.,false);
        TestTrue(TEXT("Same bonus at every cadence"),Ref.Position==Replay.Position && Ref.PerfectStep==Replay.PerfectStep && Ref.Speed==Replay.Speed);
    }
    FBikeSimulation Flat;
    Flat.Start(0.,FVector(-1000.,0.,0.));
    Flat.Enqueue({0.,ERideAction::Pedal,1});
    Flat.Enqueue({.25,ERideAction::Jump,1});
    Flat.Enqueue({.6,ERideAction::Jump,0});
    Flat.AdvanceTo(1.,FRideTuning{});
    Flat.AdvanceTo(2.,FRideTuning{});
    TestTrue(TEXT("Small hop earns nothing"),Flat.GetState().LandingStep && !Flat.GetState().PerfectStep);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideBankTest,"RidgeRide.Bike.BankClearance",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideBankTest::RunTest(const FString& Parameters)
{
    double Closest = 1.e6;
    for (double X : {800.,3800.,12700.,13000.})
    for (double Y : {-1600.,0.,1600.})
    for (int32 Yaw=0; Yaw<360; Yaw+=10)
    for (double Distance : {300.,550.,900.})
    for (double Pitch : {-75.,-15.,10.,30.})
    {
        const FVector Focus(X,Y,RideSurface::Sample(X,Y).Height+80.);
        const FVector Arm = RideCamera::ClearArm(Focus,FRotator(Pitch,Yaw,0.).Vector()*-Distance);
        for (int32 I=1; I<=128; ++I)
        {
            const FVector P = Focus + Arm*(I/128.);
            Closest = FMath::Min(Closest,P.Z-RideSurface::Sample(P.X,P.Y).Height);
        }
    }
    AddInfo(FString::Printf(TEXT("Camera minimum clearance %.2f cm"),Closest));
    TestTrue(TEXT("Camera and line of sight clear the bank"),Closest>35.);
    const FVector Bank(5000., 0., RideSurface::Sample(5000., 0.).Height);
    const double Downhill = RideCamera::TerrainGrade(Bank, 0.);
    const double Across = RideCamera::TerrainGrade(Bank, 90.);
    const double Uphill = RideCamera::TerrainGrade(Bank, 180.);
    TestTrue(TEXT("Orbit samples the slope in view, including uphill"),
        Downhill < Across - 8. && Across < Uphill - 8.);
    FRideTuning T;
    T.SteepGrade=.2;
    FBikeSimulation Sim;
    Sim.Start(0.,FVector(1600.,0.,0.));
    Sim.Enqueue({.01,ERideAction::PreviewFall,1});
    double Gap=0.,Travel=0.;
    const auto& S = Sim.GetState();
    for (int32 I=1; I<=240; ++I)
    {
        Sim.AdvanceTo(I*Sim.Step,T);
        if (!S.IsDown()) continue;
        Gap=FMath::Max(Gap,FVector::Dist(S.Recovery.Rider,S.Position));
        Travel=FMath::Max(Travel,FVector::Dist(S.Position,S.Recovery.Origin));
    }
    AddInfo(FString::Printf(TEXT("Steep %d phase %d gap %.2f travel %.2f"), S.Recovery.bSteep,int(S.Recovery.Phase),Gap,Travel));
    TestTrue(TEXT("Steep assistance bounds the fall, still waits for input"),S.Recovery.bSteep &&
        S.Recovery.Phase==ERecovery::Running && Gap <= T.SeparationLimit+.01 && Travel<=T.SlideLimit+4.);
    Sim.Enqueue({2.01,ERideAction::Pedal,1});
    Sim.AdvanceTo(3.,T);
    TestTrue(TEXT("Running toward bike captures it"),S.Recovery.PickupStep>240);
    return true;
}
#endif
