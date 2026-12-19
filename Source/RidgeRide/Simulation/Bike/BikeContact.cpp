#include "BikeContact.h"
#include "World/Terrain/RideSurface.h"

namespace BikeContact
{
    // Sample the lower arc relative to gravity, including both shoulders
    // during lean and the center of the tread at triangle seams.
    static double RequiredHeight(const FVector& Axle, const FVector& Right, double ReferenceZ, FVector& Contact)
    {
        const FVector Down = FVector::VectorPlaneProject(-FVector::UpVector, Right).GetSafeNormal();
        const FVector Tangent = FVector::CrossProduct(Down, Right);
        double Highest = -UE_DOUBLE_BIG_NUMBER;
        double BestAngle = 0.0;
        auto Probe = [&](double Angle)
        {
            double Sine, Cosine;
            FMath::SinCos(&Sine, &Cosine, FMath::DegreesToRadians(Angle));
            const FVector Rim = Axle + Radius * (Down * Cosine + Tangent * Sine);
            for (double Side : {-HalfWidth, 0.0, HalfWidth})
            {
                const FVector Point = Rim + Side * Right;
                const double Z = RideSurface::Support(FVector(Point.X,Point.Y,ReferenceZ)).Height;
                const double Required = Z - Point.Z;
                if (Required > Highest)
                {
                    Highest = Required;
                    BestAngle = Angle;
                    Contact = FVector(Point.X, Point.Y, Z);
                }
            }
        };
        for (int32 Index = -8; Index <= 8; ++Index)
        {
            Probe(Index * 5.0);
        }
        // A crest can touch a narrow patch between two coarse samples.
        const double Center = BestAngle;
        for (int32 Index = 1; Index < 5; ++Index)
        {
            Probe(Center - Index);
            Probe(Center + Index);
        }
        return Highest;
    }

    FRideSupport Measure(const FVector& Position, double Yaw, double Pitch, double Roll)
    {
        const FRotationMatrix Basis(FRotator(Pitch, Yaw, Roll));
        const FVector Arm = Basis.GetUnitAxis(EAxis::X) * HalfBase;
        const FVector Right = Basis.GetUnitAxis(EAxis::Y);
        const FVector Center(Position.X, Position.Y, Radius);
        FRideSupport Result;
        Result.Pitch = Pitch;
        Result.Roll = Roll;
        const double Front = RequiredHeight(Center + Arm, Right, Position.Z, Result.Front);
        const double Rear = RequiredHeight(Center - Arm, Right, Position.Z, Result.Rear);
        Result.Height = FMath::Max(Front, Rear);
        Result.FrontGap = Result.Height - Front;
        Result.RearGap = Result.Height - Rear;
        return Result;
    }

    FRideSupport Ground(const FVector& Position, double Yaw, double Lean, double LiftPitch)
    {
        const RideSurface::FSurface Surface = RideSurface::Support(Position);
        const double Roll = Lean - FMath::RadiansToDegrees(FMath::Atan(Surface.GradeAlong(Yaw + 90.0)));
        double Pitch = FMath::RadiansToDegrees(FMath::Atan(Surface.GradeAlong(Yaw)));
        // Solve the rigid wheelbase across slope breaks. Rotation changes
        // horizontal separation, so re-sample after each correction.
        FRideSupport Both;
        for (int32 Iteration = 0; Iteration < 6; ++Iteration)
        {
            Both = Measure(Position, Yaw, Pitch, Roll);
            const double Error = Both.RearGap - Both.FrontGap;
            if (FMath::Abs(Error) < 0.01)
            {
                break;
            }
            Pitch += FMath::RadiansToDegrees(Error * FMath::Cos(FMath::DegreesToRadians(Pitch)) / (2.0 * HalfBase));
        }
        return FMath::Abs(LiftPitch) < 0.001 ? Both : Measure(Position, Yaw, Both.Pitch + LiftPitch, Roll);
    }
}
