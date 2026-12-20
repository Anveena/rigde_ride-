#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/RideSurface.h"
#include "StyleInputTest.h"
#include "Loadout/RidgeCatalog.h"
#include "Vehicles/Bike/BikeMount.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Riders/Pose/SnowPose.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeDriveTest,"RidgeRide.Bike.Drivetrain",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeDriveTest::RunTest(const FString& Parameters)
{
    FRideTuning T;
    FBikeSimulation Bike;
    Bike.Start(0.,FVector::ZeroVector);
    Bike.Enqueue({0.,ERideAction::Pedal,1});
    Bike.Enqueue({0.,ERideAction::Sprint,1});
    Bike.AdvanceTo(1.,T);
    const auto First = Bike.GetState();
    TestTrue(TEXT("Standing requested explicitly"),First.Energy < 1. && First.Stand == 1. && First.SpeedCap > T.TopSpeed);
    TestTrue(TEXT("Horizontal travel matches the hub and chain"),FMath::Abs(First.Position.X - First.WheelAngle * BikeContact::Radius)<1.e-6
        && FMath::Abs(First.WheelAngle - First.CrankAngle*T.DriveRatio)<1.e-6);
    const double Advance = 2.*UE_DOUBLE_PI*BikeContact::Radius*T.DriveRatio;
    AddInfo(FString::Printf(TEXT("Drive ratio %.2f rollout %.3f m 60 km/h %.2f rpm first %.3f m stamina %.3f"),
        T.DriveRatio,Advance*.01,100000./Advance,First.DrivenDistance*.01,First.Energy));
    double Reach = 0., Error = 0.;
    for (double Stand : {0.,1.})
    for (double Weight : {-1.,0.,1.})
    for (int32 Degree=0; Degree<360; ++Degree)
    {
        const double Phase = FMath::DegreesToRadians(double(Degree));
        const FRiderPose Pose(Weight,0,0,Stand,Phase);
        for (int32 Side : {-1,1})
        {
            Reach = FMath::Max(Reach,FVector::Dist(Pose.Hip+FVector(0,Side*11,0),Pose.Boot(Side,Phase)));
            Error = FMath::Max(Error,FVector::Dist(Pose.Boot(Side,Phase),BikeMount::Pedal(Side,Phase)));
        }
    }
    AddInfo(FString::Printf(TEXT("Drive reach %.3f cm target error %.5f"),Reach,Error));
    TestTrue(TEXT("Support across complete revolutions"),Reach <= 86. && Error < .001);
    Bike.Enqueue({1.001,ERideAction::Sprint,0});
    Bike.Enqueue({1.001,ERideAction::Pedal,0});
    Bike.AdvanceTo(1.5,T);
    const auto Coast = Bike.GetState();
    TestTrue(TEXT("Freewheel"),Coast.WheelAngle > First.WheelAngle && Coast.CrankAngle == First.CrankAngle
        && Coast.Stand == 0 && Coast.Energy > First.Energy);
    Bike.Start(0.,FVector::ZeroVector);
    T.StaminaDrain = 3.;
    Bike.Enqueue({0.,ERideAction::Sprint,1});
    Bike.Enqueue({0.,ERideAction::Pedal,1});
    Bike.AdvanceTo(1.,T);
    const auto Seated = Bike.GetState();
    TestTrue(TEXT("No regeneration oscillation under held input"),Seated.Energy == 0. && Seated.Stand == 0.
        && Seated.SpeedCap == T.TopSpeed && Seated.Speed < First.Speed && Seated.bDriving);
    Bike.Start(0.,FVector(1150,0,0));
    Bike.Enqueue({0.,ERideAction::Pedal,1});
    Bike.AdvanceTo(.8,T);
    const auto S = Bike.GetState();
    const double SlopeTravel = FVector::Dist(FVector(1150,0,RideSurface::Sample(1150,0).Height),
        FVector(S.Position.X,0,RideSurface::Sample(S.Position.X,0).Height));
    TestTrue(TEXT("Use actual slope length"), FMath::Abs(SlopeTravel-S.DrivenDistance) < .001);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeAirTest,"RidgeRide.Bike.Style",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeAirTest::RunTest(const FString& Parameters)
{
    const FRideTuning T;
    auto Prepare = [](FBikeSimulation& B,ERideRig Rig,int32 I,bool Late)
    {
        const uint8 Code = RideStyle::List(Rig)[I].Code;
        const bool Signature = Code==31;
        B.Start(Signature ? -5. : 0.,FVector(-950,0,0),Rig,true);
        if (Signature)
        {
            for (double Start : {-5.,-2.5})
            {
                B.Enqueue({Start,ERideAction::Pedal,1});
                B.Enqueue({Start+.08,ERideAction::Jump,1});
                B.Enqueue({Start+.44,ERideAction::Jump,0});
                B.Enqueue({Start+.45,ERideAction::Pedal,0});
                StyleTest::Chord(B,Start+.5,Start<-3 ? 64 : 65);
                B.Enqueue({Start+1.62,ERideAction::Brake,1});
                B.Enqueue({Start+2.1,ERideAction::Brake,0});
            }
            for (double Time=-4.5; Time<=0.; Time+=.5) B.AdvanceTo(Time,FRideTuning{});
        }
        B.Enqueue({0.,ERideAction::Pedal,1});
        if (Rig==ERideRig::Bike)
        {
            B.Enqueue({0.,ERideAction::Sprint,1});
            B.Enqueue({.5,ERideAction::Sprint,0});
        }
        B.Enqueue({.65,ERideAction::Jump,1});
        B.Enqueue({1.,ERideAction::Jump,0});
        StyleTest::Chord(B,Late ? 1.95 : 1.04,Code);
    };
    int32 Count = 0;
    for (ERideRig Rig : {ERideRig::Bike, ERideRig::Board, ERideRig::Skis})
    {
        const auto Moves = RideStyle::List(Rig);
        for (int32 I=0; I<Moves.Num(); ++I)
        {
            TestEqual(FString::Printf(TEXT("Unique chord %s"),Moves[I].Name),RideStyle::Find(Rig,Moves[I].Code),I);
            ++Count;
            FBikeSimulation B;
            Prepare(B,Rig,I,false);
            B.AdvanceTo(1.,T);
            const double Energy = B.GetState().Energy;
            B.AdvanceTo(1.04+Moves[I].Steps/240.,T);
            const auto Air = B.GetState();
            TestTrue(FString::Printf(TEXT("No early award %s"),Moves[I].Name),!Air.bGrounded && Air.Style>.95
                && Air.TrickScore==(Moves[I].Code==31 ? 430 : 0) && Air.Current==I && Air.Energy==Energy);
            if (Rig==ERideRig::Bike && (Moves[I].Id==EAirMove::Can || Moves[I].Id==EAirMove::Nac))
            {
                const FRiderPose Pose(0,0,0,0,Air.CrankAngle,Moves[I].Id,1.);
                const FVector Boot = Pose.Boot(1,Air.CrankAngle);
                TestTrue(TEXT("Opposite crossing routes"),Boot.Y < -30 && (Moves[I].Id==EAirMove::Can ? Boot.X>0 : Boot.X < -35));
            }
            B.AdvanceTo(2.32,T);
            B.AdvanceTo(2.4,T);
            const auto End = B.GetState();
            TestTrue(FString::Printf(TEXT("One safe landing %s"),Moves[I].Name),End.bGrounded && End.TrickScore==Moves[I].Points + (Moves[I].Code==31 ? 430 : 0)
                && End.LastRestore>0. && End.Energy>Energy && End.CrashStep==0 && End.Style==0.);
            if (Moves[I].Code==31)
            {
                for (int32 Slot = 0; Slot < RidgeCatalog::Count(ERidgeKind::Rider); ++Slot)
                {
                    const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, Slot);
                    FBikeSimulation Test;
                    Test.SetRiderProfile(Rider.CoastRate, Rider.bSpecial);
                    Prepare(Test, Rig, I, false);
                    Test.AdvanceTo(1., T);
                    Test.AdvanceTo(1.49, T);
                    const auto& PeakState = Test.GetState();
                    TestTrue(*Rider.Id, PeakState.Meter == 0 && (Rider.bSpecial ?
                        PeakState.Flip < -140. : PeakState.Flip > 140.));
                    Test.AdvanceTo(2.4, T);
                    TestTrue(*Rider.Id, Test.GetState().TrickScore == 1030 && !Test.GetState().CrashStep);
                }
                FBikeSimulation Ex;
                Ex.SetRiderProfile(.15,true);
                Prepare(Ex,Rig,I,false);
                Ex.AdvanceTo(1.,T);
                Ex.AdvanceTo(1.49,T);
                const auto Peak = Ex.GetState();
                TestTrue(TEXT("Alternate rider signature consumes meter and inverts"),
                    Peak.Move().Id!=Air.Move().Id && Peak.Meter==0 && Peak.Flip< -140.);
                Ex.AdvanceTo(2.4,T);
                TestTrue(TEXT("Alternate signature lands"),Ex.GetState().TrickScore==1030 && !Ex.GetState().CrashStep);
            }
            Prepare(B,Rig,I,true);
            for (double Time : {1.,2.,2.4}) B.AdvanceTo(Time,T);
            TestTrue(FString::Printf(TEXT("Late landing rejected %s"),Moves[I].Name),
                B.GetState().CrashStep>0 && B.GetState().TrickScore==(Moves[I].Code==31 ? 430 : 0) && B.GetState().LastRestore==0.);
        }
        FBikeSimulation Pop;
        Pop.Start(0.,FVector(-950,0,0),Rig,true);
        Pop.Enqueue({0.,ERideAction::Pedal,1});
        Pop.Enqueue({.4,ERideAction::Jump,1});
        Pop.Enqueue({.9,ERideAction::Jump,0});
        StyleTest::Chord(Pop,.91,1);
        Pop.AdvanceTo(1.,T);
        TestTrue(TEXT("Fresh chord after launch"),Pop.GetState().TrickFrames>0);
        auto Replay = [&](int32 Rate)
        {
            FBikeSimulation B;
            Prepare(B,Rig,1,false);
            for (int32 I=1; I<=3*Rate; ++I) B.AdvanceTo(double(I)/Rate,T);
            return B.GetState();
        };
        const auto Ref = Replay(60);
        for (int32 Rate : {30,144,317})
        {
            const auto S = Replay(Rate);
            TestTrue(TEXT("Same land, stamina, position and cadence"),
                S.LandingStep==Ref.LandingStep && S.Energy==Ref.Energy && S.Position==Ref.Position &&
                S.TrickScore==Ref.TrickScore && S.CrankAngle==Ref.CrankAngle);
        }
        const auto Sample = [&](bool Snow)
        {
            FBikeSimulation B;
            B.Start(0.,FVector(1160.,0,0),Rig,Snow);
            B.Enqueue({0.,ERideAction::Pedal,1});
            B.AdvanceTo(.6,T);
            return B.GetState();
        };
        const auto Snow = Sample(true), Dirt = Sample(false);
        AddInfo(FString::Printf(TEXT("Terrain %s same slope dry %.3f snow %.3f km/h caps %.1f %.1f land %llu"),
            RideStyle::RigName(Rig),Dirt.Speed*.036,Snow.Speed*.036,Dirt.SpeedCap*.036,Snow.SpeedCap*.036,Ref.LandingStep));
        TestTrue(TEXT("Different surface response"),Rig == ERideRig::Bike ?
            Snow.Speed<Dirt.Speed && Snow.SpeedCap<Dirt.SpeedCap : Snow.Speed>Dirt.Speed && Snow.SpeedCap>Dirt.SpeedCap);
    }
    if (!GIsEditor)
    {
        const auto Live = MakeShared<FBikeSimulation>();
        Prepare(*Live,ERideRig::Bike,1,false);
        FBikeSimulation Ref;
        Prepare(Ref,ERideRig::Bike,1,false);
        for (int32 I=1; I<=360; ++I) Ref.AdvanceTo(I*FBikeSimulation::Step,T);
        const auto Expected = Ref.GetState();
        const double Start = FPlatformTime::Seconds();
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]
        {
            Live->AdvanceTo(FMath::Min(3.,FPlatformTime::Seconds()-Start),T);
            if (Live->GetStepIndex() < 360) return false;
            const auto& S = Live->GetState();
            TestTrue(TEXT("Live air and drivetrain replay"),S.LandingStep==Expected.LandingStep &&
                S.TrickScore==Expected.TrickScore && S.Energy==Expected.Energy && S.CrankAngle==Expected.CrankAngle);
            return true;
        })));
    }
    AddInfo(FString::Printf(TEXT("Style %d distinct moves tested for success and missed landing"),Count));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeBootTest,"RidgeRide.Bike.SnowAnchors",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeBootTest::RunTest(const FString& Parameters)
{
    double MaxArm = 0., MaxLeg = 0., MinGap = 999.;
    int32 Grabs=0;
    for (bool Pair : {false,true})
    for (double Face : {-1.,1.})
    for (const auto& Move : RideStyle::List(Pair ? ERideRig::Skis : ERideRig::Board))
    for (int32 Frame=0; Frame<=100; ++Frame)
    {
        const FSnowPose P(Pair,Face,Move.Id,Frame*.01,0.,0.,0.,0.);
        if (P.Grab == 1.)
        {
            ++Grabs;
            MaxArm = FMath::Max(MaxArm,FVector::Dist(P.Hip + P.Spine.RotateVector(FVector(0,P.Hand*18,46)),P.Target));
        }
        if (P.Both && P.Grab == 1.)
        {
            ++Grabs;
            MaxArm = FMath::Max(MaxArm,FVector::Dist(P.Hip + P.Spine.RotateVector(FVector(0,-P.Hand*18,46)),P.Other));
        }
        if (Pair && (Move.Id == EAirMove::Cross || Move.Id == EAirMove::Mute || Move.Id == EAirMove::DoubleMute) && !P.Deck[0].IsIdentity())
        {
            MinGap = FMath::Min(MinGap,P.Center[1].Z-P.Center[0].Z-7.3);
        }
        for (int32 I=0; I<2; ++I)
        {
            const int32 Side=2*I-1;
            const FVector Socket = P.Hip+(Pair ? FVector(0,Side*11,0) : FVector(-Side*Face*11.,0,0));
            const FVector Boot = P.Center[I]+P.Deck[I].RotateVector(FVector(Pair ? 0. : -Side*Face*27.,0,11));
            MaxLeg = FMath::Max(MaxLeg,FVector::Dist(Socket,Boot));
        }
    }
    AddInfo(FString::Printf(TEXT("Snow anchors %d reaches arm %.2f leg %.2f cross margin %.2f cm"),Grabs,MaxArm,MaxLeg,MinGap));
    TestTrue(TEXT("Grab reach and leg length within proxy limits"), Grabs>=28 && MaxArm<64. && MaxLeg<86.);
    TestTrue(TEXT("Separated before tips cross"),MinGap > 4. && MinGap < 10.);
    FBikeSimulation Ride;
    Ride.Start(0,FVector(1150.,0,0),ERideRig::Skis,true);
    Ride.Enqueue({0.,ERideAction::Pedal,1});
    Ride.Enqueue({.5,ERideAction::SteerRight,1});
    Ride.AdvanceTo(.8,FRideTuning{});
    const auto& S = Ride.GetState();
    TestTrue(TEXT("Left and right edges have independent support"),S.Lean>10. && FMath::Abs(S.BoardHeight[0]-S.BoardHeight[1])>4.);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeChordTest,"RidgeRide.Bike.ManualChords",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeChordTest::RunTest(const FString& Parameters)
{
    using A = ERideAction;
    const FRideTuning T;
    FBikeSimulation B;
    auto Launch = [&]()
    {
        B.Start(0.,FVector(-950,0,0),ERideRig::Bike,true);
        B.Enqueue({0.,A::PadPedal,1});
        B.Enqueue({.4,A::PadJump,1});
        B.Enqueue({.8,A::PadJump,0});
    };
    Launch();
    B.Enqueue({.88,A::PadJump,1});
    B.Enqueue({.89,A::PadJump,0});
    B.AdvanceTo(1.,T);
    TestTrue(TEXT("Ground RT does not leak into the air chord"),B.GetState().TrickFrames && B.GetState().Move().Code==1);

    Launch();
    B.Enqueue({.81,A::PadPedal,0});
    StyleTest::Chord(B,.84,31);
    B.AdvanceTo(1.,T);
    TestTrue(TEXT("Locked special cannot fall back to simpler move"),!B.GetState().TrickFrames && B.GetState().RejectTime>0.);
    Launch();
    StyleTest::Chord(B,.85,1,.56);
    StyleTest::Chord(B,1.06,16);
    B.AdvanceTo(1.,T);
    B.AdvanceTo(1.31,T);
    TestTrue(TEXT("Late modifier extends the held primary"),B.GetState().Move().Code==1 && B.GetState().bExtended && B.GetState().bHolding);
    B.AdvanceTo(2.1,T);
    TestTrue(TEXT("Release to recover and bank extra points"),B.GetState().TrickScore>120 && !B.GetState().CrashStep);
    Launch();
    StyleTest::Chord(B,.85,17);
    B.AdvanceTo(1.,T);
    TestTrue(TEXT("Simultaneous modifier selects a different trick"),B.GetState().Move().Id==EAirMove::NoHands);
    for (bool Held : {false,true})
    {
        Launch();
        StyleTest::Chord(B,.85,1);
        StyleTest::Chord(B,1.30,1,Held ? 1. : .008);
        B.AdvanceTo(1.,T);
        B.AdvanceTo(1.77,T);
        TestTrue(TEXT("Entire sequence pending until touchdown"),B.GetState().TrickScore==0 && B.GetState().PendingScore>=60);
        B.AdvanceTo(2.1,T);
        const auto& S = B.GetState();
        TestTrue(TEXT("Hold too long loses chain, repeat otherwise pays 75 percent"),Held ?
            S.CrashStep && !S.TrickScore && !S.PendingScore : S.TrickScore==105 && S.LastCombo==2);
    }
    for (double Rate : {.12,.15})
    for (auto Rig : {ERideRig::Bike,ERideRig::Board,ERideRig::Skis})
    {
        B.SetRiderProfile(Rate,false);
        B.Start(0.,FVector(-950,0,0),Rig,true);
        B.Enqueue({0.,A::Sprint,1});
        B.Enqueue({0.,A::Pedal,1});
        B.Enqueue({1.001,A::Sprint,0});
        B.Enqueue({1.001,A::Pedal,0});
        B.AdvanceTo(1.,T);
        const double Spent = B.GetState().Energy;
        B.AdvanceTo(1.5,T);
        const double Gain = B.GetState().Energy - Spent;
        TestTrue(TEXT("Player-specific half second coast"),FMath::IsNearlyEqual(Gain,Rate*.5,1.e-7));
        B.Enqueue({1.501,A::Reset,1});
        B.AdvanceTo(1.6,T);
        TestEqual(TEXT("Reset keeps selected recovery"), B.GetState().CoastRate,Rate);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeBikeStyleAnchors,"RidgeRide.Bike.StyleAnchors",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRidgeBikeStyleAnchors::RunTest(const FString& Parameters)
{
    double MaxArm=0., MaxLeg=0., ReturnError=0.;
    for (const auto& M : RideStyle::List(ERideRig::Bike))
    {
        double Arm=0.;
        for (int32 Frame=0; Frame<=100; ++Frame)
        for (int32 Angle=0; Angle<360; Angle+=30)
        {
            const double Crank=FMath::DegreesToRadians(double(Angle));
            const FRiderPose Pose(0,0,0,0,Crank,M.Id,Frame*.01);
            for (int32 Side : {-1,1})
            {
                Arm = FMath::Max(Arm,FVector::Distance(Pose.Shoulder(Side),Pose.Hand(Side,0)));
                MaxLeg = FMath::Max(MaxLeg,FVector::Distance(Pose.Hip+FVector(0,Side*11,0),Pose.Boot(Side,Crank)));
                if (!Frame) ReturnError = FMath::Max3(ReturnError,FVector::Distance(Pose.Hand(Side,0),Pose.Grip(Side)),
                    FVector::Distance(Pose.Boot(Side,Crank),BikeMount::Pedal(Side,Crank)));
            }
        }
        if (Arm>64.001) AddInfo(FString::Printf(TEXT("Long reach %s %.2f"),M.Name,Arm));
        MaxArm = FMath::Max(MaxArm,Arm);
    }
    AddInfo(FString::Printf(TEXT("Bike anchors arm %.2f leg %.2f return %.4f cm"),MaxArm,MaxLeg,ReturnError));
    TestTrue(TEXT("Rider reach and grips"),MaxArm<=64.001 && MaxLeg<=86.001 && ReturnError<.001);
    return true;
}
#endif
