#include "Simulation/Common/SurfaceResponse.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/OpenMountain.h"
#include "Tests/World/MountainRideInput.h"
#include "Launch/RidgeLaunch.h"
#include "World/Trails/MountainTrails.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainPaceTest,"Alpes.Pace",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainPaceTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    if (!RideSurface::Mountain()) return false;
    const FRideTuning Tuning;
    for (double Offset : {0., -1600., 1600.})
    {
        FBikeSimulation Sim;
        const FVector Start=MountainMap::Start(Offset);
        Sim.Start(0.,Start);
        Sim.Enqueue({.001,ERideAction::Pedal,1.f});
        int32 Fast=0,Steps=0;
        double Peak=0.;
        for (int32 I=1; I<=7200; ++I)
        {
            Sim.AdvanceTo(I*FBikeSimulation::Step,Tuning);
            const auto& S=Sim.GetState();
            ++Steps;
            if (S.SpeedCap>0. && S.Speed>=.95*S.SpeedCap) ++Fast;
            Peak=FMath::Max(Peak,S.Speed);
            if (S.Position.X>=Start.X+37500. || S.IsDown()) break;
        }
        AddInfo(FString::Printf(TEXT("Pace Y=%.1fm X=%.1fm time=%.2fs peak=%.1fkm/h nearCap=%.2f%%"),
            Offset*.01,(Sim.GetState().Position.X-Start.X)*.01,Steps/120.,Peak*.036,100.*Fast/Steps));
    }
    if (!TestTrue(TEXT("Requires paired trails"),MountainMap::Trails().Active())) return false;
    // Same start and reunion plane for three lines. Let the bicycle accelerate
    // freely. No braking, top speed overrides, resets or forced jumps.
    const FVector Start=MountainMap::Start(0.);
    const auto Line=MountainMap::Guide();
    const double Entry=Line[10].X-Start.X, Exit=Line[51].X-Start.X;
    const auto& Objects=MountainMap::Trails().Objects;
    const auto* Crate=Objects.FindByPredicate([](const auto& O){return O.Kind==MountainMap::EObject::Crate;});
    if (!Crate || Objects.Num()<4) return false;
    const double Gate=Objects[3].B.X-Start.X;
    {
        using Kind=MountainMap::EObject;
        MountainMap::FTrails Fixture;
        Fixture.Local.FindOrAdd(FIntPoint(0,0)).Add(0);
        Fixture.Objects.Add({Kind::Log,FVector(500.,200.,0.),FVector(500.,600.,0.),58.});
        for (auto K : {Kind::Log,Kind::Rock,Kind::Ice,Kind::Crate,Kind::Root,Kind::Tape})
        {
            Fixture.Objects[0].Kind=K;
            for (int32 I=0;I<4;++I)
            {
                FRideState S;
                S.Position=FVector(482.,400.,I==3 ? 90. : 0.);
                S.bGrounded=I!=3;
                S.Speed=I==1 ? 320. : 2700.;
                S.TravelYaw=I==2 ? 79. : 0.;
                const FRideState Before=S;
                const FVector N=SurfaceResponse::Contact(S,Before,{Fixture.Objects,Fixture.NearbyFeatures(S.Position)});
                TestEqual(TEXT("Only fast direct strikes reach the impact solver"),!N.IsZero(),
                    I==0 && K!=Kind::Tape && K!=Kind::Root);
                TestEqual(TEXT("Full clearance is clean"),S.TrailHits,I==3 ? 0 : 1);
                if (N.IsZero() && I!=3) TestTrue(TEXT("Soft contact reduces speed"),S.Speed<Before.Speed);
                const auto After=S;
                TestTrue(TEXT("Continuous contact counts once"),SurfaceResponse::Contact(S,After,{Fixture.Objects,Fixture.NearbyFeatures(S.Position)}).IsZero() &&
                    S.TrailHits==After.TrailHits && S.Speed==After.Speed);
            }
        }
    }
    TArray<double> Times;
    for (int32 Run=0;Run<5;++Run)
    {
        FBikeSimulation Sim;
        Sim.Start(0.,Start);
        Sim.Enqueue({.001,ERideAction::Pedal,1.f});
        TArray<FBikeSimulation*> Bikes{&Sim};
        TArray<FRideCapsule> Local;
        int32 Fast=0,Steps=0,TrailSteps=0;
        bool Held=false,Jumped=false,Crashed=false;
        for (int32 I=1;I<=7200;++I)
        {
            const auto& S=Sim.GetState();
            const double X=S.Position.X-Start.X, Time=I*FBikeSimulation::Step;
            if (S.IsDown())
            {
                Crashed=true;
                MountainRideInput::Recover(Sim,Time);
            }
            else if (I%3==1)
            {
                if (Crashed)
                {
                    Sim.Enqueue({Time,ERideAction::Pedal,1.f});
                    Sim.Enqueue({Time,ERideAction::Brake,0.f});
                }
                const double Look=1020.;
                const double Frac=FMath::Clamp((X+Look-Entry)/(Exit-Entry),0.,1.);
                const double MainY=200.*FMath::Sin(UE_DOUBLE_PI*FMath::Clamp((X+Look-14100.)/12900.,0.,1.));
                const double Y=Run==0 ? MainY : Run==3 ? -1600.*FMath::Sin(UE_DOUBLE_PI*FMath::Clamp((X+Look)/27000.,0.,1.))
                    : Run==4 ? MainY : 1900.*FMath::Sin(UE_DOUBLE_PI*Frac);
                const double Heading=FMath::RadiansToDegrees(FMath::Atan2(Y+Start.Y-S.Position.Y,Look));
                Sim.Enqueue({Time,ERideAction::Steer,float(FMath::Clamp((Heading-S.Yaw)/10.,-1.,1.))});
            }
            if (Run==2 || Run==4)
            {
                const double JumpX=Run==2 ? Gate : Crate->A.X-Start.X;
                if (!Held && X>JumpX-2800.) { Sim.Enqueue({Time,ERideAction::Jump,1.f}); Held=true; }
                if (!Jumped && X>JumpX-(Run==4 ? 680. : 1000.))
                {
                    AddInfo(FString::Printf(TEXT("Fork %d jump release %.1f km/h, charge %.2f, ground %d"),Run,S.Speed*.036,S.JumpCharge,int32(S.bGrounded)));
                    Sim.Enqueue({Time,ERideAction::Jump,0.f});
                    Jumped=true;
                }
            }
            Sim.AdvanceTo(Time,Tuning);
            Local.Reset();
            MountainMap::Nearby(S.Position,Local);
            FBikeInteractions::Resolve(Bikes,Local);
            ++Steps;
            if (S.SpeedCap>0. && S.Speed>=.95*S.SpeedCap) ++Fast;
            if (MountainMap::Trails().Material(S.Position)==MountainMap::ESurface::Trail) ++TrailSteps;
            if (S.Position.X>=Start.X+27000.) break;
        }
        const auto& Final=Sim.GetState();
        Times.Add(Steps/120.);
        AddInfo(FString::Printf(TEXT("Fork %d: %.2fs at %.1fm nearCap %.1f%% hits %d trail steps %d down %d"),
            Run,Steps/120.,(Final.Position.X-Start.X)*.01,100.*Fast/Steps,Final.TrailHits,TrailSteps,int32(Final.IsDown())));
        TestTrue(TEXT("Reached reunion"),Final.Position.X>=Start.X+27000.);
        TestEqual(TEXT("Only the head-on crate hit causes a fall"),Crashed,Run==0);
        if (Run==1 || Run==2) TestTrue(TEXT("Rode narrow track"),TrailSteps>240);
        if (Run==1) TestEqual(TEXT("One penalty on tape"),Final.TrailHits,1);
        if (Run==2) TestEqual(TEXT("Cleared tape"),Final.TrailHits,0);
        if (Run==4) TestTrue(TEXT("Cleared crate"),Final.TrailHits<2);
    }
    TestTrue(TEXT("Road beats unprepared ground"),Times[4]<Times[3]);
    TestTrue(TEXT("Clearing tape beats hitting tape"),Times[2]<Times[1]);
    TestTrue(TEXT("Clearing first box pays off"),Times[4]<Times[0]);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainForkTest,"Alpes.Forks",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainForkTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    if (!RideSurface::Mountain() || !MountainMap::Trails().Active()) return false;
    const auto& Roads=MountainMap::Trails();
    const auto Path=MountainMap::Guide();
    if (!TestEqual(TEXT("Baked forks"),Roads.Forks.Num(),12)) return false;
    const FRideTuning Tune;
    for (const auto& Pair : Roads.Forks)
    {
        // Start from rest at the fork. The timed run in Pace covers the
        // curved tutorial line. Follow each straight cut through to its end.
        if (Pair.X==10) continue;
        const FVector2D Origin=Path[Pair.X], End=Path[Pair.Y];
        const FVector2D Axis=(End-Origin).GetSafeNormal();
        FBikeSimulation Bike;
        Bike.Start(0.,FVector(Origin,RideSurface::Sample(Origin.X,Origin.Y).Height));
        TArray<FBikeSimulation*> Bikes{&Bike};
        TArray<FRideCapsule> Local;
        int32 OnTrail=0;
        bool Arrived=false;
        const auto& S=Bike.GetState();
        for (int32 I=1;I<10800;++I)
        {
            const double Time=I*FBikeSimulation::Step;
            const FVector2D P(S.Position);
            if ((P-End).Size()<600.) { Arrived=true; break; }
            if (I%3==1)
            {
                const FVector2D Aim=Origin+Axis*(((P-Origin)|Axis)+630.)-P;
                const double Yaw=FVector(Aim,0.).Rotation().Yaw;
                const double Error=FMath::FindDeltaAngleDegrees(S.Yaw,Yaw);
                const double Speed=FMath::Abs(Error)>15. ? 350. : 1350.;
                Bike.Enqueue({Time,ERideAction::Steer,float(FMath::Clamp(Error/11.,-1.,1.))});
                Bike.Enqueue({Time,ERideAction::Brake,S.Speed>Speed+60. ? 1.f : 0.f});
                Bike.Enqueue({Time,ERideAction::Pedal,S.Speed<Speed ? 1.f : 0.f});
            }
            Bike.AdvanceTo(Time,Tune);
            Local.Reset();
            MountainMap::Nearby(S.Position,Local);
            FBikeInteractions::Resolve(Bikes,Local);
            if (S.IsDown()) break;
            if (Roads.Material(S.Position)==MountainMap::ESurface::Trail) ++OnTrail;
        }
        AddInfo(FString::Printf(TEXT("Fork %d: trail steps %d, hits %d, remaining %.1f m"),
            Pair.X,OnTrail,S.TrailHits,(End-FVector2D(S.Position)).Size()*.01));
        TestTrue(FString::Printf(TEXT("Traverse fork %d"),Pair.X),Arrived && OnTrail>600 && S.TrailHits==1);
    }
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainTimberTest,"Alpes.Timber",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainTimberTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    if (!TestTrue(TEXT("Requires woodland spawn"),FRidgeLaunch::Get().At(TEXT("Forest")) || FRidgeLaunch::Get().At(TEXT("Wild")))) return false;
    if (!RideSurface::Mountain()) return false;
    const auto& Roads=MountainMap::Trails();
    const FVector Start=MountainMap::Start(0.);
    const FVector Fwd=FRotator(0,MountainMap::StartYaw(),0).Vector();
    const MountainMap::FFeature* Log=nullptr;
    TArray<FRideCapsule> Local;
    for (const auto& O : Roads.Objects)
    {
        const FVector C=(O.A+O.B)*.5;
        if (O.Solid())
        {
            Local.Reset();
            Roads.Solids(C,Local);
            TestTrue(TEXT("Physical obstruction near visual centre"),Local.ContainsByPredicate(
                [C](const FRideCapsule& T){return T.bSolid && FVector::Dist2D(T.Start,C)<=T.Radius;}));
        }
        if (O.Kind==MountainMap::EObject::Log && ((C-Start)|Fwd)>5500. && FVector::Dist2D(C,Start)<8450.)
            Log=&O;
    }
    if (!TestNotNull(TEXT("Fallen tree ahead of spawn"),Log)) return false;
    const FRideTuning Tuning;
    const double ReleaseMetres[]={0.,7.,0.,5.8,8.};
    double Times[5]{};
    for (int32 Run=0;Run<UE_ARRAY_COUNT(ReleaseMetres);++Run)
    {
        FBikeSimulation Bike;
        Bike.Start(0.,Start);
        Bike.Enqueue({.001,ERideAction::Pedal,1.f});
        TArray<FBikeSimulation*> Bikes{&Bike};
        const FVector Aim=Run==2 ? Log->B+(Log->B-Log->A).GetSafeNormal2D()*176. : FMath::Lerp(Log->A,Log->B,.65);
        const FVector Line=(Aim-Start).GetSafeNormal2D();
        bool Held=false, Released=false;
        const auto& S=Bike.GetState();
        for (int32 Step=1;Step<1800;++Step)
        {
            const double Time=Step*FBikeSimulation::Step;
            const double Dist=(Aim-S.Position)|Line;
            const FVector Target=Aim+Line*(800.-Dist)-S.Position;
            const double Error=FMath::FindDeltaAngleDegrees(S.Yaw,Target.Rotation().Yaw);
            Bike.Enqueue({Time,ERideAction::Steer,float(FMath::Clamp(Error/12.,-1.,1.))});
            const bool JumpLine=ReleaseMetres[Run]>0.;
            if (JumpLine && Dist<2150. && !Held) { Bike.Enqueue({Time,ERideAction::Jump,1.f}); Held=true; }
            if (JumpLine && Dist<ReleaseMetres[Run]*100. && !Released)
            {
                AddInfo(FString::Printf(TEXT("Timber jump release %.1f km/h, charge %.2f, ground %d"),S.Speed*.036,S.JumpCharge,int32(S.bGrounded)));
                Bike.Enqueue({Time,ERideAction::Jump,0.f});
                Released=true;
            }
            Bike.AdvanceTo(Time,Tuning);
            Local.Reset();
            MountainMap::Nearby(S.Position,Local);
            FBikeInteractions::Resolve(Bikes,Local);
            if (S.IsDown() || ((S.Position-Start)|Fwd)>9400.) { Times[Run]=Time; break; }
        }
        AddInfo(FString::Printf(TEXT("Timber run %d, %.2fs, hits %d, falls %d"),Run,Times[Run],S.TrailHits,int32(S.IsDown())));
        if (Run==0)
            TestTrue(TEXT("Direct log strike throws rider"),Times[Run]>0. && S.IsDown() && S.Recovery.Cause==EFallCause::Obstacle);
        else
            TestTrue(TEXT("Clear the fallen tree and reach 94 m"),Times[Run]>0. && !S.IsDown());
        TestEqual(TEXT("Only low crossing loses speed"),S.TrailHits,Run==0 ? 1 : 0);
    }
    return true;
}
#endif
