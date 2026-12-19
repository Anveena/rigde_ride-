#if WITH_DEV_AUTOMATION_TESTS
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Misc/AutomationTest.h"
#include "Player/Input/RidgeViewport.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "World/Terrain/OpenMountain.h"
#include "UnrealClient.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMeshRideTest,"RidgeRide.World.MeshRide",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FMeshRideTest::RunTest(const FString& Parameters)
{
    FString MeshPath;
    if (!FParse::Value(FCommandLine::Get(),TEXT("RidgeMeshRide="),MeshPath)) return true;
    if (!TestTrue(TEXT("Requested ride mesh loaded"),MountainMap::MeshRide())) return false;
    auto* View=Cast<URidgeViewport>(GEngine->GameViewport);
    if (!View || View->IsFrontEndActive()) return false;
    auto* Rider=Cast<ARidgeBike>(View->GetWorld()->GetFirstPlayerController()->GetPawn());
    if (!TestNotNull(TEXT("Single player ready"),Rider)) return false;
    const FVector Spawn=Rider->GetBikeState().Position;
    const bool bBankSteps = FParse::Param(FCommandLine::Get(),TEXT("RidgeTestBankSteps"));
    if (bBankSteps)
    {
        // Use the game mode's fixed-step ordering. Approach the same shoulder
        // twice with identical throttle, changing only the charge/release.
        auto Run = [this](double Offset, double ReleaseCm)
        {
            FBikeSimulation Bike;
            FBikeSimulation* Solo[] = {&Bike};
            const FRideTuning Tuning;
            const FVector Start = MountainMap::Start(Offset);
            Bike.Start(0.,Start);
            Bike.Enqueue({0.,ERideAction::Pedal,1.f});
            bool Held=false, Released=false;
            TArray<FRideCapsule> Near;
            for (int32 Tick=1; Tick<=720; ++Tick)
            {
                const auto& S = Bike.GetState();
                const double D = FVector::Dist2D(Start,S.Position);
                const double Time = Tick*FBikeSimulation::Step;
                if (ReleaseCm>0. && !Held && D>=1620.)
                {
                    Bike.Enqueue({Time,ERideAction::Jump,1.f});
                    Held=true;
                }
                if (Held && !Released && D>=ReleaseCm)
                {
                    Bike.Enqueue({Time,ERideAction::Jump,0.f});
                    Released=true;
                }
                Bike.AdvanceTo(Time,Tuning);
                Near.Reset();
                MountainMap::Nearby(S.Position,Near);
                FBikeInteractions::Resolve(Solo,Near);
                if (S.IsDown() || (D>4550. && S.bGrounded) || Tick==720)
                {
                    AddInfo(FString::Printf(TEXT("Bank step: offset %.0f release %.0f distance %.1f m impact %.1f km/h crash %llu takeoff %llu landed %llu"),
                        Offset,ReleaseCm,D*.01,S.Impact.NormalSpeed*.036,S.CrashStep,S.TakeoffStep,S.LandingStep));
                    break;
                }
            }
            return Bike.GetState();
        };
        const auto Hit = Run(-190.,0.);
        TestTrue(TEXT("Bank face causes an obstacle fall at speed"),
            Hit.IsDown() && Hit.Recovery.Cause==EFallCause::Obstacle && Hit.Impact.NormalSpeed>470.);
        for (double Release : {2400.,2500.,2600.})
        {
            const auto Clear = Run(-190.,Release);
            TestTrue(TEXT("Charged jump clears bank and lands"),
                !Clear.CrashStep && Clear.TakeoffStep && Clear.LandingStep>Clear.TakeoffStep &&
                Clear.bGrounded && FVector::Dist2D(Clear.Position,Spawn)>4500.);
        }
        const auto Middle = Run(0.,0.);
        TestTrue(TEXT("Middle stays open"),!Middle.CrashStep &&
            FVector::Dist2D(Middle.Position,MountainMap::Start(0.))>4500.);
    }
    TestTrue(TEXT("Waiting at gate"),FVector::Dist(Spawn,MountainMap::Start(-190.))<50.);
    const auto Guide=MountainMap::Guide();
    int32 Matches=0;
    FCollisionQueryParams Params(SCENE_QUERY_STAT(MeshRideGround),true,Rider);
    for (const FVector2D& XY : Guide)
    {
        const FVector Ground(XY,RideSurface::Sample(XY.X,XY.Y).Height);
        const FVector Up(0.,0.,10.);
        if (View->GetWorld()->LineTraceTestByChannel(Ground+Up,Ground-Up,ECC_Visibility,Params)) ++Matches;
    }
    AddInfo(FString::Printf(TEXT("Ride height within 10 cm of level collision at %d/%d guide points"),Matches,Guide.Num()));
    TestTrue(TEXT("Ride surface matches the loaded level"),Matches*100>=Guide.Num()*99);
    if (FParse::Param(FCommandLine::Get(), TEXT("RidgeMeshShoulders")))
    {
        // Sample the inner trough and the displaced rim on both sides of each segment.
        int32 Valid = 0, Open = 0, Missed = 0;
        for (int32 I = 1; I < Guide.Num(); ++I)
        {
            const FVector2D Delta = Guide[I] - Guide[I-1];
            const FVector2D Side = FVector2D(-Delta.Y, Delta.X).GetSafeNormal();
            if (Side.IsNearlyZero()) continue;
            const int32 Count = FMath::CeilToInt(Delta.Size() / 300.);
            for (int32 J = 0; J < Count; ++J)
            {
                const FVector2D Center = Guide[I-1] + Delta * ((J + .5) / Count);
                for (double Cm : {-235., -155., 155., 235.})
                {
                    const FVector2D XY = Center + Side * Cm;
                    const double Z = RideSurface::Sample(XY.X, XY.Y).Height;
                    if (Z <= -600000.) { ++Open; continue; }
                    ++Valid;
                    const FVector Ground(XY, Z), Up(0., 0., 2.);
                    if (!View->GetWorld()->LineTraceTestByChannel(Ground + Up, Ground - Up, ECC_Visibility, Params))
                    {
                        if (++Missed <= 4) AddWarning(FString::Printf(TEXT("Unmatched shoulder at %s"), *Ground.ToString()));
                    }
                }
            }
        }
        AddInfo(FString::Printf(TEXT("Shoulder check: %d/%d contacts within 2 cm, %d open"), Valid-Missed, Valid, Open));
        TestTrue(TEXT("Shoulders supported outside short gaps"), Valid > 0 && Open*100 < Valid);
        TestEqual(TEXT("Shoulder contacts match the visible terrain"), Missed, 0);
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("RidgeTestGuideLayers")))
    {
        int32 Samples=0, Gaps=0, LargeRises=0;
        TOptional<double> Previous;
        for (int32 I=1; I<Guide.Num(); ++I)
        {
            const FVector2D Delta=Guide[I]-Guide[I-1];
            const int32 Steps=FMath::Max(1,FMath::CeilToInt(Delta.Size()/50.));
            for (int32 J=0; J<Steps; ++J)
            {
                const FVector2D XY=Guide[I-1]+Delta*(double(J)/Steps);
                const double Z=RideSurface::Sample(XY.X,XY.Y).Height;
                ++Samples;
                if (Z<=-600000.) { ++Gaps; Previous.Reset(); continue; }
                if (Previous.IsSet() && Z-*Previous>500.) ++LargeRises;
                Previous=Z;
            }
        }
        AddInfo(FString::Printf(TEXT("Layer check: %d samples, %d open, %d upward steps over 5 m"),
            Samples,Gaps,LargeRises));
        TestEqual(TEXT("No abrupt rise onto overhead geometry"),LargeRises,0);
        TestTrue(TEXT("Guide is supported outside short gaps"),Gaps*100<Samples);
    }
    const FString ShotPrefix=FPaths::ProjectSavedDir()/TEXT("Temp/DD")/FPaths::GetBaseFilename(MeshPath);
    FString Kit;
    if (FParse::Value(FCommandLine::Get(), TEXT("RidgeStudyKit="), Kit))
    {
        TInlineComponentArray<UStaticMeshComponent*> Parts(Rider);
        int32 Count = 0;
        for (auto* Part : Parts)
        {
            if (!Part->GetStaticMesh() || !Part->GetStaticMesh()->GetPathName().StartsWith(Kit + TEXT("/"))) continue;
            ++Count;
            TestTrue(TEXT("Kit visible and cosmetic"), Part->IsVisible() && !Part->bHiddenInGame &&
                Part->GetCollisionEnabled() == ECollisionEnabled::NoCollision);
        }
        TestEqual(TEXT("Complete study kit"), Count, 21);
    }
    auto Key=[View](FKey Button,EInputEvent Input)
    {
        View->InputKey(FInputKeyEventArgs(View->Viewport,IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(),
            Button,Input,FPlatformTime::Cycles64()));
    };
    FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Gate.png"),true,false);
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Key]{ Key(EKeys::W,IE_Pressed); }),1.f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([this,Rider,Key,Spawn,ShotPrefix]
    {
        auto P=Rider->GetBikeState().Position;
        AddInfo(FString::Printf(TEXT("Travel %.1f m at %.1f km/h"),FVector::Dist2D(P,Spawn)*.01,Rider->GetBikeState().Speed*.036));
        TestTrue(TEXT("Pedalled downhill"),FVector::Dist2D(P,Spawn)>500. && P.Z<Spawn.Z && P.Z>Spawn.Z-10000.);
        FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Downhill.png"),true,false);
        Key(EKeys::W,IE_Released);
    }),3.f));
    // The viewport captures the next rendered frame. Keep it downhill until then.
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Key]
    {
        Key(EKeys::R,IE_Pressed);
        Key(EKeys::R,IE_Released);
    }),.25f));
    ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([this,Rider,Spawn]
    {
        TestTrue(TEXT("Reset to gate"),FVector::Dist(Spawn,Rider->GetBikeState().Position)<5.);
    }),1.f));
    if (bBankSteps)
    {
        for (bool Jump : {false,true})
        {
            ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Key]{ Key(EKeys::W,IE_Pressed); }),.45f));
            ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this,Start=0.,Phase=0]() mutable
            {
                const auto& S = Rider->GetBikeState();
                const double D = FVector::Dist2D(Spawn,S.Position);
                if (!Start) Start=FPlatformTime::Seconds();
                if (Jump && Phase==0 && D>=1650.)
                {
                    Key(EKeys::SpaceBar,IE_Pressed);
                    Phase=1;
                }
                if (Jump && Phase==1 && D>=2430.)
                {
                    Key(EKeys::SpaceBar,IE_Released);
                    Phase=2;
                }
                if (Jump && Phase==2 && D>=3450.)
                {
                    TestFalse(TEXT("In flight at the rock lip"),S.bGrounded);
                    FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Jump.png"),true,false);
                    Phase=3;
                }
                if (!S.IsDown() && !(D>4500. && S.bGrounded) && FPlatformTime::Seconds()-Start<8.) return false;
                Key(EKeys::W,IE_Released);
                if (Phase==1) Key(EKeys::SpaceBar,IE_Released);
                if (Jump)
                    TestTrue(TEXT("Space clears bank and lands in play"),Phase==3 && !S.IsDown() && S.bGrounded && D>4500.);
                else
                    TestTrue(TEXT("W alone hits rock in play"),S.IsDown() && S.Recovery.Cause==EFallCause::Obstacle);
                AddInfo(FString::Printf(TEXT("Bank viewport: jump %d down %d distance %.1f m"),int32(Jump),int32(S.IsDown()),D*.01));
                return true;
            })));
            if (!Jump)
            {
                ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([ShotPrefix]
                {
                    FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Fall.png"),true,false);
                }),.27f));
            }
            ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Key]
            {
                Key(EKeys::R,IE_Pressed);
                Key(EKeys::R,IE_Released);
            }),.4f));
        }
    }
    if (!Kit.IsEmpty())
    {
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider]
        {
            Rider->ZoomLook(5.);
            Rider->HoldLook(true);
            Rider->RotateLook(-90., 13.);
        }), .1f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([ShotPrefix]
        {
            FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Side.png"),false,false);
        }), .9f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Rider,Key]
        {
            Rider->RotateLook(-46., -5.);
            Key(EKeys::W,IE_Pressed);
        }), .4f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([ShotPrefix]
        {
            FScreenshotRequest::RequestScreenshot(ShotPrefix+TEXT("Pedal.png"),false,false);
        }), 1.4f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Key,Rider]
        {
            Key(EKeys::W,IE_Released);
            Key(EKeys::R,IE_Pressed);
            Key(EKeys::R,IE_Released);
            Rider->HoldLook(false);
            Rider->CenterLook();
            Rider->ZoomLook(-5.);
        }), .4f));
    }
    return true;
}
#endif
