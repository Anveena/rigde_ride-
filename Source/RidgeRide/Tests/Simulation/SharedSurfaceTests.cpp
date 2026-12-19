#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/OpenMountain.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Common/SurfaceResponse.h"
#include "Misc/AutomationTest.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/RideSurface.h"
#include "World/Trails/MountainTrails.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSharedSurfaceTest,"RidgeRide.Shared.Physics",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FSharedSurfaceTest::RunTest(const FString&)
{
    using namespace RideSurface;
    FProbe Plane{[](double,double) -> FSurface { return {0.,FVector2D::ZeroVector}; },ESurface::Packed};
    TGuardValue<const FProbe*> Ground(Probe,&Plane);
    const FRideTuning Tune;
    FBikeSimulation Bike;
    Bike.Start(0.,FVector::ZeroVector);
    Bike.ApplyStart(ERideRig::Bike,FVector::ZeroVector,0.,0.,0.);
    Bike.Enqueue({0.,ERideAction::Pedal,1.f});
    Bike.Enqueue({2.,ERideAction::Pedal,0.f});
    Bike.Enqueue({2.,ERideAction::Brake,1.f});
    const auto& State=Bike.GetState();
    Bike.AdvanceTo(1.,Tune);
    const double V1=State.Speed;
    TestTrue(TEXT("Flat ground acceleration"),V1>0. && State.bGrounded);
    TestTrue(TEXT("Base cap"),FMath::IsNearlyEqual(State.SpeedCap,Tune.TopSpeed,.01));
    Bike.AdvanceTo(1.999,Tune);
    const double V2=State.Speed;
    TestTrue(TEXT("Same speed sees greater drag on loose ground"),[&]() {
        const double Packed=SurfaceResponse::Drag(State);
        Plane.GroundType=ESurface::Gravel;
        const double Loose=SurfaceResponse::Drag(State);
        Plane.GroundType=ESurface::Packed;
        return Packed>0. && Loose>Packed;
    }());
    Bike.AdvanceTo(2.2,Tune);
    TestTrue(TEXT("Brake decelerates"),State.Speed<V2);
    AddInfo(FString::Printf(TEXT("CommonRide v120=%.8f v239=%.8f v264=%.8f x264=%.8f cap=%.8f"),
        V1,V2,State.Speed,State.Position.X,State.SpeedCap));
    TArray<FFeature> Objects{{EObject::Log,FVector(500.,-200.,0.),FVector(500.,200.,0.),60.}};
    TArray<int32> Ids{0};
    FRideState Hit;
    Hit.Position=FVector(480.,0.,0.);
    Hit.Speed=1800.;
    const FRideState Before=Hit;
    TestFalse(TEXT("Direct strike blocks"),SurfaceResponse::Contact(Hit,Before,{Objects,&Ids}).IsZero());
    TestTrue(TEXT("Same feature once"),SurfaceResponse::Contact(Hit,Before,{Objects,&Ids}).IsZero() && Hit.TrailHits==1);

    // A real wheel sweep over a trapezoidal verge, with no map-specific opt-in.
    Plane.GroundType=ESurface::Natural;
    Plane.Ground=[](double,double Y) -> FSurface {
        const double D=FMath::Abs(Y)-200.;
        const double Grade=D>0. && D<50. ? FMath::Sign(Y)*.8 : 0.;
        return {FMath::Clamp(.8*D,0.,40.),FVector2D(0.,Grade)};
    };
    auto Cross=[&](double Offset,double Yaw,double Speed)
    {
        FBikeSimulation Run;
        Run.Start(0.,FVector::ZeroVector);
        Run.ApplyStart(ERideRig::Bike,FVector(0.,Offset,0.),Yaw,Speed,0.);
        for (int I=1;I<=72 && !Run.GetState().IsDown();++I)
            Run.AdvanceTo(I*FBikeSimulation::Step,Tune);
        return Run.GetState();
    };
    const auto Right=Cross(120.,16.,2000.), Left=Cross(-120.,-16.,2000.);
    const auto Front=Cross(0.,90.,1550.);
    AddInfo(FString::Printf(TEXT("CommonBank right=%d left=%d frontStep=%llu height=%.1f"),
        Right.IsDown(),Left.IsDown(),Front.TakeoffStep,Front.FlightGap));
    TestTrue(TEXT("Both sides can catch the wheel"),Right.IsDown() && Left.IsDown());
    TestTrue(TEXT("Straight approach leaves ground"),Front.TakeoffStep && !Front.IsDown());
    TestFalse(TEXT("Low speed recoverable"),Cross(140.,16.,360.).IsDown());
    TestFalse(TEXT("Centre stays clear"),Cross(0.,0.,2000.).IsDown());
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FShoulderLayerTest,"RidgeRide.Shared.VisibleShoulders",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FShoulderLayerTest::RunTest(const FString&)
{
    if (!TestFalse(TEXT("Contact layer loaded"),FRideWorld::Get().ContactLayer.IsEmpty())) return false;
    // Triangle centroids from the original visual GLBs, before the contact bake.
    struct FPoint { double X,Y,Top,Rise; };
    for (auto P : {FPoint{420550.92593,-196324.07407,-78860.47135,39.01},
                   FPoint{425110.64815,-249164.35185,-99757.96354,17.},
                   FPoint{276535.64815,-33301.85185,8099.18538,5.},
                   FPoint{419355.09259,-190257.40741,-76764.85185,0.}})
    {
        RideSurface::FSurface Base;
        if (!TestTrue(TEXT("Base ground"),MountainMap::Trails().Sample(P.X,P.Y,Base))) return false;
        const auto Ground=RideSurface::Sample(P.X,P.Y);
        AddInfo(FString::Printf(TEXT("Verge X %.3f Y %.3f rise %.3f cm"),P.X,P.Y,Ground.Height-Base.Height));
        TestTrue(TEXT("Visible surface and support coincide"),FMath::Abs(Ground.Height-P.Top)<.05);
        TestTrue(TEXT("Buried triangles never depress ground"),FMath::Abs(Ground.Height-Base.Height-P.Rise)<.05);
    }
    return true;
}
#endif
