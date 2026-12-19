#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/World/StyleParkFixture.h"
#include "World/Terrain/OpenMountain.h"
#include "Tests/Gameplay/StyleInputTest.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStyleParkCourseTest,"RidgePark.Course",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FStyleParkCourseTest::RunTest(const FString& Parameters)
{
    if (!TestTrue(TEXT("Park files loaded"),StylePark::Active())) return false;
    using A=ERideAction;
    for (auto Rig : {ERideRig::Bike,ERideRig::Board,ERideRig::Skis})
    for (int32 Station=0;Station<3;++Station)
    {
        FBikeSimulation Sim;
        StylePark::FReview Review;
        Sim.Start(0.,MountainMap::Start(-190),Rig,true,ERideRig::Bike,true);
        for (int32 I=0;I<Station;++I) Sim.Enqueue({.01+I*.02,A::NextStation,1});
        Sim.Enqueue({.06,A::Pedal,1});
        FRideTuning T;
        int32 Landings=0;
        double PreviousAir=0.;
        for (int32 I=1; I<=3600; ++I)
        {
            Sim.AdvanceTo(I*FBikeSimulation::Step,T);
            Review.Record(Sim);
            const auto& S=Sim.GetState();
            if (I==10)
                TestTrue(TEXT("Station and material"),S.ParkStation==Station && S.bSnow==S.SnowRig());
            if (!S.bGrounded && S.TakeoffStep==uint64(I))
            {
                const int32 J=Station+Landings;
                if (J>=3) { AddError(TEXT("Unexpected jump")); break; }
                TestTrue(TEXT("Lip location"),FMath::Abs(S.Position.X-StylePark::Lips[J])<50.);
                if (J==1) StyleTest::Chord(Sim,I*FBikeSimulation::Step+.045,1);
                if (J==2) StyleTest::Chord(Sim,I*FBikeSimulation::Step+.045,3);
            }
            if (S.LandingStep==uint64(I))
            {
                const double Air=(S.LandingStep-S.TakeoffStep)*FBikeSimulation::Step;
                AddInfo(FString::Printf(TEXT("Park %s station %d lip %d x %.2f air %.3f peak %.2f score %d crash %llu"),
                    RideStyle::RigName(Rig),Station+1,Station+Landings+1,S.Position.X*.01,Air,Review.Last.Peak*.01,S.TrickScore,S.CrashStep));
                TestTrue(TEXT("Clean increasing flight"),Air>PreviousAir+.12 && !S.CrashStep && !Review.Last.Failed);
                PreviousAir=Air;
                ++Landings;
            }
            if (S.Position.X>=StylePark::Finish || S.CrashStep) break;
        }
        TestTrue(TEXT("Finish continuous line"),Sim.GetState().Position.X>=StylePark::Finish && Landings==3-Station);
        if (!Review.Last.Contact) continue;
        const auto& Contact=Review.Last.Frames[Review.Last.Contact];
        TestTrue(TEXT("Scored last landing"),Contact.TrickScore>0 && Contact.bGrounded);
        Review.Key(EKeys::Tab,true);
        Review.Advance(.1);
        TestEqual(TEXT("Quarter speed"),Review.Frame(),3);
        Review.Key(EKeys::End,true);
        TestTrue(TEXT("Pre-contact pose"),Review.Paused && !Review.At().bGrounded);
        Review.Key(EKeys::Period,true);
        TestTrue(TEXT("First contact recorded"),Review.At().bGrounded && Review.At().LandingStep==Contact.LandingStep);
        Review.Key(EKeys::Comma,true);
        for (int32 J=0;J<5;++J) Review.Key(EKeys::F3,true);
        TestTrue(TEXT("Step back and cycle cameras"),!Review.At().bGrounded && Review.Camera==0);
        Review.Key(EKeys::Tab,true);
        TestFalse(TEXT("Leave review"),Review.Playing);
    }
    return true;
}
#endif
