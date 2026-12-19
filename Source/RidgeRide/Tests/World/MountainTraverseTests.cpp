#if WITH_DEV_AUTOMATION_TESTS
#include "Launch/RidgeLaunch.h"
#include "World/Terrain/OpenMountain.h"
#include "Tests/World/MountainRideInput.h"
#include "World/Trails/MountainTrails.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMountainTraverse,"Alpes.Traverse",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMountainTraverse::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Requires alpine scenery"),FRidgeLaunch::Get().Scene==TEXT("Alpes"))) return false;
    if (!RideSurface::Mountain()) return false;
    const auto Guide=MountainMap::Guide();
    FBikeSimulation Sim;
    Sim.Start(0.,MountainMap::Start(0.));
    TArray<FBikeSimulation*> Bikes{&Sim};
    TArray<FRideCapsule> Nearby;
    const FRideTuning Tuning;
    const bool Fast=FParse::Param(FCommandLine::Get(),TEXT("FastDescent"));
    const bool Jump=FParse::Param(FCommandLine::Get(),TEXT("ClearClutter"));
    FVector2D JumpTarget=FVector2D::ZeroVector;
    double ReleaseAt=0.,Peak=0.,Distance=0.;
    int32 K=0, Falls=0, LastStep=0, NearCap=0, Braking=0;
    for (int32 Step=1;Step<=120*1800;++Step)
    {
        const double Time=Step*FBikeSimulation::Step;
        const auto& S=Sim.GetState();
        const FVector2D P(S.Position);
        if ((Guide.Last()-P).Size()<600.)
        {
            AddInfo(FString::Printf(TEXT("Reached valley in %.1f simulated seconds, falls %d, nearCap %.2f%%, braking %.2f%%, contacts %d"),
                Time,Falls,100.*NearCap/(Step-1),100.*Braking/(Step-1),S.TrailHits));
            AddInfo(FString::Printf(TEXT("Bicycle distance %.1f m, average %.1f km/h, peak %.1f km/h"),Distance*.01,Distance*.036/Time,Peak*.036));
            if (Fast && Jump && MountainMap::Trails().Active())
                TestTrue(TEXT("At least three quarters below 95 percent of cap"),NearCap*4<=Step-1);
            return true;
        }
        if (Step-LastStep>120*50 || S.Position.ContainsNaN())
        {
            AddError(FString::Printf(TEXT("Stall at guide %d (%.1f m), X=%.2f Y=%.2f yaw %.1f speed %.1f falls %d"),
                K,K*5.,P.X,P.Y,S.Yaw,S.Speed,Falls));
            return false;
        }
        if (Step%6==1)
        {
            while (K+1<Guide.Num() && (Guide[K+1]-P).SizeSquared()<(Guide[K]-P).SizeSquared())
            {
                ++K;
                LastStep=Step;
            }
            const FVector2D Aim=Guide[FMath::Min(Guide.Num()-1,K+2)]-P;
            const double Error=FMath::FindDeltaAngleDegrees(S.Yaw,FVector(Aim,0.).Rotation().Yaw);
            const float Turn=float(FMath::Clamp(Error/13.,-1.,1.));
            double Target=FMath::Abs(Error)>18. ? 650. : 1260.;
            if (Fast)
            {
                const FVector2D Ahead=Guide[FMath::Min(K+8,Guide.Num()-1)]-Guide[FMath::Min(K+3,Guide.Num()-1)];
                const double Bend=FMath::Abs(FMath::FindDeltaAngleDegrees(S.Yaw,FVector(Ahead,0.).Rotation().Yaw));
                if (FMath::Abs(Error)<12. && Bend<16. && S.Grade>-.55) Target=UE_DOUBLE_BIG_NUMBER;
            }
            if (S.IsDown())
            {
                MountainRideInput::Recover(Sim,Time);
                ReleaseAt=0.;
            }
            else
            {
                Sim.Enqueue({Time,ERideAction::Steer,Turn});
                Sim.Enqueue({Time,ERideAction::Pedal,S.Speed<Target ? 1.f : 0.f});
                Sim.Enqueue({Time,ERideAction::Brake,S.Speed>Target+65. ? 1.f : 0.f});
                if (S.Speed>Target+65.) Braking+=6;
            }
            const double Gap=(JumpTarget-P).Size();
            if (Jump && ReleaseAt>0. && (Time>=ReleaseAt ||
                (Gap<FMath::Clamp(S.Speed*.30,450.,790.))))
            {
                Sim.Enqueue({Time,ERideAction::Jump,0.f});
                ReleaseAt=0.;
            }
            else if (Jump && !ReleaseAt && S.bGrounded && S.Speed>1100. && FMath::Abs(Error)<6.)
            {
                const FVector2D Dir(FRotator(0,S.Yaw,0).Vector());
                for (const auto& O : MountainMap::Trails().Objects)
                {
                    if (O.Solid() || O.Kind==MountainMap::EObject::Tape) continue;
                    const FVector2D Delta=FVector2D((O.A+O.B)*.5)-P;
                    const double ETA=(Delta|Dir)/S.Speed;
                    if (ETA>.53 && ETA<.82 && FMath::Abs(Delta^Dir)<180.)
                    {
                        Sim.Enqueue({Time,ERideAction::Jump,1.f});
                        JumpTarget=P+Delta;
                        ReleaseAt=Time+.67;
                        break;
                    }
                }
            }
        }
        const bool Down=S.IsDown();
        Sim.AdvanceTo(Time,Tuning);
        Nearby.Reset();
        MountainMap::Nearby(S.Position,Nearby);
        FBikeInteractions::Resolve(Bikes,Nearby);
        Peak=FMath::Max(Peak,S.Speed);
        Distance+=S.Speed*FBikeSimulation::Step;
        if (S.SpeedCap>0. && S.Speed>=.95*S.SpeedCap) ++NearCap;
        if (!Down && S.IsDown())
        {
            ++Falls;
            AddInfo(FString::Printf(TEXT("Trial fall K %d XY %.2f %.2f grade %.2f cause %d normal %.1f"),
                K,P.X,P.Y,S.Grade,int32(S.Recovery.Cause),S.Impact.NormalSpeed));
        }
    }
    AddError(TEXT("Exceeded 30 simulated minutes"));
    return false;
}
#endif
