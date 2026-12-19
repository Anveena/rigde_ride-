#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Player/Camera/RideCamera.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRoadCameraTests,"RidgeRide.Camera.Trail",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRoadCameraTests::RunTest(const FString& Parameters)
{
    for (double Side : {-1.,1.})
    {
        const TArray<FVector2D> Line{{0.,0.},{700.,0.},{1300.,0.},{1300.,0.},{1300.,Side*2600.}};
        const FVector2D Here(300.,0.);
        const auto Slow = RideCamera::TrailView(Line,Here,0.);
        const auto Fast = RideCamera::TrailView(Line,Here,2000.);
        TestTrue(TEXT("Look ahead follows the bend by distance, skipping duplicate points"),
            Slow.Ahead.Equals(FVector2D(1300.,Side*300.)) && Fast.Ahead.Equals(FVector2D(1300.,Side*1900.)));
        const double Lead = Fast.YawLead(Here,0.) * Side;
        TestTrue(TEXT("See the turn while keeping the bike heading in frame"), Lead > 0. && Lead <= 20.);
        TestTrue(TEXT("No pull on a return trip"), Fast.YawLead(Here,180.) == 0.);
        const FVector2D Away(300.,-Side*1700.);
        const auto OffRoad = RideCamera::TrailView(Line,Away,1800.);
        TestTrue(TEXT("Off-road guide remains available without turning the camera"),
            OffRoad.Closest.Equals(Here) && OffRoad.YawLead(Away,Side*58.) == 0.);
        const auto Before = RideCamera::TrailView(Line,FVector2D(699.,0.),800.);
        const auto After = RideCamera::TrailView(Line,FVector2D(701.,0.),800.);
        TestTrue(TEXT("Crossing a guide point does not jump the target"), (Before.Ahead-After.Ahead).Size() < 2.01);
        const auto Finish = RideCamera::TrailView(Line,Line.Last(),2400.);
        TestTrue(TEXT("End of route is stable"), Finish.Ahead == Line.Last() && Finish.YawLead(Line.Last(),0.) == 0.);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRoadPitchTest,"RidgeRide.Camera.Pitch",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRoadPitchTest::RunTest(const FString& Parameters)
{
    const double Incline = FMath::RadiansToDegrees(FMath::Atan(.45));
    const double Climb = RideCamera::FollowPitch(Incline);
    const double Descent = RideCamera::FollowPitch(-Incline);
    TestTrue(TEXT("Keep the road below the horizon on a 45% climb"), Climb < 0. && Climb > -6.);
    TestTrue(TEXT("Look along the descent without diving into it"), Descent < -Incline && Descent > -30.);
    TestTrue(TEXT("Flat ground remains between the two"), Descent < RideCamera::FollowPitch(0.)
        && RideCamera::FollowPitch(0.) < Climb);
    for (int32 Rate : {30, 60, 144})
    {
        double Pitch = Climb;
        for (int32 Frame = 0; Frame < Rate; ++Frame)
        {
            const double Next = RideCamera::SmoothPitch(Pitch, Descent, 1. / Rate);
            if (Next > Pitch || Next < Descent || (Pitch-Next)*Rate > 55.001)
            {
                AddError(FString::Printf(TEXT("Pitch jumped or overshot at a crest at %d FPS"), Rate));
                return false;
            }
            Pitch = Next;
        }
        TestTrue(TEXT("Settles on the descent within a second"), FMath::Abs(Pitch-Descent) < .2);
    }
    return true;
}
#endif
