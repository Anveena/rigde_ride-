#include "SurfaceResponse.h"
#include "World/Collision/ContactScene.h"
#include "Simulation/Bike/BikeSimulation.h"

namespace SurfaceResponse
{
    using namespace RideSurface;
    double Drag(const FRideState& S)
    {
        const double Resistance=Properties(S.Position).Resistance;
        if (Resistance==0.) return 0.;
        const double Slip=FMath::Abs(FMath::FindDeltaAngleDegrees(S.Yaw,S.TravelYaw));
        return (Resistance+FMath::Min(140.,Slip*13.))*1.e-6*FMath::Square(S.Speed);
    }

    FVector Contact(FRideState& S,const FRideState& Before,FNearby Features)
    {
        if (S.IsDown() || S.Life!=Before.Life) return FVector::ZeroVector;
        S.TrailContactTime=FMath::Max(0.,S.TrailContactTime-FBikeSimulation::Step);
        const auto* List=Features.Indices;
        if (!List) return FVector::ZeroVector;
        for (int32 Id : *List)
        {
            const auto& O=Features.Objects[Id];
            if (O.Solid()) continue;
            const auto& Profile=O.Profile();
            const FVector2D P(S.Position), A(O.A), AB(O.B-O.A);
            const double U=FMath::Clamp(((P-A)|AB)/AB.SizeSquared(),0.,1.);
            const double Radius=Profile.Radius+O.Height*Profile.HeightScale;
            if ((P-A-AB*U).SizeSquared()>Radius*Radius) continue;
            const double Top=O.TopAt(U);
            if (!S.bGrounded && S.Position.Z>Top+4.) continue;
            // Adjacent continuous pieces count as one continuous contact.
            const int32 Key=Profile.Continuous ? -2 : Id;
            if (S.TrailContactTime>0. && S.TrailFeature==Key)
            {
                S.TrailContactTime=.28;
                return FVector::ZeroVector;
            }
            S.TrailContactTime=.28;
            S.TrailFeature=Key;
            ++S.TrailHits;
            if (Profile.Strike)
            {
                // Rounded ends matter: clipping the tip of a log is different
                // from driving across its trunk. Use the actual travel vector.
                const FVector2D Normal=(P-A-AB*U).GetSafeNormal();
                const double Into=-(Normal|FVector2D(FRotator(0.,S.TravelYaw,0.).Vector()));
                if (Into>=.56 && Into*S.Speed>=600.) return FVector(Normal,0.);
                S.Speed*=Into<.56 ? .78 : Profile.Retention;
            }
            else
            {
                S.Speed*=Profile.Retention;
            }
            return FVector::ZeroVector;
        }
        return FVector::ZeroVector;
    }

}
