#include "BikeInteractions.h"
#include "World/Terrain/RideSurface.h"

namespace
{
    constexpr int32 WindupSteps = 30;
    constexpr double TokenRadius = 7.;

    // Arcade animation: the marker belongs to the locked rider for the entire
    // flight. A branch consumes the token without rerunning target selection.
    bool Intercept(const FVector& From, const FVector& To, TConstArrayView<FRideCapsule> Branches, FVector& Point)
    {
        for (const FRideCapsule& Branch : Branches)
        {
            FVector OnPath, OnBranch;
            FMath::SegmentDistToSegmentSafe(From, To, Branch.Start, Branch.End, OnPath, OnBranch);
            if (FVector::DistSquared(OnPath, OnBranch) <= FMath::Square(TokenRadius + Branch.Radius))
            {
                Point = OnPath;
                return true;
            }
        }
        return false;
    }
}

void FBikeInteractions::ResolveTosses(TArrayView<FBikeSimulation*> Bikes, TConstArrayView<FRideCapsule> Branches,
    TArray<FRideInteraction>* Events)
{
    for (FBikeSimulation* Owner : Bikes)
    {
        FRideState& Rider = Owner->State;
        FTossState& Toss = Rider.Toss;
        const uint64 Step = Owner->GetStepIndex();
        auto Emit = [&](ERideInteraction Kind)
        {
            if (Events) Events->Add({Kind, Owner->Identity.Player, Toss.TargetPlayer});
        };
        auto Finish = [&](ETossPhase Phase)
        {
            Toss.Phase = Phase;
            Toss.EndStep = Step;
            switch (Phase)
            {
            case ETossPhase::Hit: Emit(ERideInteraction::Hit); break;
            case ETossPhase::Blocked: Emit(ERideInteraction::Blocked); break;
            case ETossPhase::OutOfRange: Emit(ERideInteraction::OutOfRange); break;
            case ETossPhase::Lost: Emit(ERideInteraction::Lost); break;
            default: checkNoEntry();
            }
        };
        if (Toss.Phase != ETossPhase::Locked)
        {
            Toss.HandPose = FMath::Max(0., Toss.HandPose - 1. / 25.);
        }
        if (!Toss.Active() && Toss.EndStep && Step - Toss.EndStep > 120)
        {
            Toss = {};
        }
        if (Rider.bTossPressed && !Toss.Active() && Rider.bGrounded && !Rider.IsDown() && Rider.HitStep != Step)
        {
            Rider.bTossPressed = false;
            Toss = {};
            double Best = TNumericLimits<double>::Max();
            for (int32 I = 0; I < Bikes.Num(); ++I)
            {
                const FRideState& Other = Bikes[I]->State;
                if (Bikes[I] == Owner || Bikes[I]->IsRewinding() || Other.IsDown())
                {
                    continue;
                }
                const double Distance = FVector::Dist(Rider.Position, Other.Position);
                if (Distance < Best)
                {
                    Best = Distance;
                    Toss.TargetPlayer = Bikes[I]->Identity.Player;
                    Toss.TargetGeneration = Bikes[I]->Identity.Generation;
                    Toss.TargetLife = Other.Life;
                }
            }
            if (!Toss.TargetPlayer || Best > TossRange)
            {
                Toss.Range = Toss.TargetPlayer ? Best : 0.;
                Toss.TargetPlayer = 0;
                Toss.TargetGeneration = Toss.TargetLife = 0;
                Finish(ETossPhase::OutOfRange);
                continue;
            }
            Toss.LockStep = Step;
            Toss.Phase = ETossPhase::Locked;
            Emit(ERideInteraction::Lock);
            Rider.AttackCooldown = 1.5;
        }
        if (!Toss.TargetPlayer && !Toss.Active()) continue;
        // A slot may move while a bottle is flying or still showing feedback.
        // Never relabel the old recipient with the replacement's seat.
        FBikeSimulation* Recipient = nullptr;
        for (auto* Bike : Bikes)
        {
            if (Bike != Owner && Bike->Identity.Player == Toss.TargetPlayer &&
                Bike->Identity.Generation == Toss.TargetGeneration && Bike->State.Life == Toss.TargetLife)
            {
                Recipient = Bike;
                break;
            }
        }
        Toss.Target = Recipient ? int32(Recipient->Identity.Seat) - 1 : INDEX_NONE;
        if (!Toss.Active()) continue;
        if (!Recipient)
        {
            Finish(ETossPhase::Lost);
            continue;
        }
        FBikeSimulation& Other = *Recipient;
        Toss.Marker = FRideBounds(Other.State).Helmet();
        Toss.Range = FVector::Dist(Rider.Position, Other.State.Position);
        if (Other.IsRewinding() || Other.State.IsDown())
        {
            Finish(ETossPhase::Lost);
            continue;
        }
        if (Toss.Phase == ETossPhase::Locked)
        {
            if (!Rider.bGrounded || Rider.HitStep == Step || Rider.IsDown())
            {
                Finish(ETossPhase::Lost);
                continue;
            }
            const uint64 Age = Step - Toss.LockStep;
            Toss.HandPose = FMath::SmoothStep(0., 1., double(Age) / WindupSteps);
            if (Age < WindupSteps)
            {
                continue;
            }
            if (Toss.Range > TossRange)
            {
                Finish(ETossPhase::OutOfRange);
                continue;
            }
            Toss.Phase = ETossPhase::Flying;
            Toss.Start = Toss.Location = FRideBounds(Rider).TossHand();
            Toss.ReleaseStep = Step;
            Emit(ERideInteraction::Release);
            Toss.FlightSteps = 42 + FMath::RoundToInt(36 * Toss.Range / TossRange);
            continue;
        }

        const double Progress = FMath::Min(1., double(Step - Toss.ReleaseStep) / Toss.FlightSteps);
        const FVector Next = FMath::Lerp(Toss.Start, Toss.Marker, Progress)
            + FVector::UpVector * (85. * FMath::Sin(UE_DOUBLE_PI * Progress));
        FVector Interception;
        if (Intercept(Toss.Location, Next, Branches, Interception))
        {
            Toss.Location = Interception;
            Finish(ETossPhase::Blocked);
            continue;
        }
        Toss.Location = Next;
        if (Next.Z <= RideSurface::Support(Next).Height + TokenRadius)
        {
            Finish(ETossPhase::Lost);
        }
        else if (Progress >= 1.)
        {
            Finish(ETossPhase::Hit);
            Other.ReceiveHit((Other.State.Position - Rider.Position).GetSafeNormal2D(), 0,
                20. * Owner->Power / Other.Resistance, EFallCause::Helmet);
        }
    }
}
