#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/World/RideLabFixture.h"
#include "Misc/AutomationTest.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "World/Terrain/RideSurface.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabEdgeRecoveryTest, "RidgeLab.Contact.EdgeRecovery",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabEdgeRecoveryTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const double Edge = RideSurface::ExtentY() - 40.;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    for (double Side : {-1., 1.})
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector(RideLab::FirstStraight + 500., Side * Edge, 0.));
        Bike.Enqueue({.01, ERideAction::PreviewFall, 1.f});
        Bike.Enqueue({1.5, ERideAction::Pedal, 1.f});
        const auto& S = Bike.GetState();
        bool InBounds = true;
        double Gap = -1.;
        for (int32 Tick = 1; Tick <= 600; ++Tick)
        {
            Bike.AdvanceTo(Tick * Bike.Step, Tuning);
            InBounds &= FMath::Abs(S.Position.Y) <= Edge && FMath::Abs(S.Recovery.Rider.Y) <= Edge;
            if (S.Recovery.Phase == ERecovery::Mounting && S.Recovery.Frames == 0)
                Gap = S.Position.Y - S.Recovery.Rider.Y;
        }
        AddInfo(FString::Printf(TEXT("Edge %.0f, pre-mount lateral gap %.2f cm, mounted at step %llu"),
            Side, Gap, S.Recovery.MountedStep));
        TestTrue(TEXT("Bike and rider stay in bounds and resume riding"), InBounds &&
            S.Recovery.MountedStep && !S.IsDown() && S.Speed > 0.);
        TestTrue(TEXT("Mount starts at the normal 56 cm left-side offset on either edge"),
            FMath::IsNearlyEqual(Gap, 56., .1));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabCornerFallTest, "RidgeLab.Contact.CornerFall",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabCornerFallTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const double End = RideLab::End - 65.;
    const double Edge = RideSurface::ExtentY() - 40.;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    for (float Side : {-1.f, 1.f})
    {
        FBikeSimulation Bike;
        Bike.Start(0., FVector(End - 100., Side * Edge, 0.));
        Bike.Enqueue({0., ERideAction::Pedal, 1.f});
        // Pivot outward at the end stop, fall diagonally into the corner, then ride back.
        Bike.Enqueue({1., ERideAction::Steer, Side});
        Bike.Enqueue({1.6, ERideAction::Steer, 0.f});
        Bike.Enqueue({1.61, ERideAction::PreviewFall, 1.f});
        Bike.Enqueue({6.7, ERideAction::Steer, -Side});
        Bike.Enqueue({9.1, ERideAction::Steer, 0.f});
        const auto& S = Bike.GetState();
        bool InBounds = true;
        double Heading = 0., Gap = 0.;
        for (int32 Tick = 1; Tick <= 11 * 120; ++Tick)
        {
            Bike.AdvanceTo(Tick * Bike.Step, Tuning);
            InBounds &= S.Position.X <= End && FMath::Abs(S.Position.Y) <= Edge;
            if (!S.IsDown()) continue;
            InBounds &= S.Recovery.Rider.X <= End && FMath::Abs(S.Recovery.Rider.Y) <= Edge;
            if (S.CrashStep == uint64(Tick)) Heading = S.Yaw;
            if (S.Recovery.Phase == ERecovery::Mounting && !S.Recovery.Frames)
                Gap = FRotator(0., S.Yaw, 0.).UnrotateVector(S.Position - S.Recovery.Rider).Y;
        }
        AddInfo(FString::Printf(TEXT("Corner %.0f, fall yaw %.1f, gap %.2f cm, mounted %llu, return %.2f m"),
            Side, Heading, Gap, S.Recovery.MountedStep, (End-S.Position.X)*.01));
        TestTrue(TEXT("Oblique fall stays inside the course"), InBounds && Heading * Side > 35.);
        TestTrue(TEXT("Rider clears the frame before mounting"), FMath::IsNearlyEqual(Gap, 56., .1));
        TestTrue(TEXT("Rider remounts and turns back without a reset"),
            S.Recovery.MountedStep && !S.IsDown() && S.Position.X < End-200. && S.Speed > 250.);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabRewindContactTest, "RidgeLab.Contact.RewindExit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabRewindContactTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const double End = RideLab::End - 65.;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    const double Edge = RideSurface::ExtentY() - 40.;
    for (double Y : {0., -Edge, Edge})
    {
        FBikeSimulation Rear, Lead;
        Rear.Start(0., FVector(End - 385., Y, 0.));
        Rear.SetIdentity({101, 201, 1, 1});
        Lead.Start(0., FVector(End - 25., Y, 0.));
        Lead.SetIdentity({102, 202, 2, 1});
        FBikeSimulation* Pair[] = {&Rear, &Lead};
        Rear.Enqueue({0., ERideAction::Pedal, 1.f});
        auto Advance = [&]
        {
            const double Time = (Rear.GetStepIndex()+1) * Rear.Step;
            for (auto* Bike : Pair) Bike->AdvanceTo(Time, Tuning);
            FBikeInteractions::Resolve(Pair);
        };
        const auto& A = Rear.GetState();
        const auto& B = Lead.GetState();
        for (int32 I = 0; I < 240 && !B.Contacts; ++I) Advance();
        if (!TestTrue(TEXT("Rear wheel contact before rewind"), A.Contacts == 1 && B.Contacts == 1)) return false;
        Lead.Enqueue({Lead.GetStepIndex()*Lead.Step, ERideAction::Rewind, 1.f});
        for (int32 I = 0; I < 240; ++I) Advance();
        TestTrue(TEXT("Rewinding rider does not block the other bike at the end stop"),
            A.Position.X == End && A.Contacts == 1 && B.Position.X == End - 25. && !B.Contacts);
        Lead.Enqueue({Lead.GetStepIndex()*Lead.Step, ERideAction::Rewind, 0.f});
        Advance();
        const auto First = FRideBounds(A).Wheels, Second = FRideBounds(B).Wheels;
        FVector P, Q;
        FMath::SegmentDistToSegmentSafe(First.Start, First.End, Second.Start, Second.End, P, Q);
        const double Depth = First.Radius + Second.Radius - FVector::Distance(P, Q);
        AddInfo(FString::Printf(TEXT("Rewind exit at Y %.0f cm, wheel penetration %.2f cm, separation %.2f cm"),
            Y, Depth, FVector::Dist2D(A.Position, B.Position)));
        TestTrue(TEXT("Releasing rewind clears the wheel overlap on the first solid step"),
            Depth < .1 && A.Position.X <= End && B.Position.X <= End &&
            FMath::Abs(A.Position.Y) <= Edge && FMath::Abs(B.Position.Y) <= Edge);
        for (int32 I = 0; I < 120; ++I) Advance();
        TestTrue(TEXT("The exit produces one new contact per rider without a crash"),
            A.Contacts == 2 && B.Contacts == 1 && !A.IsDown() && !B.IsDown());
    }
    return true;
}

namespace
{
    double LabContactDepth(const FRideState& A, const FRideState& B)
    {
        const FRideBounds Left(A), Right(B);
        double Depth = 0.;
        for (const auto& L : {Left.Wheels, Left.Bar, Left.Body})
        for (const auto& R : {Right.Wheels, Right.Bar, Right.Body})
        {
            FVector P, Q;
            FMath::SegmentDistToSegmentSafe(L.Start, L.End, R.Start, R.End, P, Q);
            Depth = FMath::Max(Depth, L.Radius + R.Radius - FVector::Distance(P, Q));
        }
        return Depth;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabObliqueRewindTest, "RidgeLab.Contact.ObliqueExit",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabObliqueRewindTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const double End = RideLab::End - 65., Edge = RideSurface::ExtentY() - 40.;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    int32 Cases = 0, Overlaps = 0;
    double Worst = 0.;
    FString Details;
    for (float Side : {-1.f, 1.f})
    for (float Turn : {-1.f, 1.f})
    for (double Duration : {.3, .6, .9})
    for (double Along : {5., 25., 55.})
    for (double Across : {10., 25., 45.})
    {
        // One rider stays at the shoulder in rewind while the other reaches
        // the end stop and pivots. Each boundary can block a different rider.
        FBikeSimulation Pivot, Ghost;
        Pivot.Start(0., FVector(End-250., Side*(Edge-Across), 0.));
        Pivot.SetIdentity({101, 201, 1, 1});
        Ghost.Start(0., FVector(End-Along, Side*Edge, 0.));
        Ghost.SetIdentity({102, 202, 2, 1});
        FBikeSimulation* Seats[] = {&Pivot, &Ghost};
        Ghost.Enqueue({0., ERideAction::Rewind, 1.f});
        Pivot.Enqueue({0., ERideAction::Pedal, 1.f});
        Pivot.Enqueue({1.45, ERideAction::Pedal, 0.f});
        Pivot.Enqueue({1.6, ERideAction::Steer, Turn});
        Pivot.Enqueue({1.6 + Duration, ERideAction::Steer, 0.f});
        Ghost.Enqueue({2.701, ERideAction::Rewind, 0.f});
        for (int32 Tick = 1; Tick <= 325; ++Tick)
        {
            for (auto* Bike : Seats) Bike->AdvanceTo(Tick * Bike->Step, Tuning);
            FBikeInteractions::Resolve(Seats);
        }
        const auto& A = Pivot.GetState();
        const auto& B = Ghost.GetState();
        if (Ghost.IsRewinding() || FMath::Abs(A.Yaw) < 20. || A.Position.X > End || B.Position.X > End ||
            FMath::Abs(A.Position.Y) > Edge || FMath::Abs(B.Position.Y) > Edge)
        {
            AddError(TEXT("Invalid shoulder pivot or course bounds"));
            return false;
        }
        const double Depth = LabContactDepth(A, B);
        ++Cases;
        if (Depth > .1) ++Overlaps;
        if (Depth > Worst)
        {
            Worst = Depth;
            Details = FString::Printf(TEXT("side %.0f yaw %.1f offsets %.0f/%.0f cm"), Side, A.Yaw, Along, Across);
        }
    }
    AddInfo(FString::Printf(TEXT("Oblique rewind: %d/%d overlaps, worst %.3f cm %s"),
        Overlaps, Cases, Worst, *Details));
    TestEqual(TEXT("Contact hulls separate on the first solid step at either shoulder"), Overlaps, 0);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabCrossJumpTest, "RidgeLab.Contact.CrossJump",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabCrossJumpTest::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    int32 Flights = 0, AirContacts = 0, Landings = 0, Crashes = 0, Escaped = 0;
    int32 Longest = 0;
    double Worst = 0.;
    FString Details;
    for (double Lane : {145., 240., 335., 385.})
    for (double Offset : {0., 40., 100.})
    for (double Charge : {.36, .24, .12})
    {
        FBikeSimulation Left, Right;
        Left.SetIdentity({101, 201, 1, 1});
        Right.SetIdentity({102, 202, 2, 1});
        FBikeSimulation* Seats[] = {&Left, &Right};
        for (auto* Bike : Seats)
        {
            const float Turn = Bike == &Left ? 1.f : -1.f;
            Bike->Start(0., FVector(RideLab::FirstStraight + (Turn > 0 ? 0. : Offset), -Turn*Lane, 0.));
            Bike->Enqueue({0., ERideAction::Pedal, 1.f});
            Bike->Enqueue({2.1, ERideAction::Steer, Turn});
            Bike->Enqueue({2.3, ERideAction::Steer, 0.f});
            Bike->Enqueue({2.5 - (Turn > 0 ? .36 : Charge), ERideAction::Jump, 1.f});
            Bike->Enqueue({2.5, ERideAction::Jump, 0.f});
            // Steer apart after both arcs have ended.
            Bike->Enqueue({3.8, ERideAction::Steer, -Turn});
            Bike->Enqueue({4.2, ERideAction::Steer, 0.f});
        }
        const auto& A = Left.GetState();
        const auto& B = Right.GetState();
        bool AirContact = false;
        int32 Streak = 0;
        for (int32 Tick = 1; Tick <= 6*120; ++Tick)
        {
            for (auto* Bike : Seats) Bike->AdvanceTo(Tick*Bike->Step, Tuning);
            FBikeInteractions::Resolve(Seats);
            if (A.IsDown() || B.IsDown()) break;
            AirContact |= !A.bGrounded && !B.bGrounded && A.ContactStep == uint64(Tick);
            if (Tick < 300) continue;
            const double Depth = LabContactDepth(A,B);
            Streak = Depth > .1 ? Streak + 1 : 0;
            Longest = FMath::Max(Longest, Streak);
            if (Depth > Worst)
            {
                Worst = Depth;
                Details = FString::Printf(TEXT("lane %.0f offset %.0f charge %.2f step %d"), Lane, Offset, Charge, Tick);
            }
        }
        if (A.TakeoffStep && A.TakeoffStep == B.TakeoffStep) ++Flights;
        if (AirContact) ++AirContacts;
        if (A.IsDown() || B.IsDown()) { ++Crashes; continue; }
        if (A.LandingStep && B.LandingStep && A.bGrounded && B.bGrounded) ++Landings;
        if (A.Speed > 100. && B.Speed > 100. && FVector::Dist2D(A.Position,B.Position) > 200.) ++Escaped;
    }
    AddInfo(FString::Printf(TEXT("Cross jump: %d paired flights, %d air contacts, %d crashes, %d landings, %d escaped, max %.3f cm %s, longest overlap %d steps"),
        Flights, AirContacts, Crashes, Landings, Escaped, Worst, *Details, Longest));
    TestTrue(TEXT("All pairs complete the jump, including midair contacts"),
        Flights == 36 && AirContacts && Landings == Flights);
    TestTrue(TEXT("Contact hulls separate within 1 mm each step through touchdown"), Worst <= .1);
    TestEqual(TEXT("Every pair still riding can steer apart"), Escaped, Landings);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideLabShoulderLanding, "RidgeLab.Contact.ShoulderLanding",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideLabShoulderLanding::RunTest(const FString& Parameters)
{
    if (!RideLab::Active()) return false;
    const auto Tuning = RideLab::FSetup{}.Tuning();
    const double Edge = RideSurface::ExtentY() - 40.;
    int32 Landings = 0, RearTouches = 0, Escaped = 0, Crashes = 0;
    double Worst = 0.;
    FString Details;
    for (float Side : {-1.f, 1.f})
    for (double Lane : {290., 350., 405., 455.})
    for (double Offset : {-190., -130., -70., -10.})
    for (double Charge : {.24, .36})
    {
        // One rider follows the outer boundary. The other cuts across on a
        // charged jump, then countersteers back into the free riding area.
        FBikeSimulation Outer, Jumper;
        FBikeSimulation* Pair[] = {&Outer, &Jumper};
        Outer.Start(0., FVector(RideLab::FirstStraight + 500. + Offset, Side*Edge, 0.));
        Outer.SetIdentity({101, 201, 1, 1});
        Jumper.Start(0., FVector(RideLab::FirstStraight + 500., Side*(Edge-Lane), 0.));
        Jumper.SetIdentity({102, 202, 2, 1});
        for (auto* Bike : Pair) Bike->Enqueue({0., ERideAction::Pedal, 1.f});
        Jumper.Enqueue({2.1, ERideAction::Steer, Side});
        Jumper.Enqueue({2.3, ERideAction::Steer, 0.f});
        Jumper.Enqueue({2.5-Charge, ERideAction::Jump, 1.f});
        Jumper.Enqueue({2.5, ERideAction::Jump, 0.f});
        Jumper.Enqueue({3.7, ERideAction::Steer, -Side});
        Jumper.Enqueue({4.2, ERideAction::Steer, 0.f});
        const auto& A = Outer.GetState();
        const auto& B = Jumper.GetState();
        bool RearTouch = false;
        for (int32 Tick = 1; Tick <= 6*120; ++Tick)
        {
            for (auto* Bike : Pair) Bike->AdvanceTo(Tick*Bike->Step, Tuning);
            if (Tick >= 300 && !RearTouch && (!B.bGrounded || B.LandingStep == uint64(Tick)))
            {
                const auto L = FRideBounds(A).Wheels, R = FRideBounds(B).Wheels;
                FVector P, Q;
                FMath::SegmentDistToSegmentSafe(L.Start, L.End, R.Start, R.End, P, Q);
                RearTouch = FVector::Distance(P,Q) < L.Radius + R.Radius && P.X < A.Position.X;
            }
            FBikeInteractions::Resolve(Pair);
            if (A.IsDown() || B.IsDown()) break;
            if (Tick < 300) continue;
            const double Depth = LabContactDepth(A,B);
            if (Depth > Worst)
            {
                Worst = Depth;
                Details = FString::Printf(TEXT("side %.0f lane %.0f offset %.0f charge %.2f step %d"),
                    Side, Lane, Offset, Charge, Tick);
            }
        }
        if (RearTouch) ++RearTouches;
        if (A.IsDown() || B.IsDown()) { ++Crashes; continue; }
        if (B.LandingStep && B.bGrounded && A.bGrounded) ++Landings;
        if (A.Speed > 100. && B.Speed > 100. && Edge - Side * B.Position.Y > 200.) ++Escaped;
    }
    AddInfo(FString::Printf(TEXT("Shoulder cut: %d rear touches, %d crashes, %d landings, %d escaped, worst %.3f cm %s"),
        RearTouches, Crashes, Landings, Escaped, Worst, *Details));
    TestTrue(TEXT("Crossing jump reaches the outside rider's rear wheel"), RearTouches > 0);
    TestTrue(TEXT("Shoulder collision hulls separate within 1 mm"), Worst <= .1);
    TestEqual(TEXT("All crossing jumps land without knocking either rider down"), Landings, 64);
    TestEqual(TEXT("Jumper can clear the shoulder while both riders keep moving"), Escaped, 64);
    return true;
}
#endif
