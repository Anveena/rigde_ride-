#include "RidgeBike.h"
#include "World/Terrain/RideSurface.h"
#include "Player/Camera/RideCamera.h"
#include "Camera/CameraComponent.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/PlayerController.h"

void ARidgeBike::SetLookAxis(bool bHorizontal, float Value)
{
    if (bHorizontal)
    {
        LookInput.X = Value;
    }
    else
    {
        LookInput.Y = Value;
    }
}

void ARidgeBike::RotateLook(double Yaw, double Pitch)
{
    if (Yaw == 0. && Pitch == 0.) return;
    LookOffset.X = FMath::UnwindDegrees(LookOffset.X + Yaw);
    LookOffset.Y = FMath::Clamp(LookOffset.Y + Pitch, -85., 80.);
    LookIdle = 0.;
}

void ARidgeBike::CenterLook()
{
    LookOffset = FVector2D::ZeroVector;
    LookIdle = 0.;
    bSnapSlope = true;
}

void ARidgeBike::ZoomLook(double Steps)
{
    DesiredDistance = FMath::Clamp(DesiredDistance - Steps * 50., 300.,
        RideSurface::HasGuide() ? 1300. : 900.);
}

void ARidgeBike::UpdateLook(double DeltaSeconds)
{
    LookDistance = FMath::FInterpTo(LookDistance, DesiredDistance, DeltaSeconds, 12.);
    if (const auto* PC = Cast<APlayerController>(GetController()))
    {
        const ULocalPlayer* Player = PC->GetLocalPlayer();
        const bool Mountain = RideSurface::HasGuide();
        float Fov = Mountain ? 102.f : 95.f;
        if (bLabCamera) Fov = FMath::Lerp(95.f, 102.f, float(RideCamera::CloseWeight(LookDistance)));
        if (Player && Player->Size.X < 1. && Player->Size.Y > 0.)
        {
            int32 Width = 0, Height = 0;
            PC->GetViewportSize(Width, Height);
            if (Height > 0)
            {
                // A wide split seat needs the same vertical clearance as solo at close zoom.
                const double Aspect = Width * Player->Size.X / (Height * Player->Size.Y);
                Fov = FMath::Max(Fov, RideCamera::LensFov(Aspect, Camera->AspectRatio, Mountain ? 84. : 76.));
            }
        }
        Camera->SetFieldOfView(Fov);
    }
    if (!LookInput.IsNearlyZero())
    {
        RotateLook(LookInput.X * 200. * DeltaSeconds, LookInput.Y * 105. * DeltaSeconds);
    }
    else if (!bHoldLook)
    {
        LookIdle += DeltaSeconds;
        if (LookIdle <= 1.5) return;
        LookOffset.X = FMath::FInterpTo(LookOffset.X, 0., DeltaSeconds, 6.);
        LookOffset.Y = FMath::FInterpTo(LookOffset.Y, 0., DeltaSeconds, 6.);
    }
}

void ARidgeBike::FollowTerrain(const FVector& Position, double DeltaSeconds, double YawBias, double BikePitch, double Flip)
{
    const bool Mountain = RideSurface::HasGuide();
    if (Mountain && !bHoldLook && (LookOffset.IsNearlyZero(.1) || LookIdle > 1.5))
    {
        const double Lead = TrailView.YawLead(FVector2D(Position), GetActorRotation().Yaw);
        TrailYaw = bSnapSlope ? Lead : FMath::Lerp(TrailYaw, Lead, 1. - FMath::Exp(-8. * DeltaSeconds));
    }
    const double Yaw = LookOffset.X + YawBias + TrailYaw;
    const double Grade = RideCamera::TerrainGrade(Position, GetActorRotation().Yaw + Yaw);
    const double Target = RideCamera::FollowPitch(Grade);
    // Only smooth the terrain. Feeding the collision-adjusted pitch back into
    // this filter made the camera stay pointed down after rotating past a bank.
    SlopePitch = bSnapSlope ? Target : RideCamera::SmoothPitch(SlopePitch, Target, DeltaSeconds);
    bSnapSlope = false;
    // At short distances the normal chase framing crops the rear wheel.
    const double NearWeight = RideCamera::CloseWeight(LookDistance);
    // Keep more road above the rider on descents, and leave space for the
    // rear wheel below the rider on climbs.
    // At a lip the camera already sees the descent while the front wheel
    // still points up. Leave room for the rear tyre without tracking flips.
    const double Lift = FMath::SmoothStep(-10., 12., BikePitch) * FMath::SmoothStep(13., 19., -SlopePitch);
    const double NearHeight = 80. + 98. * FMath::SmoothStep(3., 27., -SlopePitch) - 32. * Lift;
    // Frame the whole rotation around the axles. Keep the horizon and the
    // player's selected zoom unchanged when the rider comes upright again.
    const double Rotation = FMath::SmoothStep(0., 70., FMath::Abs(FMath::UnwindDegrees(Flip)));
    const double Height = FMath::Lerp(NearHeight, 85., Rotation);
    const FVector Focus(0., 0., FMath::Lerp(125., Height, NearWeight));
    const double Distance = LookDistance + 95. * NearWeight * Rotation;
    const double Pitch = FMath::Clamp(SlopePitch - .5 * AirViewPitch + LookOffset.Y, -86., 65.);
    // Frame the rider below centre so the next bend is visible above them.
    const double Framing = FMath::Lerp(Mountain ? 13. : 12., 5., NearWeight);
    const double BoomPitch = FMath::Clamp(Pitch - Framing, -87., 45.);
    const FVector Arm = FRotator(BoomPitch, Yaw, 0.).Vector() * -Distance;
    PlaceCamera(Focus, Focus + Arm, FRotator(Pitch, Yaw, 0.));
}

void ARidgeBike::PlaceCamera(FVector Focus, FVector Eye, FRotator View)
{
    if (Review.Camera && bReview)
    {
        const double Angles[]={0.,-48.,90.,148.,0.};
        const double Pitch=Review.Camera==4 ? -78. : -9.;
        Focus=FVector(0.,0.,92.);
        View=FRotator(Pitch+LookInput.Y*8.,Angles[Review.Camera]+LookInput.X*36.,0.);
        Eye=Focus+View.RotateVector(FVector(Review.Camera==4 ? -372. : -278.,0.,0.));
    }
    const FVector Arm = Eye - Focus;
    const FVector Clear = GetActorQuat().UnrotateVector(RideCamera::ClearArm(
        GetActorTransform().TransformPosition(Focus), GetActorQuat().RotateVector(Arm)));
    const double Correction = (-Clear).Rotation().Pitch - (-Arm).Rotation().Pitch;
    // A bank can raise the boom but shouldn't cancel all manual upward input.
    const double Freedom = FMath::Clamp(LookOffset.Y * .42, 0., 15.);
    View.Pitch += Correction + FMath::Min(Freedom, FMath::Max(0., -Correction));
    Camera->SetRelativeLocationAndRotation(Focus + Clear, View);
}
