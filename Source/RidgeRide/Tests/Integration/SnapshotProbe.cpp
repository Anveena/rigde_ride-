#include "SnapshotProbe.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Debug/RideTraceIdentity.h"
#include "Launch/RidgeLaunch.h"
#include "Framework/RideClock.h"
#include "Framework/RideSnapshot.h"
#include "Framework/WorldTravel.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Simulation/Bike/BikeSimulation.h"

DEFINE_LOG_CATEGORY_STATIC(LogRideSnapshotProbe, Warning, All);

namespace
{
    struct FSnapshotDiagnostic
    {
        FRideSnapshot Snapshot;
        FString Dependencies;
        uint64 Epoch=0;
        FString Folder = FPaths::ProjectSavedDir() / TEXT("Reports/Tests/Snapshot");
        double Origin = 0.;
        bool Interrupted = false;
        TArray<FRideInteraction> Interactions;

        bool Write(const TCHAR* Name, const FString& Data, bool Append = false) const
        {
            return FFileHelper::SaveStringToFile(Data, *(Folder / Name), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
                &IFileManager::Get(), Append ? FILEWRITE_Append : 0);
        }

        bool Begin(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock, uint64 StartCycles)
        {
            if ((Bikes.Num() != 1 && Bikes.Num() != 2) || !IFileManager::Get().MakeDirectory(*Folder, true)) return false;
            Origin = FPlatformTime::ToSeconds64(StartCycles);
            Interrupted = FParse::Param(FCommandLine::Get(), TEXT("forcelogflush"));
            Epoch=FRideTravel::WorldId();
            Dependencies=FRidgeLaunch::Get().ReplaySession;
            FString Starts = TEXT("seat,origin\n");
            for (int32 Seat = 0; Seat < Bikes.Num(); ++Seat)
            {
                const auto Identity = FRideTraceIdentity::Get(*Bikes[Seat]);
                if (!Identity.Valid() || !Bikes[Seat]->ReplayInput) return false;
                Dependencies += Identity.Build + Identity.Content + Identity.Initial;
                Starts += FString::Printf(TEXT("%d,%.17g\n"), Seat+1, Origin);
            }
            // Fixed IDs for the same interrupted diagnostic session in each launch.
            if (!Snapshot.Bind(17001, 17002, Dependencies)) return false;
            const FString Resume = FPaths::ProjectSavedDir() / TEXT("Temp/resume.pb");
            if (IFileManager::Get().FileExists(*Resume))
            {
                TArray<uint8> Data;
                if (Interrupted || !FFileHelper::LoadFileToArray(Data, *Resume) ||
                    !Snapshot.Restore(Bikes, Clock, 0., Data)) return false;
                Clock.Block(0.,true);
                const double Now=FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-StartCycles);
                Clock.Resume(Now);
                const uint64 Debt=Clock.BeginFrame(Now);
                UE_LOG(LogRideSnapshotProbe,Display,TEXT("SnapshotResume step=%llu wall=%.9f target=%llu"),Clock.StepIndex(),Now,Debt);
                if (Debt>Clock.StepIndex()) return false;
            }
            UE_LOG(LogRideSnapshotProbe, Display, TEXT("RidgeSnapshotStart step=%llu"), Clock.StepIndex());
            return Write(TEXT("start.csv"), Starts)
                && Write(TEXT("input.csv"), TEXT("frame,time,seat,step,event,action,value,sequence\n"))
                && Write(TEXT("safe.csv"), TEXT("frame,time,seat,step,x,y,z\n"))
                && Write(TEXT("steps.csv"), TEXT("step,state,events,contacts\n"));
        }

        bool Record(TArrayView<FBikeSimulation*> Bikes, const FRideClock& Clock)
        {
            const auto Index = Clock.StepIndex();
            const auto Time = FPlatformTime::ToSeconds64(FPlatformTime::Cycles64());
            FString State, Events, Contacts;
            if (!Snapshot.Sample(Bikes, State, Events, Contacts, Interactions) ||
                !Write(TEXT("steps.csv"), FString::Printf(TEXT("%llu,%s,%s,%s\n"), Index, *State, *Events, *Contacts), true))
                return false;
            FString Positions;
            for (int32 Seat = 0; Seat < Bikes.Num(); ++Seat)
            {
                const auto& Sim = *Bikes[Seat];
                if (Sim.GetStepIndex() != Index) return false;
                for (const auto& E : Sim.ConsumedInputs)
                {
                    if (!Write(TEXT("input.csv"), FString::Printf(TEXT("%llu,%.17g,%d,%llu,%.17g,%d,%.9g,%llu\n"),
                        GFrameCounter, Time, Seat+1, Index, Origin + (E.Capture >= 0. ? E.Capture : E.Time),
                        int32(E.Action), double(E.Value), E.Sequence), true)) return false;
                }
                if (Index % 60 == 0)
                {
                    const auto& P = Sim.GetState().Position;
                    Positions += FString::Printf(TEXT("%llu,%.17g,%d,%llu,%.17g,%.17g,%.17g\n"),
                        GFrameCounter, Time, Seat+1, Index, P.X, P.Y, P.Z);
                }
            }
            if (Index % 60 != 0) return true;
            if (!Write(TEXT("safe.csv"), Positions, true)) return false;
            if (!Interrupted) return true;

            // Only the final rename publishes a checkpoint. The previous one survives a torn write.
            const FString Path = Folder / FString::Printf(TEXT("safe-%llu.pb"), Index);
            const FString Pending = Path + TEXT(".tmp");
            TArray<uint8> Data;
            return Snapshot.Capture(Bikes, Clock, Data) && FFileHelper::SaveArrayToFile(Data, *Pending)
                && IFileManager::Get().Move(*Path, *Pending, false);
        }
    };

    TUniquePtr<FSnapshotDiagnostic> Diagnostic;

    void StopSnapshotProbe()
    {
        UE_LOG(LogRideSnapshotProbe, Error, TEXT("Snapshot diagnostic failed %s"), *Diagnostic->Snapshot.Error);
        Diagnostic.Reset();
        FPlatformMisc::RequestExitWithStatus(false, 5);
    }
}

void FSnapshotProbe::Prime(TArray<FVector>& Positions,TArray<FVector>& Velocities)
{
    if (!UE_LOG_ACTIVE(LogRideSnapshotProbe,Verbose) ||
        !IFileManager::Get().FileExists(*(FPaths::ProjectSavedDir()/TEXT("Temp/SnapshotProbe.enable")))) return;
    const FString Path=FPaths::ProjectSavedDir()/TEXT("Temp/resume.pb");
    const int64 Size=IFileManager::Get().FileSize(*Path);
    if (Size<=0 || Size>128*1024*1024) return;
    TArray<uint8> Data;
    const int32 Start=Positions.Num();
    if (FFileHelper::LoadFileToArray(Data,*Path) && FRideSnapshot::ResumeAreas(Data,Positions,Velocities))
        UE_LOG(LogRideSnapshotProbe,Display,TEXT("SnapshotPrime areas=%d"),Positions.Num()-Start);
}

void FSnapshotProbe::Start(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock, uint64 StartCycles)
{
    Diagnostic.Reset();
    if (!UE_LOG_ACTIVE(LogRideSnapshotProbe, Verbose) ||
        !IFileManager::Get().FileExists(*(FPaths::ProjectSavedDir() / TEXT("Temp/SnapshotProbe.enable")))) return;
    Diagnostic = MakeUnique<FSnapshotDiagnostic>();
    if (!Diagnostic->Begin(Bikes, Clock, StartCycles)) StopSnapshotProbe();
}

void FSnapshotProbe::RegionPublished()
{
    // Rebuild local slot tables between steps. Never carry them across travel
    // or reuse an old digest for a different set of resident contact facts.
    if (!Diagnostic) return;
    if (Diagnostic->Epoch!=FRideTravel::WorldId())
    {
        Diagnostic->Snapshot.Error=TEXT("expired diagnostic world");
        StopSnapshotProbe();
        return;
    }
    if (!Diagnostic->Snapshot.Bind(17001,17002,Diagnostic->Dependencies)) StopSnapshotProbe();
}

TArray<FRideInteraction>* FSnapshotProbe::BeginStep()
{
    if (!Diagnostic) return nullptr;
    Diagnostic->Interactions.Reset();
    return &Diagnostic->Interactions;
}

void FSnapshotProbe::Step(TArrayView<FBikeSimulation*> Bikes, FRideClock& Clock)
{
    if (!Diagnostic) return;
    if (!Diagnostic->Record(Bikes, Clock)) StopSnapshotProbe();
    // 20 s interrupted process cannot reach 25 s. Keep a deterministic suffix for both controls.
    else if (!Diagnostic->Interrupted && Clock.StepIndex() == 3000)
    {
        Diagnostic.Reset();
        FPlatformMisc::RequestExit(false);
    }
}
#endif
