#if WITH_DEV_AUTOMATION_TESTS
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/AutomationTest.h"

namespace
{
    // Compare in player order, deliberately excluding the HUD label that follows the seat.
    bool SameInteractionState(const FRideState& A, const FRideState& B)
    {
        const FTossState& X = A.Toss;
        const FTossState& Y = B.Toss;
        return A.Position == B.Position && A.PushVelocity == B.PushVelocity && A.Reaction == B.Reaction &&
            A.Speed == B.Speed && A.Contacts == B.Contacts && A.ContactStep == B.ContactStep &&
            A.Hits == B.Hits && A.HitStep == B.HitStep && A.Stability == B.Stability &&
            A.bHitConfirmed == B.bHitConfirmed && A.Recovery.Phase == B.Recovery.Phase &&
            X.TargetPlayer == Y.TargetPlayer && X.TargetGeneration == Y.TargetGeneration &&
            X.TargetLife == Y.TargetLife && X.Phase == Y.Phase && X.Marker == Y.Marker &&
            X.Location == Y.Location && X.LockStep == Y.LockStep && X.ReleaseStep == Y.ReleaseStep &&
            X.EndStep == Y.EndStep;
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRideIdentityOrderTest, "RidgeRide.Bike.IdentityOrder",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FRideIdentityOrderTest::RunTest(const FString&)
{
    using Event = ERideInteraction;
    constexpr uint64 Players[] = {17, 50, 91};
    constexpr int32 Permutations[][3] = {{0,1,2}, {0,2,1}, {1,0,2}, {1,2,0}, {2,0,1}, {2,1,0}};
    const FRideTuning Tuning;
    for (const auto Scenario : {Event::Contact, Event::Strike, Event::Lock})
    {
        TArray<FRideState> ExpectedStates;
        TArray<TArray<FRideInteraction>> ExpectedEvents;
        const int32 Steps = Scenario == Event::Lock ? 120 : 36;
        const double Gap = Scenario == Event::Contact ? 55. : Scenario == Event::Strike ? 92. : 620.;
        for (int32 Creation = 0; Creation < 6; ++Creation)
        for (int32 Binding = 0; Binding < 6; ++Binding)
        {
            TArray<FBikeSimulation> Riders;
            Riders.Reserve(3);
            FBikeSimulation* ByPlayer[3] = {};
            for (int32 Role : Permutations[Creation])
            {
                auto& Bike = Riders.AddDefaulted_GetRef();
                ByPlayer[Role] = &Bike;
                Bike.SetIdentity({Players[Role], Players[Role] + 500, uint32(Permutations[Binding][Role]+1), 5});
                Bike.Start(0., FVector(0., Gap * (Role-1), 0.));
                if (Scenario == Event::Lock) Bike.Enqueue({.01, ERideAction::Toss, 1});
                if (Scenario == Event::Strike && Role != 1)
                    Bike.Enqueue({.01, Role ? ERideAction::AttackLeft : ERideAction::AttackRight, 1});
            }
            const bool Reference = !Creation && !Binding;
            TArray<FRideInteraction> Events;
            for (int32 Step = 1; Step <= Steps; ++Step)
            {
                // Even an in-flight toss must track the same participant when enumeration changes.
                FBikeSimulation* View[3];
                const auto& Order = Permutations[(Step + Binding) % 6];
                for (int32 I = 0; I < 3; ++I)
                {
                    View[I] = &Riders[Order[I]];
                    View[I]->AdvanceTo(Step * FBikeSimulation::Step, Tuning);
                }
                Events.Reset();
                FBikeInteractions::Resolve(View, {}, &Events);
                for (int32 I = 0; I < 3; ++I)
                {
                    const auto& S = ByPlayer[I]->GetState();
                    if (Reference) ExpectedStates.Add(S);
                    if (View[I] != &Riders[Order[I]] || !SameInteractionState(S, ExpectedStates[(Step-1)*3+I]))
                    {
                        AddError(FString::Printf(TEXT("State mismatch scenario=%d creation=%d binding=%d step=%d player=%llu"),
                            int32(Scenario), Creation, Binding, Step, Players[I]));
                        return false;
                    }
                }
                if (Reference)
                {
                    ExpectedEvents.Add(Events);
                    for (const auto& E : Events)
                        AddInfo(FString::Printf(TEXT("Interaction scenario=%d step=%d kind=%d actor=%llu target=%llu"),
                            int32(Scenario), Step, int32(E.Kind), E.Actor, E.Target));
                }
                const auto& Expected = ExpectedEvents[Step-1];
                bool Same = Events.Num() == Expected.Num();
                for (int32 I = 0; Same && I < Events.Num(); ++I)
                    Same = Events[I].Kind == Expected[I].Kind && Events[I].Actor == Expected[I].Actor &&
                        Events[I].Target == Expected[I].Target;
                if (!Same)
                {
                    AddError(FString::Printf(TEXT("Event order mismatch scenario=%d creation=%d binding=%d step=%d"),
                        int32(Scenario), Creation, Binding, Step));
                    return false;
                }
                if (Reference && !Events.IsEmpty())
                {
                    Events.Reset();
                    FBikeInteractions::Resolve(View, {}, &Events);
                    TestTrue(TEXT("A repeated commit emits no events"), Events.IsEmpty());
                }
            }
            const auto& Middle = ByPlayer[1]->GetState();
            if (Scenario == Event::Lock)
            {
                TestTrue(TEXT("Same-distance tie uses player ID and current HUD seat"),
                    Middle.Toss.TargetPlayer == 17 && Middle.Toss.Target == Permutations[Binding][0] &&
                    Middle.Toss.Phase == ETossPhase::Hit && ByPlayer[0]->GetState().Hits == 1 &&
                    Middle.Hits == 2 && ByPlayer[2]->GetState().Hits == 0);
            }
            if (Scenario == Event::Strike)
                TestTrue(TEXT("Two simultaneous punches land on one recipient"), Middle.Hits == 2 && Middle.Stability == 60.);
            if (Scenario == Event::Contact)
                TestTrue(TEXT("Three riders collide together"), Middle.ContactStep == 1 &&
                    ByPlayer[0]->GetState().ContactStep == 1 && ByPlayer[2]->GetState().ContactStep == 1);
        }
        TestTrue(TEXT("Simultaneous events are emitted by stable player ID"), ExpectedEvents.ContainsByPredicate(
            [Scenario](const auto& Row)
            {
                if (Row.Num() < 2 || Row[0].Kind != Scenario || Row[1].Kind != Scenario) return false;
                if (Scenario == Event::Contact) return Row[0].Actor == 17 && Row[0].Target == 50 &&
                    Row[1].Actor == 50 && Row[1].Target == 91;
                if (Scenario == Event::Strike) return Row[0].Actor == 17 && Row[0].Target == 50 &&
                    Row[1].Actor == 91 && Row[1].Target == 50;
                return Row.Num() == 3 && Row[0].Actor == 17 && Row[0].Target == 50 &&
                    Row[1].Actor == 50 && Row[1].Target == 17 && Row[2].Actor == 91 && Row[2].Target == 50;
            }));
    }

    for (bool SamePlayer : {false, true})
    {
        FBikeSimulation Owner, Receiver;
        Owner.SetIdentity({101, 201, 1, 1});
        Owner.Start(0., FVector::ZeroVector);
        Owner.Enqueue({.01, ERideAction::Toss, 1});
        Receiver.SetIdentity({102, 202, 2, 1});
        Receiver.Start(0., FVector(620.,180.,0.));
        FBikeSimulation* Pair[] = {&Owner, &Receiver};
        for (int32 Step = 1; Step <= 120; ++Step)
        {
            if (Step == 40)
            {
                Owner.SetIdentity({101, 201, 2, 1});
                Receiver.SetIdentity({102, 202, 1, 1});
            }
            if (Step == 45)
            {
                TestTrue(TEXT("Replacement occurs in flight"), Owner.GetState().Toss.Phase == ETossPhase::Flying);
                TestTrue(TEXT("Live remap keeps target and refreshes HUD seat"), Owner.GetState().Toss.TargetPlayer == 102 &&
                    Owner.GetState().Toss.Target == 0);
                // Same seat, same life counter. Change just the player or just the generation.
                Receiver.SetIdentity({SamePlayer ? 102u : 103u, 202, 1, SamePlayer ? 2u : 1u});
            }
            for (auto* Bike : Pair) Bike->AdvanceTo(Step * FBikeSimulation::Step, Tuning);
            FBikeInteractions::Resolve(Pair);
        }
        const auto& Toss = Owner.GetState().Toss;
        TestTrue(TEXT("Expired target never tags replacement"), Toss.Phase == ETossPhase::Lost &&
            Toss.EndStep == 45 && Toss.Target == INDEX_NONE && Toss.TargetPlayer == 102 &&
            Toss.TargetGeneration == 1 && !Receiver.GetState().Hits);
        Owner.SetIdentity({101, 201, 1, 1});
        for (const auto Invalid : {FRideIdentity{101,202,2,1}, FRideIdentity{102,201,2,1},
            FRideIdentity{102,202,1,1}, FRideIdentity{102,202,2,0}})
        {
            Receiver.SetIdentity(Invalid);
            TestFalse(TEXT("Reject ambiguous or expired roster"), FBikeInteractions::Order(Pair));
        }
    }
    AddInfo(TEXT("Interaction replay verified 3 scenarios x 6 creation orders x 6 seat assignments"));
    return true;
}
#endif
