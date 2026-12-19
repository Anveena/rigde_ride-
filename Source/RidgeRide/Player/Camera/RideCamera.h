#pragma once
#include "World/Terrain/RideSurface.h"


namespace RideCamera
{
    // Project onto segments so the aim doesn't jump from one guide point to the next.
    struct FTrailView
    {
        int32 Segment = INDEX_NONE;
        FVector2D Closest = FVector2D::ZeroVector;
        FVector2D Ahead = FVector2D::ZeroVector;
        double Distance = 0.;

        double YawLead(const FVector2D& Here, double Heading) const
        {
            if (Segment == INDEX_NONE || Distance >= 1200. || (Ahead - Here).SizeSquared() < 10000.) return 0.;
            const double Delta = FMath::FindDeltaAngleDegrees(Heading, FVector(Ahead - Here, 0.).Rotation().Yaw);
            // Fade out when crossing, riding backwards or deliberately leaving the main trail.
            const double Weight = (1. - FMath::SmoothStep(400., 1200., Distance))
                * (1. - FMath::SmoothStep(40., 78., FMath::Abs(Delta)));
            return FMath::Clamp(Delta * .60, -20., 20.) * Weight;
        }
    };

    inline FTrailView TrailView(TConstArrayView<FVector2D> Line, const FVector2D& Here, double Speed)
    {
        FTrailView View;
        double Best = UE_DOUBLE_BIG_NUMBER;
        for (int32 I = 0; I + 1 < Line.Num(); ++I)
        {
            const FVector2D Span = Line[I+1] - Line[I];
            const double LengthSq = Span.SizeSquared();
            if (LengthSq < 1.) continue;
            const double T = FMath::Clamp(((Here - Line[I]) | Span) / LengthSq, 0., 1.);
            const FVector2D P = Line[I] + T * Span;
            const double D = (P - Here).SizeSquared();
            if (D >= Best) continue;
            View.Segment = I;
            View.Closest = P;
            Best = D;
        }
        if (View.Segment == INDEX_NONE) return View;
        View.Distance = FMath::Sqrt(Best);
        double Remaining = FMath::Clamp(1300. + Speed * .8, 1300., 3200.);
        View.Ahead = View.Closest;
        for (int32 I = View.Segment + 1; I < Line.Num(); ++I)
        {
            const FVector2D Span = Line[I] - View.Ahead;
            const double Length = Span.Size();
            if (Length > Remaining)
            {
                View.Ahead += Span * (Remaining / Length);
                break;
            }
            View.Ahead = Line[I];
            Remaining -= Length;
        }
        return View;
    }

    // UE preserves vertical FOV. Convert the desired per-seat horizontal angle
    // to the lens setting at the camera's authored aspect ratio.
    inline float LensFov(double ViewAspect, double LensAspect, double Horizontal = 76.)
    {
        if (ViewAspect <= 0.) return 95.f;
        const double Half = FMath::Atan(FMath::Tan(FMath::DegreesToRadians(Horizontal * .5)) * LensAspect / ViewAspect);
        return float(FMath::Clamp(FMath::RadiansToDegrees(Half) * 2., 95., 122.));
    }

    inline double CloseWeight(double Distance)
    {
        return 1. - FMath::SmoothStep(300., 550., Distance);
    }

    inline double TerrainGrade(const FVector& Position, double ViewYaw)
    {
        // Measure the road in the viewing direction. Airborne height is
        // handled separately so taking off doesn't look like a sudden drop.
        const FVector Forward = FRotator(0., ViewYaw, 0.).Vector();
        const double Ground = RideSurface::Sample(Position.X, Position.Y).Height;
        auto Grade = [&](double Range)
        {
            const FVector P = Position + Forward * Range;
            return FMath::RadiansToDegrees(FMath::Atan2(RideSurface::Sample(P.X, P.Y).Height - Ground, Range));
        };
        return .35 * Grade(1000.) + .65 * Grade(2400.);
    }

    inline double FollowPitch(double Grade)
    {
        // Keep a stable horizon while leaving enough of a descent visible
        // between the rider and the far side of the slope.
        return FMath::Clamp(-13. + Grade * (Grade < 0. ? .56 : .46), -40., 5.);
    }

    inline double SmoothPitch(double Current, double Target, double Seconds)
    {
        const double Step = (Target - Current) * (1. - FMath::Exp(-6. * Seconds));
        const double Limit = 55. * Seconds;
        return Current + FMath::Clamp(Step, -Limit, Limit);
    }

    // Evaluate the complete boom in world space. Raising the far end by
    // deficit / t clears the near bank as well as the camera itself.
    inline FVector ClearArm(const FVector& Focus, FVector Arm)
    {
        const FVector Side = FVector::CrossProduct(FVector::UpVector,Arm).GetSafeNormal() * 16.;
        const int32 Count = FMath::Max(2,FMath::CeilToInt32(Arm.Size2D()/12.));
        for (int32 I=1; I<=Count; ++I)
        {
            const double T = double(I)/Count;
            const FVector P = Focus + Arm*T;
            for (double Offset : {-1.,0.,1.})
            {
                const FVector Q = P + Side*Offset;
                const double Height = RideSurface::Sample(Q.X,Q.Y).Height;
                Arm.Z = FMath::Max(Arm.Z, (Height + 42. - Focus.Z)/T);
            }
        }
        return Arm*RideSurface::ClearCamera(Focus,Arm);
    }
}
