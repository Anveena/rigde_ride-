#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "UnrealClient.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/OpenMountain.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMeshBankTest,"RidgeRide.World.MeshRideBanks",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMeshBankTest::RunTest(const FString& Parameters)
{
    if (!FParse::Param(FCommandLine::Get(),TEXT("RidgeBankTest"))) return true;
    const auto Guide = MountainMap::Guide();
    if (!TestTrue(TEXT("Bank study loaded"), MountainMap::MeshRide() && Guide.Num()>12)) return false;
    const FRideTuning Tuning;
    struct FResult { bool Down, Caught, Launched; double Peak, Vz; };
    auto Approach = [Guide](FBikeSimulation& Bike,int32 Index, double Along, double Offset, double Heading, double Speed, float Turn)
    {
        const FVector2D Fwd = (Guide[Index+1]-Guide[Index]).GetSafeNormal();
        const FVector2D Right(-Fwd.Y,Fwd.X);
        const FVector2D Center = Guide[Index]+Fwd*Along;
        const FVector2D P = Center+Right*Offset;
        const double Time = Bike.Origin + Bike.GetStepIndex()*FBikeSimulation::Step;
        Bike.Start(Time,FVector(P,RideSurface::Sample(P.X,P.Y).Height));
        FRideState& S = Bike.State;
        S.Speed = Speed;
        S.Yaw = S.TravelYaw = FVector(Fwd,0.).Rotation().Yaw+Heading;
        S.Support = BikeContact::Ground(S.Position,S.Yaw,0.,0.);
        S.Position.Z = S.Support.Height;
        Bike.PreviousState = S;
        Bike.Enqueue({Time,ERideAction::Steer,Turn});
        return Center;
    };
    auto Run = [&](int32 Index, double Along, double Offset, double Heading, double Speed, float Turn)
    {
        FBikeSimulation Bike;
        const FVector2D Center = Approach(Bike,Index,Along,Offset,Heading,Speed,Turn);
        const FVector2D Fwd = (Guide[Index+1]-Guide[Index]).GetSafeNormal();
        const FVector2D Right(-Fwd.Y,Fwd.X);
        const FRideState& S = Bike.GetState();
        double Peak = 0., Vz = 0., Side = Offset;
        for (int32 Tick=1; Tick<=120; ++Tick)
        {
            Bike.AdvanceTo(Tick*FBikeSimulation::Step,Tuning);
            Side = (FVector2D(S.Position)-Center)|Right;
            Peak = FMath::Max(Peak,S.FlightGap);
            Vz = FMath::Max(Vz,S.VerticalSpeed);
            if (S.IsDown() || FMath::Abs(Side)>880. || FVector::Dist2D(S.Position,Bike.Spawn)>1450.) break;
        }
        const bool Caught = S.IsDown() && S.Recovery.Cause==EFallCause::Obstacle;
        AddInfo(FString::Printf(TEXT("Bank ride: %d +%.0f offset %.0f yaw %.0f speed %.0f steer %.2f side %.0f caught %d down %d air %.1f vz %.1f"),
            Index,Along,Offset,Heading,Speed,Turn,Side,int32(Caught),int32(S.IsDown()),Peak,Vz));
        return FResult{S.IsDown(),Caught,S.TakeoffStep!=0,Peak,Vz};
    };
    // Fixed initial speeds, no pedal or jump. Both runs intersect the same
    // steep shoulder. Compare with a slow rider and a normal turn in the lane.
    for (int32 Index : {5,9})
    {
        TestTrue(TEXT("High speed right graze unseats the rider"),Run(Index,300.,145.,6.,1550.,.28f).Caught);
        TestTrue(TEXT("Left graze responds to the opposite face"),Run(Index,300.,-145.,-6.,1550.,-.28f).Caught);
        const FResult Front = Run(Index,750.,0.,90.,1550.,0.f);
        TestTrue(TEXT("A square approach launches without jump input"),
            Front.Launched && !Front.Down && Front.Vz>200. && Front.Peak>50.);
        TestFalse(TEXT("Slow approach is recoverable"),Run(Index,300.,145.,6.,440.,.28f).Down);
        TestFalse(TEXT("Right turn stays on the riding line"),Run(Index,300.,0.,0.,1550.,.14f).Down);
        TestFalse(TEXT("No false impact in the middle"),Run(Index,100.,0.,0.,1550.,0.f).Down);
    }
    TestFalse(TEXT("Slow crossing of a high lip"),Run(9,200.,80.,10.,440.,.45f).Down);
    TestFalse(TEXT("Low shoulder allows an exit"),Run(6,200.,80.,10.,1550.,.45f).Down);
    // Repeat in the actual game view. Only set the initial pose and speed.
    // The player pawn advances itself, with steering but no jump input.
    auto* View = Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || !View->GetWorld()->GetFirstPlayerController()) return false;
    auto* Rider = Cast<ARidgeBike>(View->GetWorld()->GetFirstPlayerController()->GetPawn());
    if (!TestNotNull(TEXT("Mounted bank test rider"),Rider)) return false;
    const FVector Spawn = Rider->GetSimulation().GetSpawnPosition();
    for (bool Front : {false,true})
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider,Approach,Front]
        {
            if (Front) Approach(Rider->GetSimulation(),5,750.,0.,90.,1550.,0.f);
            else Approach(Rider->GetSimulation(),5,300.,145.,6.,1550.,.28f);
        }),.3f));
        ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([this,Rider,Front,Start=FPlatformTime::Seconds()]
        {
            const auto& Bike = Rider->GetSimulation();
            if (Bike.GetStepIndex()<58 && FPlatformTime::Seconds()-Start<5.) return false;
            const auto& S = Bike.GetState();
            AddInfo(FString::Printf(TEXT("Raised bank viewport: front %d step %llu down %d air %d clearance %.1f cm"),
                int32(Front),Bike.GetStepIndex(),int32(S.IsDown()),int32(!S.bGrounded),S.FlightGap));
            if (Front) TestTrue(TEXT("Rider launches off the bank"),!S.bGrounded && S.FlightGap>50. && !S.IsDown());
            else TestTrue(TEXT("Rider falls on the oblique contact"),S.IsDown() && S.Recovery.Cause==EFallCause::Obstacle);
            const FString File = FPaths::ProjectSavedDir() / TEXT("Temp/DD") /
                (Front ? TEXT("MoabBankLaunch.png") : TEXT("MoabBankGraze.png"));
            FScreenshotRequest::RequestScreenshot(File,true,false);
            return true;
        })));
    }
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider,Spawn]
    {
        auto& Bike = Rider->GetSimulation();
        Bike.Start(Bike.Origin + Bike.GetStepIndex()*FBikeSimulation::Step,Spawn);
    }),.35f));
    return true;
}
#endif
