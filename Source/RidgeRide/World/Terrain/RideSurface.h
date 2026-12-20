#pragma once
#include "CoreMinimal.h"

struct FTrailProfile;
struct FContactMaterial;
struct FRideState;
struct FRideCapsule;

namespace RideSurface
{
    struct FSurface
    {
        double Height;
        FVector2D Gradient;

        // Signed velocity into the slope in cm/s. Positive on approach.
        double ClosingSpeed(double TravelYaw, double Speed, double VerticalSpeed) const
        {
            return (GradeAlong(TravelYaw) * Speed - VerticalSpeed) / FMath::Sqrt(1. + Gradient.SizeSquared());
        }

        bool Valid() const { return Height > -590000.; }
        double GradeAlong(double Yaw) const
        {
            const double Angle = FMath::DegreesToRadians(Yaw);
            return Gradient.X * FMath::Cos(Angle) + Gradient.Y * FMath::Sin(Angle);
        }
    };

    FSurface Sample(double X, double Y);
    FSurface BaseSupport(FVector Ceiling);
    // Isolate the active rider's candidate list from interpolation and other seats.
    void ResetSupportCursor();
    // Base terrain uses XY. Moving contacts must also supply a vertical reference.
    FSurface Support(const FVector& P, double ReachCm=36., int32* Body=nullptr);
    const FContactMaterial& Properties(const FVector& P);
    double MinX();
    double ExtentY();
    double EndX();
    bool Mountain();
    enum class ESurface : uint8 { Natural, Packed, Fast, Ripple, Trail, Gravel, Powder, Grass, Scree };
    enum class EObject : int32 { Tape=1, Crate, Rock, Boulder, Log, Stump, RootBall, Root, Ice, IceFin, Fence };
    struct FFeature
    {
        EObject Kind;
        FVector A,B;
        double Height;

        const FTrailProfile& Profile() const;
        bool Solid() const;
        double TopAt(double T) const;
    };
#if WITH_DEV_AUTOMATION_TESTS
    // Scoped by TGuardValue during a synchronous solver test only.
    struct FProbe
    {
        FSurface (*Ground)(double,double);
        ESurface GroundType;
    };
    extern thread_local const FProbe* Probe;
    struct FCursorAudit { int32 Resets=0, Invalidations=0; };
    extern thread_local FCursorAudit* CursorAudit;
#endif
    struct FNearby
    {
        TConstArrayView<FFeature> Objects;
        const TArray<int32>* Indices;
    };
    bool Ready();
    bool HasGuide();
    TConstArrayView<FVector2D> Guide();
    TConstArrayView<FIntPoint> Forks();
    FVector Start(double Offset);
    void Nearby(FVector P,TArray<FRideCapsule>& Out);
    double ClearCamera(const FVector& Focus,const FVector& Arm);
    struct FCourse
    {
        TArray<FVector2D> Ramps, Straights, Stations;
        FVector2D LaneCenters=FVector2D::ZeroVector;
        double TimedLength=0., FinishX=0.;
        TOptional<double> AltitudeBase, FirstDescent, FirstAscent;
        bool HasDrills() const { return !Ramps.IsEmpty() || !Straights.IsEmpty(); }
        double RampDistance(double X,int32& Index) const;
    };
    const FCourse& Course();
    TConstArrayView<FFeature> Objects();
    double StartYaw();
    ESurface Material(FVector P);
    FNearby Features(FVector P);
    void AdjustStation(FVector& Position, int32 Index, bool SnowRig);
    bool Snow(const FVector& Position, bool TrainingBands=true);
}
