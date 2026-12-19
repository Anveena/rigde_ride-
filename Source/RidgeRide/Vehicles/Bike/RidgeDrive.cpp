#include "RidgeBike.h"
#include "BikeMount.h"
#include "Components/StaticMeshComponent.h"

void ARidgeBike::AnimateDrive(double Wheel, double Crank)
{
#if WITH_EDITOR
    if (StudyDrive.Num() == 3)
    {
        for (int32 I = 0; I < StudyDrive.Num(); ++I)
        {
            if (auto* Part = StudyDrive[I].Get())
                Part->SetRelativeRotation(FRotator(-FMath::RadiansToDegrees(I == 2 ? Crank : Wheel), 0., 0.));
        }
    }
#endif
    auto Bar = [this](int32 I, FVector A, FVector B, double Width)
    {
        Drive[I]->SetRelativeLocationAndRotation((A+B)*.5,FQuat::FindBetweenNormals(FVector::UpVector,(B-A).GetSafeNormal()));
        Drive[I]->SetRelativeScale3D(FVector(Width,Width,(A-B).Size()) * .01);
    };
    for (int32 I=0; I<2; ++I)
    {
        const int32 Side = I ? 1 : -1;
        const FVector Target = BikeMount::Pedal(Side,Crank) - FVector(0,0,6);
        Pedals[I]->SetRelativeLocation(Target);
        Bar(I,FVector(-6,Side*11.,31.),FVector(Target.X,Side*11.,Target.Z),3.);
        for (int32 Face : {-1,1})
        {
            const FVector Axle(Side*BikeContact::HalfBase,Face*4.7,BikeContact::Radius);
            const FVector Radial(FMath::Cos(Wheel),0,-FMath::Sin(Wheel));
            Bar(2+2*I+(Face>0),Axle + Radial*9.,Axle + Radial*32.,1.7);
        }
    }
    const double R = 12., r = R / FMath::Max(1.,Tuning.DriveRatio);
    const FVector A(-6,9,31), B(-BikeContact::HalfBase,9,BikeContact::Radius);
    for (int32 I=0; I<2; ++I)
    {
        const double Radius = I ? r : R;
        const double Angle = I ? Crank * Tuning.DriveRatio : Crank;
        Drive[6+I]->SetRelativeLocationAndRotation(I ? B : A,FRotator(0,0,90));
        Drive[6+I]->SetRelativeScale3D(FVector(Radius*.02,Radius*.02,.018));
        const FVector Center = (I ? B : A) + FVector(0,1.2,0);
        Bar(10+I,Center,Center + FVector(FMath::Cos(Angle),0,-FMath::Sin(Angle))*Radius,1.5);
    }
    // External tangents and the two wrapped arcs form one continuous chain.
    const FVector X = (A-B).GetSafeNormal();
    const FVector Z(-X.Z,0,X.X);
    const auto RadiusAt = [&](double Angle) { return X*FMath::Cos(Angle) + Z*FMath::Sin(Angle); };
    const double Alpha = FMath::Acos((r-R)/(A-B).Size());
    const FVector TopA = A + R*RadiusAt(Alpha), TopB = B + r*RadiusAt(Alpha);
    const FVector LowA = A + R*RadiusAt(-Alpha), LowB = B + r*RadiusAt(-Alpha);
    Bar(8,TopA,TopB,1.4);
    Bar(9,LowA,LowB,1.4);
    const double Span = (TopA-TopB).Size();
    const double Wrap = 2.*R*Alpha;
    const double Length = 2.*Span + Wrap + 2.*r*(UE_DOUBLE_PI-Alpha);
    for (int32 I=0; I<12; ++I)
    {
        double D = FMath::Fmod(Crank*R + Length*I/12.,Length);
        FVector Link;
        if (D < Span) Link = FMath::Lerp(TopB,TopA,D/Span);
        else if (D < Span+Wrap) Link = A + R*RadiusAt(Alpha-(D-Span)/R);
        else if (D < 2.*Span+Wrap) Link = FMath::Lerp(LowA,LowB,(D-Span-Wrap)/Span);
        else Link = B + r*RadiusAt(-Alpha-(D-2.*Span-Wrap)/r);
        Drive[12+I]->SetRelativeLocation(Link);
    }
}
