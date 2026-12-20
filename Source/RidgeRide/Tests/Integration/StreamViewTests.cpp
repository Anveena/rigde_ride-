#if WITH_DEV_AUTOMATION_TESTS
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Framework/RidgeGameMode.h"
#include "Framework/RideStreaming.h"
#include "GameFramework/PlayerController.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Simulation/Common/RideUnits.h"
#include "Tests/RidgeTestOutput.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Collision/WorldQuery.h"
#include "World/Environment/ObjectDisplay.h"
#include "World/Protocol/ObjectAssembly.h"
#include "World/Protocol/SpatialAssembly.h"

namespace StreamViewTest
{
    struct FTarget
    {
        uint64 Id=0,Contact=0,First=0;
        FString Label;
        bool Panel=false,Model=false;
    };

    struct FRun
    {
        uint64 Start=0;
        double Wall=FPlatformTime::Seconds();
        int32 Held=0,Seen=0,Late=0;
        bool Peer=false,Road=false,Flight=false,Barrier=false;
        FTarget Targets[2][3];
        FString Reference=TEXT("seat,id,contact,speed_kmh\n");
        FString Sight=TEXT("seat,id,first,distance_cm,sight_cm,width,height,speed_kmh,ticket,frame,x1,y1,x2,y2\n");
        FString Frames=TEXT("frame,seconds,step,seat,x,y,z,speed_kmh,ticket,waiting,held,wall_panel,wall_model\n");
        FString Error;
    };

    FVector Point(int32 I,double X,double Y=0.,double Z=0.)
    {
        return I ? FVector(38000.-X,5000.-Y,Z) : FVector(X,Y-5000.,Z);
    }

    void Launch(FBikeSimulation& Bike,int32 I,uint64 Safe)
    {
        Bike.ApplyStart(ERideRig::Bike,Point(I,0.),I ? 180. : 0.,RideUnits::FromKmh(95.),0.);
        Bike.Enqueue({(Safe+.5)*FBikeSimulation::Step,ERideAction::Pedal,1.f});
    }

    // Freeze the first contact with each part using the unpartitioned scene.
    bool Reference(FRun& R)
    {
        WorldMessages::FAssembly All;
        All.Boxes.Add(FBox(FVector(-4000000.),FVector(4000000.)));
        const auto& W=FRideWorld::Get();
        if (!All.Load(*W.Partition,W.Contacts,R.Error) || All.Scene.Bodies.Num()!=6) return false;
        TGuardValue<const FContactScene*> Scope(FContactScene::Probe,&All.Scene);
        FBikeSimulation Riders[2];
        TArray<FBikeSimulation*> Pair;
        for (int32 I=0;I<2;++I)
        {
            Pair.Add(&Riders[I]);
            Riders[I].SetIdentity({101u+I,201u+I,1u+I,1});
            Riders[I].Start(0.,RideSurface::Start(0.));
            Launch(Riders[I],I,0);
            for (int32 K=0;K<3;++K)
            {
                auto& T=R.Targets[I][K];
                T.Label=FString(I ? TEXT("Right") : TEXT("Left"))+
                    (K==0 ? TEXT("Ramp") : K==1 ? TEXT("Landing") : TEXT("Wall"));
                T.Id=ObjectAssembly::StableId(TCHAR_TO_ANSI(*T.Label));
            }
        }
        int32 Count=0;
        for (uint64 Step=1;Step<=1500 && Count<6;++Step)
        {
            for (auto& Bike : Riders) Bike.AdvanceTo(Step*FBikeSimulation::Step,FRideTuning{});
            FBikeInteractions::Resolve(Pair);
            for (int32 I=0;I<2;++I)
            {
                const auto& S=Riders[I].GetState();
                if (S.WorldHit.Step!=Step || !All.Scene.Bodies.IsValidIndex(S.WorldHit.Body)) continue;
                for (auto& T : R.Targets[I])
                    if (!T.Contact && All.Scene.Bodies[S.WorldHit.Body].Id==T.Id)
                    {
                        T.Contact=Step;
                        ++Count;
                        R.Reference+=FString::Printf(TEXT("%d,%s,%llu,%.6f\n"),I+1,*T.Label,Step,RideUnits::ToKmh(S.Speed));
                    }
            }
        }
        RideSurface::ResetSupportCursor();
        return Count==6;
    }

    // Require a recent on-screen render, two target hits with no occluder,
    // and a resolvable projected extent in this seat's actual view rectangle.
    bool Readable(APlayerController& PC,int32 I,int32 K,uint64 Id,FVector2D& A,FVector2D& B)
    {
        FVector Origin;
        FRotator View;
        PC.GetPlayerViewPoint(Origin,View);
        int32 Width=0,Height=0;
        PC.GetViewportSize(Width,Height);
        const auto Size=PC.GetLocalPlayer()->Size;
        const auto Query=RideQuery::FQuery::Current();
        auto InView=[&](const FVector& P,FVector2D& Pixel)
        {
            if (!PC.ProjectWorldLocationToScreen(P,Pixel,true) ||
                Pixel.X<0. || Pixel.Y<0. || Pixel.X>=Width*Size.X || Pixel.Y>=Height*Size.Y) return false;
            const auto Ray=Query.Occlusion(Origin,P+(P-Origin).GetSafeNormal());
            return Ray.Status==RideQuery::EStatus::Ready && !Ray.Hits.IsEmpty() && Ray.Hits[0].Id==Id;
        };
        if (K==0) return InView(Point(I,13060.,-410.,8.7),A) && InView(Point(I,14140.,410.,165.3),B);
        if (K==1) return InView(Point(I,14540.,-1080.,23.85),A) && InView(Point(I,15260.,1080.,129.15),B);
        return InView(Point(I,19000.,-440.,360.),A) && InView(Point(I,19000.,440.,600.),B);
    }

    void Shot(const TCHAR* Name)
    {
        FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/Name,true,false);
    }

    bool Save(const TCHAR* Name,const FString& Data)
    {
        return FFileHelper::SaveStringToFile(Data,*(RidgeTestOutput::Directory()/Name),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
}

IMPLEMENT_COMPLEX_AUTOMATION_TEST(FStreamView,"RidgeStreaming.Views",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

void FStreamView::GetTests(TArray<FString>& Names,TArray<FString>& Commands) const
{
    for (const TCHAR* Name : {TEXT("LateLeft"),TEXT("LateRight")}) { Names.Add(Name); Commands.Add(Name); }
}

bool FStreamView::RunTest(const FString& Case)
{
    using namespace StreamViewTest;
    auto* Viewport=GEngine->GameViewport.Get();
    auto* World=Viewport->GetWorld();
    auto* Mode=World->GetAuthGameMode<ARidgeGameMode>();
    if (!TestTrue(TEXT("Split streamed session"),Mode && Mode->Streaming && Mode->Riders.Num()==2 &&
        Viewport->GetCurrentSplitscreenConfiguration()==ESplitScreenType::TwoPlayer_Vertical &&
        Mode->InitialPositions.IsEmpty() && FApp::CanEverRender())) return false;
    auto R=MakeShared<FRun>();
    R->Late=Case==TEXT("LateRight");
    if (!Reference(*R) || !Save(TEXT("view-reference.csv"),R->Reference))
    {
        AddError(TEXT("Incomplete full-scene contact sample ")+R->Error+R->Reference);
        return false;
    }
    R->Start=Mode->Clock.StepIndex();
    UE_LOG(LogTemp,Display,TEXT("StreamView start=%llu late=%d"),R->Start,R->Late+1);
    for (int32 I=0;I<2;++I)
    {
        auto* Bike=Mode->Riders[I].Get();
        Launch(Bike->GetSimulation(),I,R->Start);
        Bike->CenterLook();
    }
    const auto Stream=Mode->Streaming;
    Stream->ReverseCompletion(R->Late==0);
    // Fixture-only UE path. Partition v1 carries costs, never a mesh path.
    FRideStreaming::DecorateForTest=[](FWorldVisual& V)
    {
        if (V.Part!=ObjectAssembly::StableId("Wall")) return;
        V.Mesh=TEXT("/Engine/BasicShapes/Cube.Cube");
        V.Size=V.Panel.Bounds.GetSize();
        V.Origin=V.Panel.Bounds.GetCenter()-FVector(0.,0.,V.Size.Z*.5);
    };
    const auto Tick=FWorldDelegates::OnWorldPostActorTick.AddLambda([=](UWorld* W,ELevelTick,float)
    {
        if (W!=World || !R->Error.IsEmpty()) return;
        const auto P=Stream->Inspect();
        const uint64 Step=P.Safe-R->Start;
        const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
        // Delay exactly one newly submitted ramp, before the next pump
        // can mark it ready. Keep the other seat's render path unmodified.
        UPrimitiveComponent* Panels[2][3]{};
        UInstancedStaticMeshComponent* Models[2]{};
        for (TActorIterator<ARidgeObjectBatch> It(W);It;++It)
        {
            if (It->InstanceIds.Num()!=1) continue;
            for (int32 I=0;I<2;++I)
            for (int32 K=0;K<3;++K)
            {
                if (It->InstanceIds[0]!=R->Targets[I][K].Id) continue;
                if (I==R->Late && K==0 && R->Held<=8)
                {
                    It->SetActorHiddenInGame(R->Held<8);
                    if (Step || !P.Waiting) R->Error=TEXT("Both seats must wait for the missing key silhouette");
                    if (++R->Held==6) Shot(TEXT("Held.png"));
                }
                if (It->IsHidden()) continue;
                auto* C=Cast<UPrimitiveComponent>(It->GetRootComponent());
                if (!C || !C->IsVisible() || !C->GetSceneProxy()) continue;
                if (auto* M=Cast<UInstancedStaticMeshComponent>(C)) Models[I]=M;
                else Panels[I][K]=C;
            }
        }
        if (R->Held>1 && R->Held<=8 && Panels[1-R->Late][0] && !Panels[R->Late][0]) R->Peer=true;
        for (int32 I=0;I<2;++I)
        {
            auto& Bike=Mode->Riders[I]->GetSimulation();
            auto* PC=Cast<APlayerController>(Mode->Riders[I]->GetController());
            if (!PC || !PC->GetLocalPlayer() || Bike.GetStepIndex()!=P.Safe || P.Safe!=Mode->Clock.StepIndex())
            {
                R->Error=TEXT("Seat or clock divergence");
                return;
            }
            const auto& S=Bike.GetState();
            R->Frames+=FString::Printf(TEXT("%llu,%.6f,%llu,%d,%.6f,%.6f,%.6f,%.6f,%llu,%d,%d,%d,%d\n"),
                uint64(GFrameCounter),FPlatformTime::Seconds()-R->Wall,Step,I+1,S.Position.X,S.Position.Y,S.Position.Z,
                RideUnits::ToKmh(S.Speed),P.Ticket,int32(P.Waiting),R->Held,int32(Panels[I][2]!=nullptr),int32(Models[I]!=nullptr));
            if (!Step) continue;
            for (int32 K=0;K<3;++K)
            {
                auto& T=R->Targets[I][K];
                if (Step>=T.Contact) continue;
                auto* C=Panels[I][K];
                auto* Model=K==2 ? Models[I] : nullptr;
                const auto* Body=Scene.Bodies.FindByPredicate([&](const FContactBody& B){return B.Id==T.Id;});
                if (Body && !C && !Model) R->Error=TEXT("Published body missing render proxy ")+T.Label;
                if (!Body) continue;
                if (C) T.Panel=true;
                if (Model && !C && !T.Model)
                {
                    FTransform Transform;
                    if (!T.Panel || !Model->GetInstanceTransform(0,Transform,true) ||
                        !Transform.GetLocation().Equals(Body->Bounds.GetCenter(),.01) ||
                        !(Transform.GetScale3D()*100.).Equals(Body->Bounds.GetSize(),.01))
                        R->Error=TEXT("Mesh anchor, size or panel transition ")+T.Label;
                    T.Model=true;
                    UE_LOG(LogTemp,Display,TEXT("StreamView model seat=%d step=%llu id=%s"),I+1,Step,*T.Label);
                }
                if (!C) C=Model;
                if (T.First || !C || C->GetLastRenderTimeOnScreen()<=0. || W->GetTimeSeconds()-C->GetLastRenderTimeOnScreen()>.25) continue;
                FVector2D A,B;
                if (!Readable(*PC,I,K,T.Id,A,B)) continue;
                const double Width=FMath::Abs(B.X-A.X),Height=FMath::Abs(B.Y-A.Y);
                if (Width<12. || Height<3.) continue;
                T.First=Step;
                ++R->Seen;
                const double Distance=I ? S.Position.X-Body->Bounds.Max.X : Body->Bounds.Min.X-S.Position.X;
                const double Sight=1200.+.75*S.Speed+S.Speed*S.Speed/800.;
                R->Sight+=FString::Printf(TEXT("%d,%s,%llu,%.6f,%.6f,%.4f,%.4f,%.6f,%llu,%llu,%.3f,%.3f,%.3f,%.3f\n"),
                    I+1,*T.Label,Step,Distance,Sight,Width,Height,RideUnits::ToKmh(S.Speed),P.Ticket,uint64(GFrameCounter),A.X,A.Y,B.X,B.Y);
                if (Distance<Sight || T.Contact<Step+90) R->Error=TEXT("Late silhouette ")+T.Label;
            }
            if (I==0)
            {
                if (!R->Road && R->Seen==6) { Shot(TEXT("Road.png")); R->Road=true; }
                else if (!R->Flight && !S.bGrounded && S.TakeoffStep>R->Start && P.Safe>=S.TakeoffStep+18)
                { Shot(TEXT("Flight.png")); R->Flight=true; }
                else if (!R->Barrier && S.LandingStep>R->Start && S.Position.X>17000.)
                { Shot(TEXT("Barrier.png")); R->Barrier=true; }
            }
        }
    });
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        const auto P=Stream->Inspect();
        if (R->Error.IsEmpty() && P.Safe<R->Start+R->Targets[0][2].Contact+20 &&
            FPlatformTime::Seconds()-R->Wall<40.) return false;
        FWorldDelegates::OnWorldPostActorTick.Remove(Tick);
        FRideStreaming::DecorateForTest=nullptr;
        Stream->ReverseCompletion(false);
        TestTrue(TEXT("Save observations"),Save(TEXT("view-first.csv"),R->Sight) && Save(TEXT("view-frames.csv"),R->Frames));
        if (!R->Error.IsEmpty()) AddError(R->Error);
        TestTrue(TEXT("Exactly one delayed view and six early recognitions"),R->Held==9 && R->Peer && R->Seen==6);
        TestTrue(TEXT("Approach, flight and final barrier"),R->Road && R->Flight && R->Barrier);
        for (int32 I=0;I<2;++I)
        {
            const auto& S=Mode->Riders[I]->GetSimulation().GetState();
            const auto& T=R->Targets[I];
            TestTrue(TEXT("Natural launch, landing and wall transition"),T[2].Model &&
                S.TakeoffStep>R->Start+T[0].Contact && S.LandingStep==R->Start+T[1].Contact &&
                S.Impact.Step==R->Start+T[2].Contact);
            if (const auto* Trace=Mode->Trace(I))
                for (const auto& Event : Trace->Events)
                    UE_LOG(LogTemp,Display,TEXT("StreamView event seat=%d %s"),I+1,*Event);
        }
        if (!HasAnyErrors())
            UE_LOG(LogTemp,Display,TEXT("StreamView PASS held=8 seen=%d elapsed=%.6f"),R->Seen,FPlatformTime::Seconds()-R->Wall);
        return true;
    })));
    return true;
}
#endif
