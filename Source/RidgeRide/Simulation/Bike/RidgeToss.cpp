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

void FBikeInteractions::ResolveTosses(TArrayView<FBikeSimulation*> Bikes, TConstArrayView<FRideCapsule> Branches)
{
    for (FBikeSimulation* Owner : Bikes)
    {
        FRideState& Rider = Owner->State;
        FTossState& Toss = Rider.Toss;
        const uint64 Step = Owner->GetStepIndex();
        auto Finish = [&](ETossPhase Phase)
        {
            Toss.Phase = Phase;
            Toss.EndStep = Step;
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
                    Toss.Target = I;
                    Toss.TargetLife = Other.Life;
                }
            }
            if (Toss.Target == INDEX_NONE || Best > TossRange)
            {
                Toss.Range = Toss.Target == INDEX_NONE ? 0. : Best;
                Toss.Target = INDEX_NONE;
                Finish(ETossPhase::OutOfRange);
                continue;
            }
            Toss.LockStep = Step;
            Toss.Phase = ETossPhase::Locked;
            Rider.AttackCooldown = 1.5;
        }
        if (!Toss.Active())
        {
            continue;
        }
        if (!Bikes.IsValidIndex(Toss.Target) || Bikes[Toss.Target]->State.Life != Toss.TargetLife)
        {
            Finish(ETossPhase::Lost);
            continue;
        }
        FBikeSimulation& Other = *Bikes[Toss.Target];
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
