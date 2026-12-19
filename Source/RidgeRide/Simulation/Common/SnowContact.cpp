#include "SnowContact.h"
#include "Riders/Pose/SnowPose.h"
#include "World/Terrain/RideSurface.h"

void SnowContact::Ground(FRideState& S)
{
    const auto Surface = RideSurface::Support(S.Position);
    auto& Ground = S.Support;
    Ground.Pitch = FMath::RadiansToDegrees(FMath::Atan(Surface.GradeAlong(S.Yaw)));
    Ground.Roll = -FMath::RadiansToDegrees(FMath::Atan(Surface.GradeAlong(S.Yaw+90.))) + S.Lean;
    Measure(S);
}

void SnowContact::Measure(FRideState& S, bool InFlight)
{
    auto& Ground = S.Support;
    const bool Active = InFlight && S.TrickFrames;
    const double Flip = Active ? S.Flip : 0.;
    const FRotator Rotation(Ground.Pitch + Flip,S.Yaw + (Active ? S.Turn : 0.),
        Ground.Roll + (Active ? S.TrickPose : 0.));
    const bool Pair = S.Rig == ERideRig::Skis;
    TOptional<FSnowPose> Pose;
    FVector PivotShift = FVector::ZeroVector;
    if (Active)
    {
        Pose.Emplace(Pair,S.bGoofy ? -1. : 1.,S.Move().Id,S.Style,S.Lean,S.WeightShift,S.JumpCharge,0.);
        const FVector Pivot(0,0,69);
        PivotShift = FRotator(0,S.Yaw,0).RotateVector(Pivot - FRotator(Flip,0,0).RotateVector(Pivot));
    }
    for (int32 I=0; I<(Pair ? 2 : 1); ++I)
    {
        double Height = -1.e7;
        for (double X : {-1.,-.5,0.,.5,1.})
        for (double Y : {-1.,1.})
        {
            const FVector Edge(X*HalfLength(S.Rig),Y*HalfWidth(S.Rig),0.);
            const FVector Local = Active ? Pose->Center[I] + Pose->Deck[I].RotateVector(Edge)
                : Edge + FVector(0.,Pair ? Lane(I) : 0.,0.);
            const FVector Offset = PivotShift + Rotation.RotateVector(Local);
            Height = FMath::Max(Height,RideSurface::Support(S.Position+FVector(Offset.X,Offset.Y,0.)).Height - Offset.Z);
        }
        S.BoardHeight[I] = Height;
    }
    if (!Pair) S.BoardHeight[1] = S.BoardHeight[0];
    Ground.Height = .5 * (S.BoardHeight[0] + S.BoardHeight[1]);
}
