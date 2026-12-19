#if WITH_DEV_AUTOMATION_TESTS
#include "StyleInputTest.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeSwapTest,"RidgeRide.Bike.GearSwap",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRidgeSwapTest::RunTest(const FString& Parameters)
{
    using Action = ERideAction;
    const FRideTuning Tuning;
    const FVector Spawn(1150,-190,0);
    FBikeSimulation B;
    for (ERideRig Reserve : {ERideRig::Board, ERideRig::Skis})
    {
        for (int32 Rate : {30, 60, 144, 317})
        {
            B.Start(0, Spawn, ERideRig::Bike, false, Reserve);
            B.Enqueue({.25, Action::NextRig, 1});
            B.Enqueue({.75, Action::NextRig, 1});
            for (int32 Frame = 1; Frame <= Rate; ++Frame)
            {
                B.AdvanceTo(double(Frame) / Rate, Tuning);
                const auto& State = B.GetState();
                const uint64 Step = B.GetStepIndex();
                TestTrue(TEXT("Race swap keeps the selected pair and step across frame rates"),
                    State.Rig == (Step >= 30 && Step < 90 ? Reserve : ERideRig::Bike)
                    && State.SwapStep == (Step < 30 ? 0 : Step < 90 ? 30 : 90));
            }
        }
    }
    B.Start(0, Spawn, ERideRig::Bike, false, ERideRig::Skis);
    B.Enqueue({.1, Action::NextRig, 1});
    B.Enqueue({.2, Action::Reset, 1});
    B.AdvanceTo(.3, Tuning);
    TestTrue(TEXT("Race restart mounts bike with same skis available"),
        B.GetState().Rig == ERideRig::Bike && B.GetState().ReserveRig == ERideRig::Skis);

    B.Start(0,Spawn,ERideRig::Bike,true);
    B.Enqueue({0,Action::Pedal,1});
    B.Enqueue({.35,Action::SteerLeft,1});
    B.Enqueue({.67,Action::SteerLeft,0});
    B.AdvanceTo(.8,Tuning);
    for (int32 I=0; I<3; ++I)
    {
        const auto Before = B.GetState();
        const double Time = (B.GetStepIndex()+1)*B.Step;
        B.Enqueue({Time,Action::NextRig,1});
        B.AdvanceTo(Time,Tuning);
        const auto& After = B.GetState();
        TestTrue(TEXT("Continuity through support changes"),After.SwapStep==B.GetStepIndex() &&
            After.Life==Before.Life && After.Rig==ERideRig((I+1)%3) && After.bGrounded &&
            After.Position.X>Before.Position.X && FVector::Dist2D(Before.Position,After.Position)<15. &&
            FMath::Abs(After.Speed-Before.Speed)<10. && After.Energy<=Before.Energy &&
            FMath::Abs(After.Yaw-Before.Yaw)<1. && FMath::Abs(After.Position.Z-After.Support.Height)<.01);
        if (After.SnowRig()) TestTrue(TEXT("Valid short trick list"),!After.InputChord && After.Current==0);
        B.AdvanceTo(Time+.15,Tuning);
    }
    TestTrue(TEXT("No queued trick after gear change"),!B.GetState().InputChord && B.GetState().bDriving);

    auto Replay = [&](int32 Rate)
    {
        FBikeSimulation Run;
        Run.Start(0,FVector(-800,0,0),ERideRig::Bike,true);
        Run.Enqueue({0,Action::Pedal,1});
        Run.Enqueue({.25,Action::Jump,1});
        Run.Enqueue({.7,Action::Jump,0});
        Run.Enqueue({.8,Action::NextRig,1});
        StyleTest::Chord(Run,.85,1);
        Run.Enqueue({1.,Action::NextRig,1});
        Run.Enqueue({1.55,Action::NextRig,1});
        for (int32 I=1; I<=2*Rate; ++I) Run.AdvanceTo(double(I)/Rate,Tuning);
        return Run.GetState();
    };
    const auto Ref = Replay(60);
    TestTrue(TEXT("Air swap preserves flight, trick cannot be cancelled"),Ref.SwapStep==96 &&
        Ref.Rig==ERideRig::Board && Ref.TakeoffStep==84 && Ref.LandingStep>180 && Ref.TrickScore==150);
    for (int32 Rate : {30,144,317})
    {
        const auto S=Replay(Rate);
        TestTrue(TEXT("Same switch step, landing and stamina"),S.SwapStep==Ref.SwapStep && S.LandingStep==Ref.LandingStep
            && S.Position==Ref.Position && S.Energy==Ref.Energy && S.TrickScore==Ref.TrickScore);
    }
    AddInfo(FString::Printf(TEXT("Swap in flight step %llu landed %llu score %d"),Ref.SwapStep,Ref.LandingStep,Ref.TrickScore));

    B.Start(0,FVector::ZeroVector,ERideRig::Bike,true);
    B.Enqueue({0,Action::PreviewFall,1});
    B.Enqueue({2.,Action::Pedal,1});
    int32 Mask=0;
    for (int32 I=1; I<=600; ++I)
    {
        if (B.GetState().IsDown())
        {
            Mask |= 1 << int32(B.GetState().Recovery.Phase);
            B.Enqueue({I*B.Step,Action::NextRig,1});
        }
        B.AdvanceTo(I*B.Step,Tuning);
    }
    TestTrue(TEXT("All five off-bike phases reject swaps, including mount, without queuing"),
        Mask==62 && B.GetState().Recovery.MountedStep && !B.GetState().SwapStep && B.GetState().Rig==ERideRig::Bike);
    B.Start(0,FVector::ZeroVector,ERideRig::Skis,true);
    B.Enqueue({0,Action::Pedal,1});
    B.Enqueue({.48,Action::Jump,1});
    B.Enqueue({.5,Action::Jump,0});
    StyleTest::Chord(B,.9,1);
    B.Enqueue({1.2,Action::NextRig,1});
    B.AdvanceTo(1.,Tuning);
    B.AdvanceTo(1.4,Tuning);
    TestTrue(TEXT("Cannot skip recovery on snow"),B.GetState().SnowRecovery>0 && !B.GetState().SwapStep);
    return true;
}
#endif
