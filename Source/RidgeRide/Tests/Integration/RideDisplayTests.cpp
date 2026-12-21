#if WITH_DEV_AUTOMATION_TESTS
#include "Vehicles/Bike/RideDisplay.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Framework/RideAssets.h"
#include "GameFramework/PlayerController.h"
#include "Loadout/RidgeCatalog.h"
#include "Misc/AutomationTest.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Player/Input/RidgeViewport.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Simulation/Common/SnowContact.h"
#include "Tests/RidgeTestOutput.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

namespace RideDisplayTest
{
    struct FSeat
    {
        ARidgeBike* Pawn=nullptr;
        const FRidgeItem *Rider=nullptr,*Cycle=nullptr,*Snow=nullptr;
        const FRidgeItem& Active() const { return Pawn->GetBikeState().SnowRig() ? *Snow : *Cycle; }

        UStaticMeshComponent* Part(FName Name) const
        {
            return Cast<UStaticMeshComponent>(Pawn->GetDefaultSubobjectByName(Name));
        }

        bool Measure(double& Error,double& Height,bool& Rendered) const
        {
            const auto& S=Pawn->GetBikeState();
            if (Pawn->IsHidden() || !S.bAtGate || !S.bGrounded) return false;
            auto Visible=[&](FName Name,bool Expected)
            {
                const auto* P=Part(Name);
                return P && P->IsVisible()==Expected && (!Expected ||
                    (P->GetSceneProxy() && !P->bHiddenInGame && P->Bounds.SphereRadius>0.));
            };
            for (const TCHAR* Name : {TEXT("Helmet"),TEXT("Torso"),TEXT("LeftBoot"),TEXT("RightBoot")})
                if (!Visible(Name,true)) return false;
            for (const TCHAR* Name : {TEXT("FrontWheel"),TEXT("RearWheel"),TEXT("Frame"),TEXT("Handlebar")})
                if (!Visible(Name,!S.SnowRig())) return false;
            for (int32 I=0;I<10;++I)
                if (!Visible(FName(*FString::Printf(TEXT("Snow%d"),I)),
                    S.SnowRig() && (I<3 || I>=6 || S.Rig==ERideRig::Skis))) return false;

            // Stationary gate: the displayed step and the interpolated pose
            // coincide. Check both axles, or every independent deck bottom.
            Error=FVector::Dist(S.Position,Pawn->GetActorLocation());
            if (!S.SnowRig())
            {
                const FRideBounds Body(S);
                for (int32 Sign : {-1,1})
                {
                    const auto* Wheel=Part(Sign==1 ? TEXT("FrontWheel") : TEXT("RearWheel"));
                    Error=FMath::Max(Error,FVector::Dist(Body.Axle(Sign),Wheel->GetComponentLocation()));
                    const FVector Extent=Wheel->GetStaticMesh()->GetBoundingBox().GetExtent()*Wheel->GetComponentScale();
                    Error=FMath::Max(Error,(Extent-FVector(BikeContact::Radius,BikeContact::Radius,BikeContact::HalfWidth)).GetAbsMax());
                }
            }
            else
            {
                const bool Pair=S.Rig==ERideRig::Skis;
                const FRotator R(S.Support.Pitch,S.Yaw,S.Support.Roll);
                for (int32 I=0;I<(Pair ? 2 : 1);++I)
                {
                    const auto* Deck=Part(I ? TEXT("Snow3") : TEXT("Snow0"));
                    const FVector Base=FVector(S.Position.X,S.Position.Y,S.BoardHeight[I])+R.RotateVector(FVector(0.,Pair ? SnowContact::Lane(I) : 0.,0.));
                    for (double Sign : {-1.,1.})
                    {
                        const auto B=Deck->GetStaticMesh()->GetBoundingBox();
                        const FVector Edge=Deck->GetComponentTransform().TransformPosition(FVector(0.,Sign*B.GetExtent().Y,B.Min.Z));
                        Error=FMath::Max(Error,FVector::Dist(Edge,Base+R.RotateVector(FVector(0.,Sign*SnowContact::HalfWidth(S.Rig),0.))));
                    }
                }
            }
            const auto* PC=Cast<APlayerController>(Pawn->GetController());
            const auto* Head=Part(TEXT("Helmet"));
            const auto* Gear=Part(S.SnowRig() ? TEXT("Snow0") : TEXT("RearWheel"));
            FVector2D A,B;
            if (!PC || !PC->GetLocalPlayer() || !PC->ProjectWorldLocationToScreen(Head->GetComponentLocation(),A,true) ||
                !PC->ProjectWorldLocationToScreen(Gear->GetComponentLocation(),B,true)) return false;
            int32 W=0,H=0;
            PC->GetViewportSize(W,H);
            auto InView=[&](FVector2D P)
            {
                const auto Size=PC->GetLocalPlayer()->Size;
                return P.X>=0 && P.Y>=0 && P.X<W*Size.X && P.Y<H*Size.Y;
            };
            Height=FMath::Abs(A.Y-B.Y);
            const double Last=FMath::Min(Head->GetLastRenderTimeOnScreen(),Gear->GetLastRenderTimeOnScreen());
            Rendered=Last>0. && Pawn->GetWorld()->GetTimeSeconds()-Last<=.25;
            return InView(A) && InView(B) && Height>=12. && Error<=.05;
        }
    };

    struct FRun
    {
        FSeat Seats[2];
        int32 Round=0,Frames=0,Held=0;
        bool Applied[2]{},Seen[2]{},Deferred=false,Peer=false;
        uint64 Target=0;
        double Start=FPlatformTime::Seconds();
        FString Failure;
        FString Rows=TEXT("round,seat,frame,target,step,swap,id,delay_seat,held,detail,rendered,height_px,contact_error_cm,cook_x_cm,cook_y_cm,cook_z_cm,nominal_cm,contact_cm\n");

        int32 Late() const { return Round==1 || Round==4 ? 0 : 1; }
        int32 Index(const ARidgeBike& Bike) const
        {
            return Seats[0].Pawn==&Bike ? 0 : Seats[1].Pawn==&Bike ? 1 : INDEX_NONE;
        }

        void Advance()
        {
            if (++Round>4) return;
            Target=Seats[0].Pawn->DisplayStep()+1;
            Held=Frames=0;
            Deferred=Peer=false;
            for (int32 I=0;I<2;++I)
            {
                Seen[I]=Applied[I]=false;
                Seats[I].Pawn->GetSimulation().Enqueue({(Target-.5)*FBikeSimulation::Step,ERideAction::NextRig,1.f});
            }
        }

        void Sample(URidgeViewport& View)
        {
            if (!Failure.IsEmpty() || Round>4) return;
            if (!Round)
            {
                for (int32 I=0;I<2;++I)
                {
                    const auto& Seat=Seats[I];
                    if (!Cast<USkeletalMesh>(View.RideMesh(I,*Seat.Rider)) ||
                        !Cast<UStaticMesh>(View.RideMesh(I,*Seat.Cycle)) ||
                        !Cast<UStaticMesh>(View.RideMesh(I,*Seat.Snow))) return;
                }
                Advance();
                return;
            }
            if (Seats[0].Pawn->DisplayStep()<Target) return;
            ++Frames;
            for (int32 I=0;I<2;++I)
            {
                const auto& Seat=Seats[I];
                const auto& State=Seat.Pawn->GetBikeState();
                const auto& Item=Seat.Active();
                const auto* Mesh=Cast<UStaticMesh>(View.RideMesh(I,Item));
                const FVector D=Mesh ? Mesh->GetBoundingBox().GetSize() : FVector::ZeroVector;
                const double Nominal=.1*(State.SnowRig() ? Item.LengthMm : Item.WheelbaseMm);
                const double Contact=2.*(State.SnowRig() ? SnowContact::HalfLength(State.Rig) : BikeContact::HalfBase);
                bool Rendered=false;
                double Height=0.,Error=0.;
                const bool Valid=Seat.Measure(Error,Height,Rendered);
                Rows+=FString::Printf(TEXT("%d,%d,%llu,%llu,%llu,%llu,%s,%d,%d,%d,%d,%.4f,%.8f,%.4f,%.4f,%.4f,%.4f,%.4f\n"),
                    Round,I+1,uint64(GFrameCounter),Target,Seat.Pawn->DisplayStep(),State.SwapStep,*Item.Id,
                    Late()+1,Held,int32(Applied[I]),int32(Rendered),Height,Error,D.X,D.Y,D.Z,Nominal,Contact);
                if (!Valid || State.SwapStep!=Target || State.SnowRig()!=(Round%2==0) ||
                    Seat.Pawn->DisplayStep()!=Seats[0].Pawn->DisplayStep() || !Mesh || Mesh->GetPathName()!=Item.Mesh ||
                    D.GetMin()<=0. || (State.SnowRig() && FMath::Abs(D.Y-Nominal)>.05))
                {
                    Failure=FString::Printf(TEXT("Invalid silhouette, contact or delivery at round %d seat %d frame %d"),Round,I+1,Frames);
                    return;
                }
                Seen[I]|=Rendered;
            }
            if (Held>0 && Held<=8 && !Applied[Late()] && Applied[1-Late()]) Peer=true;
            if (Frames==5) FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/
                FString::Printf(TEXT("Gear%d.png"),Round),true,false);
            if (Frames>=12 && Applied[0] && Applied[1] && Seen[0] && Seen[1])
            {
                if (Held!=8 || !Deferred || !Peer) Failure=TEXT("No independent late detail transition");
                else Advance();
            }
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideDisplayTest,"RidgeDisplay.Loadout",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter | EAutomationTestFlags::NonNullRHI)

bool FRideDisplayTest::RunTest(const FString&)
{
    auto* View=Cast<URidgeViewport>(GEngine->GameViewport.Get());
    if (!TestTrue(TEXT("Two active split views"),View && View->GetGameInstance()->GetLocalPlayers().Num()==2 &&
        View->GetCurrentSplitscreenConfiguration()==ESplitScreenType::TwoPlayer_Vertical)) return false;
    auto R=MakeShared<RideDisplayTest::FRun>();
    for (int32 I=0;I<2;++I)
    {
        const auto* PC=View->GetGameInstance()->GetLocalPlayers()[I]->GetPlayerController(View->GetWorld());
        auto& Seat=R->Seats[I];
        Seat.Pawn=PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
        if (!TestTrue(TEXT("Gate with both proxies"),Seat.Pawn && RideDisplay::HasProxy(*Seat.Pawn) &&
            Seat.Pawn->GetBikeState().bAtGate && Seat.Pawn->GetBikeState().Rig==(I ? ERideRig::Skis : ERideRig::Board))) return false;
        const auto& Selection=View->GetSelection(I);
        Seat.Cycle=&RidgeCatalog::At(ERidgeKind::Bike,Selection.Bike);
        Seat.Snow=&Selection.EquipmentItem();
        Seat.Rider=&RidgeCatalog::At(ERidgeKind::Rider,Selection.Rider);
        TestFalse(TEXT("Wrong object rejected"),RideDisplay::Apply(*Seat.Pawn,*Seat.Snow,Seat.Pawn));
    }
    const FVector Views[]={FVector(-3000.,0.,0.),FVector(3000.,0.,0.)};
    RideAssets::FPool Opponent(27,{1024ll<<20,1024ll<<20});
    const auto Demand=[&](double X)
    {
        const auto& S=R->Seats[0];
        return Opponent.Ride(2,*S.Rider,*S.Cycle,S.Snow,false,FVector(X,0.,0.),Views);
    };
    TestTrue(TEXT("Beyond both views"),!Demand(0.).Generation && !Opponent.Count());
    const auto Near=Demand(1800.);
    TestTrue(TEXT("Right acquires and retains"),Near.Generation && Opponent.Count()==3 && Demand(1680.)==Near);
    TestTrue(TEXT("Evict after hysteresis"),!Demand(1679.).Generation && !Opponent.Count() &&
        Opponent.Status(Near)==RideAssets::EStatus::Expired);
    const auto Left=Demand(-1800.);
    TestTrue(TEXT("Left reacquires independently"),Left.Generation>Near.Generation && Opponent.Count()==3);
    Opponent.Drop(2);
    TestTrue(TEXT("Coalesced before I/O"),!Opponent.Reads && !Opponent.Count());

    RideDisplay::Hold=[R](const ARidgeBike& Bike)
    {
        if (R->Round<1 || R->Round>4 || R->Index(Bike)!=R->Late() ||
            Bike.DisplayStep()<R->Target || R->Held>=8) return false;
        ++R->Held;
        return true;
    };
    RideDisplay::Observe=[R](const ARidgeBike& Bike,const FRidgeItem& Item,UObject* Mesh)
    {
        const int32 I=R->Index(Bike);
        if (I<0 || !R->Round || R->Round>4 || Bike.DisplayStep()<R->Target || Item.Kind==ERidgeKind::Rider) return;
        if (Item.Id!=R->Seats[I].Active().Id) R->Failure=TEXT("Wrong selection on delivery");
        if (I==R->Late() && !Mesh && R->Held>0) R->Deferred=true;
        R->Applied[I]=Mesh!=nullptr;
    };
    const auto Tick=FCoreDelegates::OnEndFrame.AddLambda([=]{ R->Sample(*View); });
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]()
    {
        if (R->Failure.IsEmpty() && R->Round<=4 && FPlatformTime::Seconds()-R->Start<30.) return false;
        FCoreDelegates::OnEndFrame.Remove(Tick);
        RideDisplay::Hold=nullptr;
        RideDisplay::Observe=nullptr;
        TestTrue(TEXT("Display observations"),FFileHelper::SaveStringToFile(R->Rows,
            *(RidgeTestOutput::Directory()/TEXT("ride-display.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM));
        if (!R->Failure.IsEmpty()) AddError(R->Failure);
        TestTrue(TEXT("Two swaps each way with alternate late seats"),R->Round==5);
        return true;
    })));
    return true;
}
#endif
