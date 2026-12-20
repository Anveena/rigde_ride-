#include "Simulation/Bike/BikeSimulation.h"
#include "Framework/RideStreaming.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Common/SnowContact.h"

// Integrate the strongest material on each interval of travel. Overlapping
// foliage clusters should not multiply resistance by the number of leaves.
double FVolumeResistance::Integrate(const FContactScene& Scene,const FVector& A,const FVector& B,int32& Body)
{
    Scene.Volumes(A,B,Query);
    const auto& Spans=Query.Spans;
    if (Spans.IsEmpty()) return 0.;
    Cuts.Reset();
    for (const auto& Span : Spans)
    {
        Cuts.Add(Span.Start);
        Cuts.Add(Span.End);
    }
    Cuts.Sort();
    // Break ties only within the first interval that reaches peak drag.
    double Loss=0., Peak=0., First=-1.;
    for (int32 I=1;I<Cuts.Num();++I)
    {
        const double L=Cuts[I-1], R=Cuts[I];
        if (R<=L) continue;
        double MaxDrag=0.;
        for (const auto& Span : Spans)
        {
            if (Span.Start>L || Span.End<R) continue;
            const double Drag=Scene.Materials[Scene.Bodies[Span.Body].Material].DragPerM;
            MaxDrag=FMath::Max(MaxDrag,Drag);
            if (Drag>Peak || (Drag==Peak && First==L && Span.Body!=Body && Scene.ContactBefore(Scene.Bodies[Span.Body],Scene.Bodies[Body])))
            {
                First=L;
                Peak=Drag;
                Body=Span.Body;
            }
        }
        Loss+=(R-L)*MaxDrag;
    }
    return Loss*FVector::Dist(A,B)*.01;
}

void FBikeSimulation::ResolveWorldContact()
{
#if WITH_DEV_AUTOMATION_TESTS
    if (RideSurface::Probe) return;
#endif
    const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
    auto& S=State;
    const auto& Prev=PreviousState;
    if (S.Life==Prev.Life && !S.IsDown())
        FRideStreaming::Require((FBox(Prev.Position,Prev.Position)+S.Position).ExpandBy(200.));
    if (Scene.Bodies.IsEmpty() || S.IsDown() || S.Life!=Prev.Life || S.SnowRecovery>0.) return;
    FWorldHit Hit;
    FName Part;
    auto Probe=[&](const TCHAR* Label,FVector Local,double Radius)
    {
        auto Center=[&](const FRideState& Frame)
        {
            return Frame.Position+FRotator(Frame.Support.Pitch,Frame.Yaw,0.).RotateVector(Local);
        };
        const auto Test=Scene.Sweep(Center(Prev),Center(S),Radius);
        if (Test.Body!=INDEX_NONE && (Hit.Body==INDEX_NONE || Test.Time<Hit.Time))
        {
            Hit=Test;
            Part=FName(Label);
        }
    };
    if (S.SnowRig())
    {
        const double Half=SnowContact::HalfLength(S.Rig);
        Probe(TEXT("nose"),{Half-9.,0.,9.},9.);
        Probe(TEXT("tail"),{9.-Half,0.,9.},9.);
    }
    else
    {
        Probe(TEXT("front"),{BikeContact::HalfBase,0.,BikeContact::Radius},BikeContact::Radius);
        Probe(TEXT("rear"),{-BikeContact::HalfBase,0.,BikeContact::Radius},BikeContact::Radius);
        Probe(TEXT("bar"),{48.,32.,96.},7.);
        Probe(TEXT("bar"),{48.,-32.,96.},7.);
    }
    Probe(TEXT("frame"),{0.,0.,48.},24.);
    Probe(TEXT("torso"),{0.,0.,104.},27.);
    Probe(TEXT("head"),{0.,0.,150.},19.);

    const FVector Travel=S.Position-Prev.Position;
    if (Hit.Body!=INDEX_NONE)
    {
        S.Position=Prev.Position+Travel*Hit.Time+Hit.Normal*.05;
        if (S.SnowRig()) SnowContact::Ground(S);
        else S.Support=BikeContact::Ground(S.Position,S.Yaw,S.Lean,S.Pitch);
        if (S.bGrounded) S.Position.Z=S.Support.Height;
    }
    int32 Body=INDEX_NONE;
    const FVector Lift(0.,0.,15.);
    const double Loss=ResistanceQuery.Integrate(Scene,Prev.Position+Lift,S.Position+Lift,Body);
    if (Loss>0.)
    {
        S.Speed*=FMath::Exp(-Loss);
        S.WorldHit={Body,StepIndex,FName(TEXT("volume")),S.Position,FVector::ZeroVector,Loss};
    }
    if (Hit.Body!=INDEX_NONE)
    {
        const auto& M=Scene.Materials[Scene.Bodies[Hit.Body].Material];
        const double Speed=FMath::Max(0.,-(Travel|Hit.Normal)/Step);
        S.WorldHit={Hit.Body,StepIndex,Part,Hit.Point,Hit.Normal,Speed};
        if (S.SnowRig())
        {
            if (Speed*M.Hardness>=ContactTuning.ObstacleFallSpeed)
            {
                S.CrashStep=StepIndex;
                S.SnowRecovery=1.35;
                FinishMove(false);
            }
            S.Speed=0.;
            S.VerticalSpeed=0.;
        }
        else
        {
            if (Hit.Normal.Z<-.5) S.VerticalSpeed=FMath::Min(0.,S.VerticalSpeed);
            ImpactResponse(Hit.Normal,Speed,true,M.Hardness,TEXT("object"),Hit.Body);
        }
    }
    else if (Body==INDEX_NONE && S.bGrounded)
    {
        const auto Surface=RideSurface::Support(S.Position,10.,&Body);
        if (Body!=INDEX_NONE && FMath::Abs(S.Position.Z-Surface.Height)<15.)
            S.WorldHit={Body,StepIndex,FName(TEXT("support")),S.Position,FVector(-Surface.Gradient,1.).GetSafeNormal(),0.};
    }
}
