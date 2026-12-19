#pragma once
#include "World/Terrain/RideSurface.h"

#include "CoreMinimal.h"

namespace BikeMount
{
    // Zero radians is the level remount position. Targets refer to boot centres.
    inline FVector Pedal(int32 Side, double Angle = 0.)
    {
        return FVector(-6. - Side * 17. * FMath::Cos(Angle), Side * 16., 37. + Side * 17. * FMath::Sin(Angle));
    }
    inline FVector Seat() { return FVector(-22,0,75); }

    inline FQuat GroundRotation(const FVector& Foot, const FVector& Forward)
    {
        const FVector2D Slope = RideSurface::Sample(Foot.X,Foot.Y).Gradient;
        return FRotationMatrix::MakeFromZX(FVector(-Slope.X,-Slope.Y,1.),Forward).ToQuat();
    }

    // A boot can straddle two faces at a ramp seam. Test the actual sole corners.
    inline FVector ClearSole(FVector Foot, const FQuat& Rotation)
    {
        for (double X : {-13.,13.})
        for (double Y : {-6.5,6.5})
        {
            const FVector Corner = Foot + Rotation.RotateVector(FVector(X,Y,-5.));
            Foot.Z += FMath::Max(0., RideSurface::Sample(Corner.X,Corner.Y).Height - Corner.Z);
        }
        return Foot;
    }

    inline FVector Planted(const FVector& Origin, double Yaw, int32 Side)
    {
        FVector Foot = Origin + FRotator(0,Yaw,0).RotateVector(FVector(0,Side * 13.,0));
        Foot.Z = RideSurface::Sample(Foot.X,Foot.Y).Height + 6.;
        return Foot;
    }

    inline void BalanceFoot(const FVector& Position, double Yaw, double Plant, FVector& Boot, FQuat& Rotation)
    {
        if (Plant <= 0.) return;
        // Step outside the pedal before lowering the boot. Reverse the same arc on departure.
        const FRotator Heading(0,Yaw,0);
        const FVector Target = Position + Heading.RotateVector(FVector(-15.,-32.,0.));
        const double Down = FMath::SmoothStep(.28,1.,Plant);
        const double Out = FMath::SmoothStep(0.,.44,Plant);
        const double Lift = 4. * FMath::Sin(UE_DOUBLE_PI * Out);
        const double Ground = RideSurface::Sample(Target.X,Target.Y).Height + 6.;
        Boot = FMath::Lerp(Boot,FVector(Target.X,Target.Y,Boot.Z),Out);
        Boot.Z = FMath::Lerp(Boot.Z,Ground,Down) + Lift;
        Rotation = FQuat::Slerp(Rotation,GroundRotation(Target,Heading.Vector()),Down);
        Boot = ClearSole(Boot,Rotation);
    }

    struct FPose
    {
        FVector Hip, Left, Right;
        double Swing;
    };

    inline FPose Pose(const FTransform& Frame, const FVector& Stand, double Yaw, double T)
    {
        const auto At = [&](FVector V) { return Frame.TransformPosition(V); };
        const auto Ease = [T](double A, double B) { return FMath::SmoothStep(A,B,T); };
        // Left pedal bears weight before the right boot leaves the terrain.
        const double Step = Ease(.02,.26);
        const FVector Left = FMath::Lerp(Planted(Stand,Yaw,-1), At(Pedal(-1)), Step)
            + FVector(0,0,12 * FMath::Sin(UE_DOUBLE_PI * Step));
        const double Push = Ease(.26,.56);
        const double Sit = Ease(.58,1.);
        const FVector Hip = FMath::Lerp(FMath::Lerp(FMath::Lerp(Stand + FVector(0,0,85),
            At(FVector(2,-37,81)), Step), At(FVector(-9,-12,105)), Push), At(FVector(-19,0,88)), Sit);

        // Swing behind the saddle, cross the centreline high, then fold down outside the frame.
        const double Swing = Ease(.26,.97);
        const double Arc = FMath::Sin(UE_DOUBLE_PI * Swing);
        const FVector Start = Frame.InverseTransformPosition(Planted(Stand,Yaw,1));
        FVector Boot = FMath::Lerp(Start, Pedal(1), Swing);
        Boot.X -= 69 * Arc;
        Boot.Y += -32 * FMath::Sin(2 * UE_DOUBLE_PI * Swing) + 14 * Arc;
        Boot.Z += 95 * Arc;
        return {Hip, Left, At(Boot), Arc};
    }
}
