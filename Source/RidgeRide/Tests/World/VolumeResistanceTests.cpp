#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Simulation/Common/VolumeResistance.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVolumeUnionTest,"RidgeRide.Optimization.Volume",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FVolumeUnionTest::RunTest(const FString&)
{
    FContactScene Scene;
    Scene.Materials.Add(FContactMaterial{FName(TEXT("Light")),0.,1.,1.,.1});
    Scene.Materials.Add(FContactMaterial{FName(TEXT("Dense")),0.,1.,1.,.3});
    auto Patch=[&](int32 Material,double L,double R)
    {
        FContactBody B;
        B.Material=Material;
        B.Role=EContactRole::Volume;
        for (int32 I=0;I<8;++I)
        {
            const FVector P(I&1?R:L,I&2?100.:-100.,I&4?80.:0.);
            B.Bounds+=P;
            B.Points.Add(P);
        }
        return Scene.AddBody(MoveTemp(B));
    };
    FVolumeResistance Work;
    auto Verify=[&](FVector A,FVector B,double Expected,int32 Index)
    {
        int32 Body=INDEX_NONE;
        const double Loss=Work.Integrate(Scene,A,B,Body);
        if (Body==Index && FMath::Abs(Loss-Expected)<1.e-12) return true;
        AddError(FString::Printf(TEXT("%s to %s drag %.17g vs %.17g body %d vs %d"),
            *A.ToString(),*B.ToString(),Loss,Expected,Body,Index));
        return false;
    };
    if (!Patch(0,-200.,200.)) return false;
    const FVector A(-300.,0.,20.),B(300.,0.,20.);
    if (!Verify(A,B,.4,0)) return false;
    for (int32 I=0;I<256;++I) if (!Patch(0,-200.,200.)) return false;
    if (!Verify(A,B,.4,0) || !Patch(1,-100.,100.) || !Patch(1,-100.,100.)) return false;
    for (int32 I=0;I<100;++I)
    {
        if (!Verify(A,B,.8,257) || !Verify(B,A,.8,257) ||
            !Verify({-300,100,20},{300,100,20},.8,257) ||
            !Verify({-300,100.001,20},{300,100.001,20},0.,INDEX_NONE) ||
            !Verify({-300,-150,20},{300,150,20},.8*FMath::Sqrt(1.25),257) ||
            !Verify({-300,0,81},{300,0,81},0.,INDEX_NONE)) return false;
    }
    AddInfo(TEXT("259 volumes, 100 alternating forward, reverse, edge, clear, diagonal and elevated paths"));
    return true;
}
#endif
