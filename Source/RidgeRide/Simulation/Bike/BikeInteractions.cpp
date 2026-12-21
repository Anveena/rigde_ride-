#include "BikeInteractions.h"
#include "Vehicles/Bike/BikeMount.h"

FRiderPose::FRiderPose(double Shift, double Charge, double Reaction, double Stand, double Crank,
    EAirMove InMove, double InStyle, double InPhase) : Move(InMove), Style(InStyle), Phase(InPhase)
{
    const double Tuck = FMath::Max(0.0, -Shift);
    Hip = FVector(-19 - 12 * Shift, 0, 88 - 6 * Charge - 2 * Tuck);
    Spine = FRotator(-40 - 10 * Tuck + 5 * Shift - 5 * Charge, 0, 18 * Reaction);
    Hip += Stand * FVector(10.,3.*FMath::Sin(Crank),11. + 1.5*FMath::Cos(2.*Crank));
    Spine.Pitch -= Stand * 6.;
    Spine.Roll += Stand * 4. * FMath::Sin(Crank);
    // Keep both feet reachable even with the rearward weight shift at bottom dead centre.
    for (int32 Side : {-1,1})
    {
        const FVector Foot = BikeMount::Pedal(Side,Crank);
        const double Run = FVector::DistSquared2D(Hip+FVector(0,Side*11,0),Foot);
        Hip.Z = FMath::Min(Hip.Z, Foot.Z + FMath::Sqrt(FMath::Max(0.,85.*85.-Run)));
    }
    using E = EAirMove;
    if (Move == E::Superman || Move == E::Indian || Move == E::Scissors)
    {
        Hip = FMath::Lerp(Hip,FVector(-50,0,114),Style);
        Spine.Pitch = FMath::Lerp(Spine.Pitch,-85.,Style);
    }
    else if (Move == E::Cliff)
    {
        Hip = FMath::Lerp(Hip,FVector(19,0,155),Style);
        Spine.Pitch = FMath::Lerp(Spine.Pitch,4.,Style);
    }
    else if (Move == E::Nac || Move == E::Can || Move == E::DoubleCan || Move == E::Candy || Move == E::HeelClick)
    {
        Hip += FVector(7,-9,15) * Style;
        Spine.Yaw += (Move == E::Nac ? -32. : 18.) * Style;
    }
    auto Body = [&](FVector H, FRotator Angle)
    {
        Hip = FMath::Lerp(Hip,H,Style);
        Spine = FMath::Lerp(Spine,Angle,Style);
    };
    switch (Move)
    {
    case E::Wrap: Body({-8,-10,107},{-48,-36,-14}); break;
    case E::Kneel: Body({23,0,136},{-18,0,0}); break;
    case E::Switch: Body({-43,-12,115},{-73,-33,24}); break;
    case E::McMetz: Body({-50,0,121},{-74,0,-20}); break;
    case E::LookDown: Body({-23,0,111},{-64,23,43}); break;
    case E::BarHop: Body({23,0,125},{-18,0,0}); break;
    case E::Eagle: Body({-8,0,113},{-20,0,0}); break;
    case E::Lazy: Body({-14,0,100},{61,0,0}); break;
    case E::Barney: Body({-36,6,103},{-53,21,0}); break;
    case E::Toboggan: Body({-30,0,103},{-60,36,15}); break;
    case E::Cordova: Body({11,0,134},{38,0,0}); break;
    case E::AirWalk: Body({-38,0,119},{-72,0,12}); break;
    case E::Hart: Body({-8,0,162},{-144,0,0}); break;
    case E::Whip: Body({-25,-15,110},{-46,-41,18}); break;
    case E::Summit: Body({-49,0,121},{-80,0,0}); break;
    default: break;
    }
    if (Move == E::Table) Spine.Roll -= 39. * Style;
    Up = Spine.RotateVector(FVector::UpVector);
    // Bring the torso towards constrained contacts instead of lengthening
    // forearms. Free hands already move relative to the shoulder.
    if (Style>0.)
    {
        for (int32 Pass=0; Pass<2; ++Pass)
        for (int32 Side : {-1,1})
        {
            const FVector Delta = Hand(Side,0.) - Shoulder(Side);
            Hip += Delta - Delta.GetClampedToMaxSize(63.9);
        }
    }
}

FVector FRiderPose::Shoulder(int32 Side) const
{
    return Hip + Up * 46 + Spine.RotateVector(FVector(0, 18 * Side, 0));
}

FVector FRiderPose::Hand(int32 Side, double Strike, double Toss) const
{
    using E = EAirMove;
    if (Style>0.)
    {
        const FVector Root = Shoulder(Side);
        auto Reach = [&](FVector Goal) { return FMath::Lerp(Grip(Side),Root+(Goal-Root).GetClampedToMaxSize(64.),Style); };
        if (Move==E::Lazy) return Reach(Root + FVector(-51,Side*19,23));
        if (Move==E::Eagle || Move==E::Kneel) return Reach(Root+FVector(2,Side*54, Move==E::Eagle ? 28 : -12));
        if (Move==E::Cordova) return Reach(Root+FVector(-42,Side*25,-38));
        if ((Move==E::Toboggan || Move==E::Barney) && Side>0) return Reach(BikeMount::Seat()+FVector(0,6,0));
        if ((Move==E::McMetz || Move==E::Summit) && Side<0) return Reach(Root+FVector(-60,-12,12));
        if (Move==E::BarHop) return Reach(Root+FVector(22,Side*37,-42));
    }
    if (Style > 0 && ((Side > 0 && Move == EAirMove::OneHand) || Move == EAirMove::NoHands || Move == EAirMove::Cliff))
    {
        const FVector Reach = Move == EAirMove::Cliff ? FVector(0,Side*24,55) : FVector(-15,Side*55,22);
        return FMath::Lerp(Grip(Side), Shoulder(Side) + Reach, Style);
    }
    if (Side > 0 && Toss > 0)
    {
        return FMath::Lerp(Grip(Side), Shoulder(Side) + FVector(27, 14, 34), Toss);
    }
    const double Alpha = FMath::Max(0., Side * Strike);
    const FVector Extended = Shoulder(Side) + FVector(0, Side * 62, -8);
    return FMath::Lerp(Grip(Side), Extended, Alpha);
}

FVector FRiderPose::Boot(int32 Side,double Crank) const
{
    const FVector Pedal = BikeMount::Pedal(Side,Crank);
    if (Style <= 0.) return Pedal;
    using E = EAirMove;
    FVector Goal = Pedal;
    const double Arch = FMath::Sin(Style * UE_DOUBLE_PI);
    switch (Move)
    {
    case E::Wrap: if (Side>0) Goal=FVector(42,-34,119); break;
    case E::Kneel: Goal=FVector(-1,Side*19,110); break;
    case E::Switch: Goal=FVector(-103,-Side*39,113+Side*24); break;
    case E::McMetz: Goal=FVector(-121,Side*22,158); break;
    case E::LookDown: Goal=FVector(-50,Side*28,51); break;
    case E::BarHop: Goal=FVector(97,Side*14,116); break;
    case E::Eagle: Goal=FVector(5,Side*84,114); break;
    case E::Lazy: Goal=FVector(64,Side*12,107); break;
    case E::Barney: if (Side>0) Goal=FVector(-78,42,105); break;
    case E::Toboggan: break;
    case E::Cordova: Goal=FVector(48,Side*17,98); break;
    case E::AirWalk:
    {
        const double Beat = Phase*4.*UE_DOUBLE_PI;
        Goal=FVector(-74.+Side*37.*FMath::Cos(Beat),Side*18,106.-Side*25.*FMath::Sin(Beat));
        break;
    }
    case E::Hart: Goal=FVector(-25,Side*14,242); break;
    case E::Whip: Goal=FVector(-75+Side*10,-62,91+Side*10); break;
    case E::Summit: Goal=FVector(-110,Side*45,154); break;
    case E::Nac: if (Side>0) Goal = FVector(-61,-51,80); break;
    case E::Can: if (Side>0) Goal = FVector(42,-56,91); break;
    case E::DoubleCan: Goal = FVector(33 + Side*8,-57,90 + Side*12); break;
    case E::OneLeg: if (Side>0) Goal = FVector(-29,74,61); break;
    case E::NoFeet: Goal = FVector(-21,Side*72,51); break;
    case E::Superman: Goal = FVector(-129,Side*15,119); break;
    case E::Scissors: Goal = FVector(-114,Side*31,110 + Side*38); break;
    case E::Indian: Goal = FVector(-122,-Side*13,115 + Side*15); break;
    case E::HeelClick: Goal = FVector(51,Side*6,142); break;
    case E::Cliff: Goal = FVector(39,Side*20,101); break;
    case E::Candy: if (Side>0) Goal = FVector(65,12,111); break;
    default: break;
    }
    FVector Foot = FMath::Lerp(Pedal,Goal,Style);
    if ((Move == E::Nac || Move == E::Can || Move == E::DoubleCan) && Side > 0)
    {
        Foot.X += (Move == E::Nac ? -26. : 18.) * Arch;
        Foot.Z += 49.*Arch;
        Foot.Y += 20.*Arch;
    }
    if (Move == E::HeelClick || (Move == E::Candy && Side > 0)) Foot += FVector(-12,Side*33,43)*Arch;
    if (Move==E::BarHop || Move==E::Lazy || Move==E::Kneel || Move==E::Cordova || (Move==E::Wrap && Side>0))
        Foot += FVector(17,Side*30,64)*Arch;
    if (Move==E::Whip) Foot += FVector(-23,0,53)*Arch;
    const FVector Socket = Hip + FVector(0,Side*11,0);
    return Socket + (Foot - Socket).GetClampedToMaxSize(86.);
}

FRideBounds::FRideBounds(const FRideState& Bike)
    : Pose(Bike.WeightShift, Bike.JumpCharge + Bike.Impact.Compression, Bike.Reaction,Bike.Stand,Bike.CrankAngle,Bike.Move().Id,Bike.Style,Bike.MovePhase())
{
    const FVector Pivot(0, 0, BikeContact::Radius);
    const FRotator Rotation(Bike.Support.Pitch + Bike.Flip, Bike.Yaw + Bike.Turn, Bike.Support.Roll + Bike.TrickPose);
    Frame = FTransform(Rotation, Bike.Position + Pivot - Rotation.RotateVector(Pivot));
    const FVector Span(BikeContact::HalfBase + BikeContact::Radius - 22, 0, 0);
    Wheels = {Frame.TransformPosition(Pivot - Span), Frame.TransformPosition(Pivot + Span), 22};
    Bar = {Frame.TransformPosition(Pose.Grip(-1)), Frame.TransformPosition(Pose.Grip(1)), 7};
    Body = {Frame.TransformPosition(Pose.Hip), Frame.TransformPosition(Pose.Shoulder(0)), 22};
}

FRideCapsule FRideBounds::Reach(int32 Side) const
{
    return {Frame.TransformPosition(Pose.Shoulder(Side)), Frame.TransformPosition(Pose.Hand(Side, Side)), 10};
}

bool FBikeInteractions::InReach(const FRideState& Attacker, const FRideState& Target, int32 Side)
{
    if (!Side || !Attacker.bGrounded || !Target.bGrounded || Target.IsDown() ||
        Attacker.IsDown() || FVector::DistSquared(Attacker.Position, Target.Position) > 250 * 250)
    {
        return false;
    }
    const FRideCapsule Arm = FRideBounds(Attacker).Reach(Side);
    const FRideCapsule Body = FRideBounds(Target).Body;
    FVector OnArm, OnBody;
    FMath::SegmentDistToSegmentSafe(Arm.Start, Arm.End, Body.Start, Body.End, OnArm, OnBody);
    return FVector::DotProduct(OnBody - Arm.Start, Arm.End - Arm.Start) > 0 &&
        FVector::DistSquared(OnArm, OnBody) <= FMath::Square(Arm.Radius + Body.Radius);
}

bool FBikeInteractions::Separate(FBikeSimulation& A, FBikeSimulation& B)
{
    FRideState& First = A.State;
    FRideState& Second = B.State;
    if (First.IsDown() || Second.IsDown()) return false;
    const FVector Delta = Second.Position - First.Position;
    if (Delta.SizeSquared() > 320 * 320)
    {
        return false;
    }
    const FRideBounds Left(First), Right(Second);
    double Depth = 0;
    FVector Normal = FVector::ZeroVector;
    for (const auto* ShapeA : {&Left.Wheels, &Left.Bar, &Left.Body})
    for (const auto* ShapeB : {&Right.Wheels, &Right.Bar, &Right.Body})
    {
        const auto& L = *ShapeA;
        const auto& R = *ShapeB;
        FVector P, Q;
        FMath::SegmentDistToSegmentSafe(L.Start, L.End, R.Start, R.End, P, Q);
        const FVector Offset = Q - P;
        const double HorizontalSq = FMath::Square(L.Radius + R.Radius) - FMath::Square(Offset.Z);
        if (HorizontalSq <= Offset.SizeSquared2D())
        {
            continue;
        }
        const double Overlap = FMath::Sqrt(HorizontalSq) - Offset.Size2D();
        if (Overlap > Depth)
        {
            Depth = Overlap;
            Normal = Offset.GetSafeNormal2D();
            if (Normal.IsNearlyZero())
            {
                Normal = Delta.GetSafeNormal2D();
                // Releasing rewind can put two long wheel axes on the same
                // line. Slide apart sideways instead of through the full bike.
                const FVector Axis = (L.End - L.Start).GetSafeNormal2D();
                if (ShapeA == &Left.Wheels && ShapeB == &Right.Wheels &&
                    FMath::Abs(Axis | (R.End - R.Start).GetSafeNormal2D()) > .99)
                {
                    Normal = FVector(-Axis.Y, Axis.X, 0.);
                    if ((Normal | Delta) < 0.) Normal = -Normal;
                }
                else if (Normal.IsNearlyZero())
                {
                    Normal = FVector::RightVector;
                }
                // The closest points coincide, so include the portion of the
                // centre lines that overlaps on the chosen separation axis.
                Depth += FMath::Max(0., FMath::Max(L.Start | Normal, L.End | Normal)
                    - FMath::Min(R.Start | Normal, R.End | Normal));
            }
        }
    }
    if (Depth <= .001)
    {
        return false;
    }
    // Resolve sideways in the riding plane. Never move a wheel through the slope.
    const FVector Half = Normal * (.5 * Depth);
    const FVector2D TargetA(First.Position - Half), TargetB(Second.Position + Half);
    A.MoveAfterContact(-Half);
    B.MoveAfterContact(Half);
    // At a corner the end stop may block one rider's X and the shoulder
    // the other's Y. Transfer only the blocked components to the opposite bike.
    const FVector2D BlockedA = FVector2D(First.Position) - TargetA;
    const FVector2D BlockedB = FVector2D(Second.Position) - TargetB;
    if (!BlockedA.IsNearlyZero(.001)) B.MoveAfterContact(FVector(BlockedA, 0.));
    if (!BlockedB.IsNearlyZero(.001)) A.MoveAfterContact(FVector(BlockedB, 0.));
    // Only relative closing velocity transfers load between riders.
    const double Closing = FVector::DotProduct(
        FRotator(0,First.TravelYaw,0).Vector() * First.Speed -
        FRotator(0,Second.TravelYaw,0).Vector() * Second.Speed, Normal);
    auto Bump = [Closing](FBikeSimulation& Bike, const FVector& Away)
    {
        FRideState& State = Bike.State;
        const FVector Forward = FRotator(0, State.TravelYaw, 0).Vector();
        const double Into = FMath::Max(0., -FVector::DotProduct(Forward, Away));
        if (State.ContactTime <= 0.)
        {
            State.ContactStep = Bike.StepIndex;
            ++State.Contacts;
            if (Into > .5 && Closing > 0. && State.bGrounded)
            {
                Bike.ImpactResponse(Away, Closing * .55, false);
                if (State.IsDown()) return;
            }
            State.Speed *= .98 - .35 * Into;
            State.Reaction = .55 * FVector::DotProduct(Away, FVector::CrossProduct(FVector::UpVector, Forward));
            State.PushVelocity += Away * FMath::Min(125., State.Speed * Into * .25);
        }
        State.ContactTime = .25;
    };
    Bump(A, -Normal);
    Bump(B, Normal);
    return true;
}

void FBikeInteractions::RetireTarget(FBikeSimulation& Owner,FRideIdentity Departed)
{
    // A roster change is a committed boundary. The new roster must also
    // be able to restore the previous pose and every reachable rewind frame.
    auto Retire=[&](FTossState& Toss,uint64 Step)
    {
        if (Toss.TargetPlayer!=Departed.Player || Toss.TargetGeneration!=Departed.Generation) return;
        Toss.Target=INDEX_NONE;
        if (Toss.Active())
        {
            Toss.Phase=ETossPhase::Lost;
            Toss.EndStep=Step;
        }
    };
    Retire(Owner.State.Toss,Owner.StepIndex);
    Retire(Owner.PreviousState.Toss,Owner.StepIndex ? Owner.StepIndex-1 : 0);
    for (int32 I=1;I<=Owner.HistoryCount;++I)
    {
        constexpr int32 Capacity=FBikeSimulation::HistoryCapacity;
        auto& Frame=Owner.History[(Owner.HistoryHead+Capacity-I)%Capacity];
        Retire(Frame.State.Toss,Frame.RecordedStep);
    }
}

bool FBikeInteractions::Order(TArrayView<FBikeSimulation*> Bikes)
{
    // Check the complete roster before publishing any changes. Compare IDs
    // directly for the small field so no hash tables are built on the hot path.
    for (int32 I = 0; I < Bikes.Num(); ++I)
    {
        if (!Bikes[I] || !Bikes[I]->Identity.IsValid()) return false;
        const auto& Id = Bikes[I]->Identity;
        for (int32 J = 0; J < I; ++J)
        {
            const auto& Other = Bikes[J]->Identity;
            if (Id.Player == Other.Player || Id.Seat == Other.Seat || Id.Equipment == Other.Equipment)
                return false;
        }
    }
    // Insertion sort is linear when the roster is already in canonical order.
    for (int32 I = 1; I < Bikes.Num(); ++I)
    {
        int32 J = I;
        while (J && Bikes[J]->Identity.Player < Bikes[J-1]->Identity.Player)
        {
            Swap(Bikes[J-1], Bikes[J]);
            --J;
        }
    }
    return true;
}

void FBikeInteractions::Resolve(TArrayView<FBikeSimulation*> Riders, TConstArrayView<FRideCapsule> Branches,
    TArray<FRideInteraction>* Events)
{
    // Keep the caller's seat order intact. All phases, including distance ties,
    // traverse the same player order. A repeated commit must not apply damage twice.
    TArray<FBikeSimulation*, TInlineAllocator<16>> Bikes;
    Bikes.Append(Riders.GetData(), Riders.Num());
    if (Bikes.Num() > 1 && !Order(Bikes)) return;
    // A paused local trick review can hold one participant while others advance.
    bool HasNewStep = false;
    for (const auto* Bike : Bikes)
    {
        if (!Bike) return;
        HasNewStep |= !Bike->StepIndex || Bike->StepIndex != Bike->ResolvedStep;
    }
    if (!HasNewStep) return;

    // Solid trunks and gate posts stop riders. Thin overhangs are decoration for bikes.
    for (FBikeSimulation* Bike : Bikes)
    {
        auto& S = Bike->State;
        if (Bike->IsRewinding() || S.IsDown()) continue;
        for (const FRideCapsule& Tree : Branches)
        {
            if (!Tree.bSolid || FVector::DistSquared2D(S.Position, Tree.Start) > 180 * 180) continue;
            const FRideBounds Bounds(S);
            FVector Wheel, Trunk;
            // Vertical posts meet the round tire at the same horizontal reach
            // regardless of fork pitch. Keep the side thickness of the riding hull.
            const FVector Overhang = FRotator(0,S.Yaw,0).Vector() * (BikeContact::Radius - Bounds.Wheels.Radius);
            FMath::SegmentDistToSegmentSafe(Bounds.Axle(-1) - Overhang,
                Bounds.Axle(1) + Overhang, Tree.Start, Tree.End, Wheel, Trunk);
            const double Depth = Bounds.Wheels.Radius + Tree.Radius - FVector::Distance(Wheel, Trunk);
            if (Depth <= 0) continue;
            const FVector Away = (Wheel - Trunk).GetSafeNormal2D();
            Bike->MoveAfterContact(Away * (Depth + .1));
            const FVector Velocity = FRotator(0,S.TravelYaw,0).Vector() * S.Speed + S.PushVelocity;
            const double Closing = -FVector::DotProduct(Away, Velocity);
            if (Closing > 0.) Bike->ImpactResponse(Away, Closing, true, 1.,Tree.Source,Tree.ObjectId);
            if (S.IsDown()) break;
        }
    }
    // Multiple passes let wall and multi-rider contacts settle. Contact feedback
    // is latched separately from positional correction.
    constexpr int32 Passes = 3;
    for (int32 Pass = 0; Pass < Passes; ++Pass)
    for (int32 I = 0; I < Bikes.Num(); ++I)
    for (int32 J = I + 1; J < Bikes.Num(); ++J)
    {
        auto& A = *Bikes[I];
        auto& B = *Bikes[J];
        if (A.IsRewinding() || B.IsRewinding()) continue;
        const bool NewContact = A.State.ContactTime <= 0. || B.State.ContactTime <= 0.;
        if (!Separate(A, B)) continue;
        if (Events && NewContact) Events->Add({ERideInteraction::Contact, A.Identity.Player, B.Identity.Player});
        if (Pass + 1 != Passes) continue;
        // In flight a wheel can touch the bar and torso on opposite sides.
        // Finish settling only that pair instead of sweeping the whole field again.
        if (!A.State.bGrounded || !B.State.bGrounded)
        {
            for (int32 Extra = 0; Extra < 8; ++Extra)
                if (!Separate(A, B)) break;
        }
    }

    struct FHit
    {
        uint64 Attacker;
        FBikeSimulation* Target;
        FVector Direction;
        int32 Tier;
        double Loss;
    };
    TArray<FHit, TInlineAllocator<16>> Hits;
    for (FBikeSimulation* Rider : Bikes)
    {
        const int32 Side = Rider->TakeAttack();
        if (!Side)
        {
            continue;
        }
        FRideState& Source = Rider->State;
        FBikeSimulation* Closest = nullptr;
        double Best = TNumericLimits<double>::Max();
        for (FBikeSimulation* Candidate : Bikes)
        {
            const double Dist = FVector::DistSquared(Source.Position, Candidate->State.Position);
            if (Candidate != Rider && !Candidate->IsRewinding() && Dist < Best && InReach(Source, Candidate->State, Side))
            {
                Best = Dist;
                Closest = Candidate;
            }
        }
        if (Closest)
        {
            Source.bHitConfirmed = true;
            const FVector Direction = FRotator(0, Source.Yaw, 0).RotateVector(FVector(0, Side, 0));
            const double Loss = (20 + 10 * Source.CombatTier) * Rider->Power / Closest->Resistance;
            Hits.Add({Rider->Identity.Player, Closest, Direction, Source.CombatTier, Loss});
        }
    }
    // Simultaneous strikes are selected before any stagger can cancel another.
    for (const FHit& Hit : Hits)
    {
        if (!Hit.Target->State.IsDown())
        {
            Hit.Target->ReceiveHit(Hit.Direction, Hit.Tier, Hit.Loss);
            if (Events) Events->Add({ERideInteraction::Strike, Hit.Attacker, Hit.Target->Identity.Player});
        }
    }
    ResolveTosses(Bikes, Branches, Events);
    for (auto* Bike : Bikes) Bike->ResolvedStep = Bike->StepIndex;
}
