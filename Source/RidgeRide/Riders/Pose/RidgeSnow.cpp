#include "Vehicles/Bike/RidgeBike.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "HAL/IConsoleManager.h"
#include "SnowPose.h"

void ARidgeBike::AnimateSnow(const FRideState& From,const FRideState& To,double Blend,double DeltaSeconds)
{
    const auto& A = From.Rig == To.Rig ? From : To;
    const auto Mix = [Blend](double X,double Y){ return FMath::Lerp(X,Y,Blend); };
    const auto Angle = [Blend](double X,double Y){ return X + FMath::FindDeltaAngleDegrees(X,Y)*Blend; };
    const bool Pair = To.Rig == ERideRig::Skis;
    const double Face = To.bGoofy ? -1. : 1.;
    const double Edge = Mix(A.Lean,To.Lean);
    const double Style = Mix(A.Style,To.Style);
    const double Charge = Mix(A.JumpCharge,To.JumpCharge);
    const double Weight = Mix(A.WeightShift,To.WeightShift);
    const double Fall = FMath::SmoothStep(0.,.58,To.SnowRecovery);
    const double Turn = Angle(A.Turn,To.Turn);
    const double Flip = Angle(A.Flip,To.Flip);
    const FRotator Pose(Mix(A.Support.Pitch,To.Support.Pitch)+Flip,Turn,
        Mix(A.Support.Roll,To.Support.Roll)+Angle(A.TrickPose,To.TrickPose));
    const FVector Pivot(0,0,69);
    BikeVisual->SetRelativeLocationAndRotation(Pivot - FRotator(Flip,0,0).RotateVector(Pivot),Pose);
    const FTransform Frame = BikeVisual->GetComponentTransform();
    const FQuat Rotation = Frame.GetRotation();
    const auto At = [&](const FVector& P){ return Frame.TransformPosition(P); };
    const FSnowPose Action(Pair,Face,To.Move().Id,Style,Edge,Weight,Charge,Fall);
    const double Stance = Pair ? 0. : 90. * Face;
    const FVector Hip = At(Action.Hip);
    const FQuat Pelvis = Rotation * FRotator(0,Stance,0).Quaternion();
    const FQuat Spine = Rotation * Action.Spine;
    Hips->SetWorldLocationAndRotation(Hip,Pelvis);
    Torso->SetWorldLocationAndRotation(Hip + Spine.RotateVector(FVector(0,0,30)),Spine);
    Helmet->SetWorldLocation(Hip + Spine.RotateVector(FVector(5,0,64)));

    static const auto* Debug = IConsoleManager::Get().FindConsoleVariable(TEXT("ridge.BikeDebug"));
    const int32 Mode = Debug ? Debug->GetInt() : 0;
    for (int32 I=0; I<2; ++I)
    {
        const int32 Side = 2*I-1;
        const double FootX = Pair ? 0. : -Side*Face*27.;
        const FVector Center = At(Action.Center[I]) + FVector(0,0,Mix(A.BoardHeight[I],To.BoardHeight[I])-GetActorLocation().Z);
        const FQuat Deck = Rotation * Action.Deck[I];
        const double Length = SnowContact::HalfLength(To.Rig), Width = SnowContact::HalfWidth(To.Rig);
        for (int32 J=0; J<3; ++J)
        {
            auto* Part = SnowParts[3*I+J].Get();
            Part->SetVisibility(Pair || I == 0);
            if (I && !Pair) continue;
            const int32 Tip = J == 0 ? 0 : J == 1 ? 1 : -1;
            Part->SetWorldLocationAndRotation(Center+Deck.RotateVector(FVector(Tip*(Length-7.),0,Tip ? 3.65 : 1.4)),
                Deck*FRotator(16.*Tip,0,0).Quaternion());
            Part->SetRelativeScale3D(FVector(Tip ? 16. : 2.*Length-28.,2.*Width,2.8)*.01);
        }
        const FQuat BootRot = Deck * FRotator(0,Pair ? 0. : Stance+Side*14.,0).Quaternion();
        const FVector Foot = Center + Deck.RotateVector(FVector(FootX,0,11.));
        for (int32 J=0; J<2; ++J)
        {
            auto* Binding = SnowParts[6+I+J*2].Get();
            Binding->SetVisibility(true);
            Binding->SetWorldLocationAndRotation(Foot+BootRot.RotateVector(J ? FVector(-12,0,1) : FVector(0,0,-6)),BootRot);
            Binding->SetRelativeScale3D(J ? FVector(.04,.15,.13) : FVector(.29,.16,.045));
        }
        PlaceLeg(Side,Hip+Pelvis.RotateVector(FVector(0,Side*11,0)),Foot,
            BootRot.RotateVector(FVector(1,Side*.35,.25)),BootRot);
        const FVector Shoulder = Hip + Spine.RotateVector(FVector(0,Side*18,46));
        const double Open = Pair ? Action.Spread : .42;
        FVector Hand = Shoulder + Spine.RotateVector(FVector(20.-Open*18.,Side*(23.+Open*35.),-45.+65.*Open));
        if (Action.Grab > 0. && (Action.Both || Side == Action.Hand))
        {
            const FVector Target = At(Side == Action.Hand ? Action.Target : Action.Other);
            Hand = FMath::Lerp(Hand,Target,Action.Grab);
            if (Mode) DrawDebugPoint(GetWorld(),Target,10,FColor::Orange,false,-1,1);
        }
        Hand = Shoulder + (Hand-Shoulder).GetClampedToMaxSize(64.);
        const FVector Arm = Hand-Shoulder;
        const FVector Bend = FVector::VectorPlaneProject(Spine.RotateVector(FVector(-1,Side*.8,0)),Arm.GetSafeNormal()).GetSafeNormal();
        const FVector Elbow = (Hand+Shoulder)*.5 + Bend*FMath::Sqrt(FMath::Max(0.,1024.-Arm.SizeSquared()*.25));
        for (int32 J=0; J<2; ++J)
        {
            const FVector Start = J ? Elbow : Shoulder, End = J ? Hand : Elbow;
            auto* Part = ArmParts[3*I+J].Get();
            Part->SetWorldLocationAndRotation((Start+End)*.5,FQuat::FindBetweenNormals(FVector::UpVector,(End-Start).GetSafeNormal()));
            Part->SetRelativeScale3D(FVector(.105,.105,(End-Start).Size()*.01));
        }
        ArmParts[3*I+2]->SetWorldLocation(Hand);
        if (Mode)
        {
            DrawDebugPoint(GetWorld(),Hand,8,FColor::White,false,-1,1);
            DrawDebugPoint(GetWorld(),Foot,8,FColor::Cyan,false,-1,1);
            DrawDebugLine(GetWorld(),Foot,Foot+BootRot.GetForwardVector()*22,FColor::Yellow,false,-1,1,2);
        }
    }
    if (Mode == 2) PlaceCamera(FVector(0,0,83),FVector(0,270,83),FRotator(0,-90,0));
    else
    {
        // A small offset shows the stance and both bindings even when tracking straight.
        const double Azimuth = Pair ? -9. : -Face*21.;
        FollowTerrain(GetActorLocation(), DeltaSeconds, Azimuth);
    }
}
