#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Debug/RideBaseline.h"
#include "World/Terrain/WorldDefinition.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Simulation/Common/RideUnits.h"

// Keep both retained P4 and P5 clocks alongside the live replay precision checks.
// Zero is the relative clock. Positive epochs retain the historical rounding controls.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FContactClockTest,"RidgeRide.Optimization.Clock",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FContactClockTest::RunTest(const FString&)
{
    constexpr double Step=FBikeSimulation::Step;
    const FRideTuning Tuning;
    const bool Empty=FRideWorld::Get().Contacts.Bodies.IsEmpty();
    const bool Calibrated=RideBaseline::PrepareCounters();
    // Preserve every old absolute-clock control alongside the new ride-local origin.
    for (int32 Origin : {0,256,512,1024,2048,4096,8192,16384,32768,90000,140000,262144,524288})
    for (int32 Seats : {1,2})
    {
        FString Rows=TEXT("step,seat,index,x_cm,y_cm,z_cm,speed_cm_s,vz_cm_s,yaw_deg,grounded\n");
        FString Contacts=TEXT("step,seat,consumed,support,candidates,triangles,resets,invalidations,hits,updates,hook,malloc,realloc,free,height,front_x,front_y,front_z,rear_x,rear_y,rear_z,front_gap,rear_gap,body,part,hit_step,hit_x,hit_y,hit_z,nx,ny,nz,magnitude\n");
        TArray<FBikeSimulation> Riders;
        Riders.SetNum(Seats);
        TArray<FBikeSimulation*> Bikes;
        for (int32 Seat=0;Seat<Seats;++Seat)
        {
            auto& Sim=Riders[Seat];
            Bikes.Add(&Sim);
            Sim.Start(Origin,FVector::ZeroVector);
            Sim.SetIdentity({101u + Seat, 201u + Seat, 1u + Seat, 1});
            Sim.ApplyStart(ERideRig::Bike,FVector::ZeroVector,0.,RideUnits::FromKmh(55.),Seats==2?(Seat?190.:-190.):0.);
            Sim.Enqueue({Origin+.5*Step,ERideAction::Pedal,1});
            Sim.Enqueue({Origin+259.5*Step,ERideAction::Jump,1});
            Sim.Enqueue({Origin+299.5*Step,ERideAction::Jump,0});
            Sim.Enqueue({Origin+399.5*Step,ERideAction::Pedal,0});
            Sim.ReplayInput=true;
            Sim.CaptureInput=true;
            Sim.ConsumedInputs.Reserve(4);
        }
        for (int32 I=1;I<=480;++I)
        {
            RideBaseline::FQueries Queries[2];
            RideSurface::FCursorAudit Audit[2];
            for (int32 Seat=0;Seat<Seats;++Seat)
            {
                TGuardValue<RideBaseline::FQueries*> Count(RideBaseline::Current,&Queries[Seat]);
                TGuardValue<RideSurface::FCursorAudit*> Track(RideSurface::CursorAudit,&Audit[Seat]);
                Riders[Seat].AdvanceTo(Origin+(I+.25)*Step,Tuning);
            }
            FBikeInteractions::Resolve(Bikes);
            for (int32 Seat=0;Seat<Seats;++Seat)
            {
                const auto& S=Riders[Seat].GetState();
                const auto& Q=Queries[Seat];
                const auto& A=Audit[Seat];
                const auto& R=S.Support;
                const auto& H=S.WorldHit;
                const int32 Consumed=Riders[Seat].ConsumedInputs.Num();
                // A cursor miss replaces exactly one candidate view, even for an empty tile.
                const bool Valid=Empty ? Q.CacheHits==0 && Q.CacheMisses==0 && A.Invalidations==0 :
                    Q.CacheHits+Q.CacheMisses==Q.Support && (Q.Support==0 || Q.CacheMisses>0);
                if (!Valid || A.Resets!=1 || Riders[Seat].GetStepIndex()!=uint64(I)
                    || Consumed!=1+(I>=260)+(I>=300)+(I>=400)
                    || (Calibrated && I>120 && (Q.Malloc || Q.Realloc)))
                {
                    AddError(FString::Printf(TEXT("Clock %d seats %d P%d step %d inputs %d resets %d invalid %d support %d hits %d updates %d alloc %d"),
                        Origin,Seats,Seat+1,I,Consumed,A.Resets,A.Invalidations,Q.Support,Q.CacheHits,Q.CacheMisses,Q.Malloc+Q.Realloc));
                    return false;
                }
                Contacts+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%s,%llu,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n"),
                    I,Seat+1,Consumed,Q.Support,Q.Candidates,Q.Triangles,A.Resets,A.Invalidations,Q.CacheHits,Q.CacheMisses,
                    int32(Calibrated),Q.Malloc,Q.Realloc,Q.Free,R.Height,R.Front.X,R.Front.Y,R.Front.Z,R.Rear.X,R.Rear.Y,R.Rear.Z,
                    R.FrontGap,R.RearGap,H.Body,*H.Part.ToString(),H.Step,H.Point.X,H.Point.Y,H.Point.Z,H.Normal.X,H.Normal.Y,H.Normal.Z,H.Magnitude);
                Rows+=FString::Printf(TEXT("%d,%d,%llu,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d\n"),
                    I,Seat+1,Riders[Seat].GetStepIndex(),S.Position.X,S.Position.Y,S.Position.Z,S.Speed,
                    S.VerticalSpeed,S.TravelYaw,int32(S.bGrounded));
            }
        }
        const FString ContactName=FString::Printf(TEXT("contact-%d-%d.csv"),Origin,Seats);
        TestTrue(TEXT("Saved contact trace"),FFileHelper::SaveStringToFile(Contacts,*(RidgeTestOutput::Directory()/ContactName),
                 FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM));
        const FString Name=FString::Printf(TEXT("clock-%d-%d.csv"),Origin,Seats);
        TestTrue(TEXT("Saved exact clock trace"),FFileHelper::SaveStringToFile(Rows,*(RidgeTestOutput::Directory()/Name),
                 FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM));
    }
    // Spawn and pair separation also probe the ground outside AdvanceTo. Force
    // overlapping riders on the same tile, then retry with the same simulations.
    TArray<FBikeSimulation> Pair;
    Pair.SetNum(2);
    TArray<FBikeSimulation*> Bikes{&Pair[0],&Pair[1]};
    Pair[0].SetIdentity({101, 201, 1, 1});
    Pair[1].SetIdentity({102, 202, 2, 1});
    FVector Resolved[2];
    for (int32 Attempt=0;Attempt<2;++Attempt)
    {
        for (auto& Sim : Pair)
        {
            RideSurface::FCursorAudit Spawn;
            TGuardValue<RideSurface::FCursorAudit*> Track(RideSurface::CursorAudit,&Spawn);
            Sim.Start(90000.,FVector::ZeroVector);
            Sim.ApplyStart(ERideRig::Bike,FVector::ZeroVector,0.,0.,0.);
            TestEqual(TEXT("Start and placement each reset the cursor"),Spawn.Resets,2);
        }
        RideSurface::FCursorAudit Separation;
        {
            TGuardValue<RideSurface::FCursorAudit*> Track(RideSurface::CursorAudit,&Separation);
            FBikeInteractions::Resolve(Bikes);
        }
        TestTrue(TEXT("Each correction starts a fresh query"),Separation.Resets>=2 &&
            Separation.Invalidations==(Empty ? 0 : Separation.Resets));
        TestTrue(TEXT("Overlapping seats separated"),Pair[0].GetState().Position!=Pair[1].GetState().Position);
        for (int32 Seat=0;Seat<2;++Seat)
        {
            if (!Attempt) Resolved[Seat]=Pair[Seat].GetState().Position;
            else TestTrue(TEXT("Same contact after retry"),Resolved[Seat]==Pair[Seat].GetState().Position);
        }
    }
    return true;
}
#endif
