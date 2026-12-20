#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideSnapshot.h"
#include "Algo/Reverse.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Hash/Blake3.h"
#include "HAL/FileManager.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "Snapshot/ride_snapshot.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace
{
    using E=ERideAction;
    struct FRun
    {
        FRideClock Clock{FBikeSimulation::Step};
        FRideSnapshot Snapshot;
        TArray<FBikeSimulation> Storage;
        TArray<FBikeSimulation*> Bikes;
        TArray<FRideCapsule> Posts;
        TArray<FRideInteraction> Events;
        FString Kind,Name;
        uint64 Point=0,End=0;
        const FRideTuning Tuning{};

        bool Begin(const FString& Scenario,int32 Count,bool Resume)
        {
            Clock.Start(0.);
            Kind=Scenario;
            Name=Kind+FString::FromInt(Count);
            Point=Kind==TEXT("contact") ? 1 : Kind==TEXT("air") ? 10 : Kind==TEXT("rewind") ? 64 :
                  Kind==TEXT("wrapped") ? 975 : Kind==TEXT("wait") ? 9 : Count==1 ? 2 : 32;
            End=Point+(Kind==TEXT("wrapped") ? 510 : 156);
            if (Kind==TEXT("contact") && Count==1)
                Posts.Add({FVector(106,0,0),FVector(106,0,340),15.,true});
            Storage.SetNum(Count);
            for (int32 I=0;I<Count;++I)
            {
                auto& Bike=Storage[I];
                Bike.SetIdentity({uint64(703+13*I),uint64(3007+19*I),uint32(I+1),5});
                Bike.CaptureInput=true;
                const double Gap=Kind==TEXT("contact") ? 55. : Kind==TEXT("toss") ? 360. : 300.;
                Bike.Start(0.,FVector(0.,(I-.5*(Count-1))*Gap,0.));
                if (!Posts.IsEmpty() || Kind==TEXT("air")) Bike.ApplyStart(ERideRig::Bike,{},0.,300.,0.);
                Bikes.Add(&Bike);
                if (Resume) continue;
                if (Kind==TEXT("air"))
                {
                    Bike.Enqueue({.001,E::Jump,1,.001});
                    Bike.Enqueue({.08,E::Jump,0,.08});
                }
                if (Kind==TEXT("toss") && !I) Bike.Enqueue({.01,E::Toss,1,.01});
                if (Kind==TEXT("rewind") || Kind==TEXT("wrapped"))
                {
                    Bike.Enqueue({.01,E::Pedal,1,.01});
                    if (!I)
                    {
                        const double Start=Kind==TEXT("wrapped") ? 976. : 61.;
                        const double Stop=Kind==TEXT("wrapped") ? 1460. : 78.;
                        Bike.Enqueue({(Start-.5)/120.,E::Rewind,1});
                        Bike.Enqueue({(Stop-.5)/120.,E::Rewind,0});
                    }
                }
                if (Kind==TEXT("wait"))
                {
                    // G16 consumption fences, including a late event and a same-time pair.
                    FBikeSimulation::FInputCursor Cursor;
                    Cursor.Replay=true;
                    Cursor.NextSequence=6;
                    Cursor.Pending={{.01,E::Pedal,1,.01,1,2},{.06,E::Jump,1,.06,3,8},
                                    {.03,E::Steer,.5f,.03,2,10},{.12,E::Jump,0,.12,4,15},{.12,E::Pedal,0,.12,5,15}};
                    Bike.RestoreInput(MoveTemp(Cursor));
                }
                else
                {
                    // Arrival order differs from logical order. Include two same-time edges.
                    Bike.Enqueue({(Point+67.)/120.,E::Brake,0});
                    Bike.Enqueue({(Point+49.)/120.,E::Brake,1});
                    Bike.Enqueue({(Point+49.)/120.,E::Pedal,0});
                }
            }
            if (Resume) Algo::Reverse(Bikes);
            return Snapshot.Bind(7001,7101,Name);
        }

        void Advance(bool Partial=false)
        {
            const double Time=Clock.AdvanceStep();
            for (auto* Bike : Bikes)
            {
                Bike->ConsumedInputs.Reset();
                Bike->AdvanceTo(Time,Tuning);
            }
            Events.Reset();
            if (!Partial) FBikeInteractions::Resolve(Bikes,Posts,&Events);
        }

        bool AtBoundary() const
        {
            const auto& B=Storage[0];
            const auto& S=B.GetState();
            if (Kind==TEXT("air")) return !S.bGrounded && S.TakeoffStep==Point;
            if (Kind==TEXT("toss")) return Storage.Num()==1 ? S.Toss.Phase==ETossPhase::OutOfRange :
                S.Toss.Phase==ETossPhase::Flying && S.Toss.ReleaseStep==Point;
            if (Kind==TEXT("contact")) return Storage.Num()==1 ? S.Impact.Step==Point : S.ContactStep==Point;
            if (Kind==TEXT("rewind")) return B.IsRewinding() && (Storage.Num()==1 || !Storage[1].IsRewinding());
            if (Kind==TEXT("wrapped")) return B.RewindSecondsLeft()==8.;
            return Clock.PlaybackRate()==0. && B.InputCursor().Pending.Num()==3;
        }
    };

    bool RejectCorruption(FAutomationTestBase& Test,FRun& R,const TArray<uint8>& Good)
    {
        // Install a different committed live state so a partial write to even
        // the first participant is observable when the last one fails.
        R.Advance();
        TArray<uint8> Before;
        if (!R.Snapshot.Capture(R.Bikes,R.Clock,Before)) return false;
        for (const FString Kind : {TEXT("truncate"),TEXT("version"),TEXT("build"),TEXT("content"),TEXT("session"),
                TEXT("checksum"),TEXT("duplicate"),TEXT("order"),TEXT("consumed"),TEXT("generation"),
                TEXT("sequence"),TEXT("history"),TEXT("invalid part")})
        {
            ridge::snapshot::Snapshot M;
            if (!M.ParseFromArray(Good.GetData(),Good.Num())) return false;
            auto& F=*M.mutable_frame();
            auto& P=*F.mutable_riders(F.riders_size()-1);
            if (Kind==TEXT("version")) F.set_version(99);
            if (Kind==TEXT("build")) F.set_build("other");
            if (Kind==TEXT("content")) F.set_content("changed");
            if (Kind==TEXT("session")) F.set_session(1);
            if (Kind==TEXT("generation")) P.set_generation(42);
            if (Kind==TEXT("sequence")) P.set_next_sequence(3);
            if (Kind==TEXT("duplicate")) P.mutable_pending(2)->set_sequence(P.pending(0).sequence());
            if (Kind==TEXT("order")) P.mutable_pending()->SwapElements(1,2);
            if (Kind==TEXT("consumed")) P.mutable_pending(0)->set_consumed_step(F.step());
            if (Kind==TEXT("history")) P.mutable_history(0)->set_step(F.step());
            if (Kind==TEXT("invalid part")) P.mutable_state()->mutable_motion()->mutable_contact()->mutable_body()->set_part(91);
            const auto Inner=F.SerializeAsString();
            M.set_blake3(TCHAR_TO_UTF8(*LexToString(FBlake3::HashBuffer(Inner.data(),Inner.size()))));
            if (Kind==TEXT("checksum")) M.set_blake3("0");
            const auto Data=M.SerializeAsString();
            TConstArrayView<uint8> View(reinterpret_cast<const uint8*>(Data.data()),int32(Data.size())-int32(Kind==TEXT("truncate")));
            const double Anchor=R.Clock.InputTime(5.);
            if (R.Snapshot.Restore(R.Bikes,R.Clock,35.,View) || R.Snapshot.Error.IsEmpty()) return false;
            Test.AddInfo(TEXT("SnapshotReject ")+Kind+TEXT(" ")+R.Snapshot.Error);
            TArray<uint8> After;
            if (R.Clock.InputTime(5.)!=Anchor || !R.Snapshot.Capture(R.Bikes,R.Clock,After) || Before!=After) return false;
        }
        return true;
    }

    bool RunSnapshots(FAutomationTestBase& Test,bool Resume)
    {
        const FString Root=FPaths::ProjectSavedDir()/TEXT("Reports/Tests/Snapshot");
        if (!IFileManager::Get().MakeDirectory(*Root,true)) return false;
        FString Costs=Resume ? TEXT("case,step,restore_us\n") : TEXT("case,seats,step,end,bytes,capture_us\n");
        FString Samples=TEXT("case,step,state,events,contacts\n");
        for (const FString Kind : {TEXT("air"),TEXT("contact"),TEXT("toss"),TEXT("rewind"),TEXT("wrapped"),TEXT("wait")})
        for (int32 Count : {1,2,16})
        {
            if ((Kind==TEXT("wrapped") && Count!=1) || (Kind==TEXT("wait") && Count!=2)) continue;
            FRun R;
            if (!R.Begin(Kind,Count,Resume)) { Test.AddError(TEXT("Bind ")+R.Snapshot.Error); return false; }
            auto& Clock=R.Clock;
            auto& Snapshot=R.Snapshot;
            const FString File=Root/(R.Name+TEXT(".pb"));
            TArray<uint8> Bytes;
            if (!Resume)
            {
                R.Advance(true);
                if (!Test.TestFalse(TEXT("Refuse intermediate state"),Snapshot.Capture(R.Bikes,Clock,Bytes))) return false;
                FBikeInteractions::Resolve(R.Bikes,R.Posts,&R.Events);
                while (Clock.StepIndex()<R.Point) R.Advance();
                if (Kind==TEXT("wait")) Clock.TogglePause(R.Point*FBikeSimulation::Step);
                const double Start=FPlatformTime::Seconds();
                if (!Snapshot.Capture(R.Bikes,Clock,Bytes))
                {
                    Test.AddError(R.Name+TEXT(" capture ")+Snapshot.Error);
                    return false;
                }
                const double Us=1.e6*(FPlatformTime::Seconds()-Start);
                Costs+=FString::Printf(TEXT("%s,%d,%llu,%llu,%d,%.3f\n"),*R.Name,Count,R.Point,R.End,Bytes.Num(),Us);
                if (!FFileHelper::SaveArrayToFile(Bytes,*File)) return false;
            }
            else
            {
                if (!FFileHelper::LoadFileToArray(Bytes,*File)) return false;
                if (Kind==TEXT("wait"))
                {
                    R.Advance();
                    if (!Test.TestTrue(TEXT("Atomic refusal with live participants"),RejectCorruption(Test,R,Bytes))) return false;
                }
                const double Start=FPlatformTime::Seconds();
                if (!Snapshot.Restore(R.Bikes,Clock,742.,Bytes))
                {
                    Test.AddError(R.Name+TEXT(" restore ")+Snapshot.Error);
                    return false;
                }
                const double Us=1.e6*(FPlatformTime::Seconds()-Start);
                Costs+=FString::Printf(TEXT("%s,%llu,%.3f\n"),*R.Name,Clock.StepIndex(),Us);
                TArray<uint8> Again;
                if (!Test.TestTrue(TEXT("Round trip includes every seat, cursor and surviving history"),
                    Clock.InputTime(742.)==R.Point*FBikeSimulation::Step &&
                    Snapshot.Capture(R.Bikes,Clock,Again) && Again==Bytes)) return false;
            }
            if (!Test.TestTrue(*R.Name,Clock.StepIndex()==R.Point && R.AtBoundary()))
            {
                const auto& S=R.Storage[0].GetState();
                Test.AddError(FString::Printf(TEXT("step=%llu pos=%s speed=%.3f launch=%llu contact=%llu impact=%llu toss=%d"),
                    Clock.StepIndex(),*S.Position.ToString(),S.Speed,S.TakeoffStep,S.ContactStep,S.Impact.Step,int32(S.Toss.Phase)));
                return false;
            }
            if (Kind==TEXT("wait"))
            {
                const double Now=Resume ? 820. : 54.;
                if (!Test.TestTrue(TEXT("No wait debt"),Clock.BeginFrame(Now)==R.Point)) return false;
                Clock.TogglePause(Now);
                if (!Test.TestTrue(TEXT("One complete step after resume"),Clock.BeginFrame(Now+.009)==R.Point+1)) return false;
            }
            else
            {
                // New live input must follow the restored cursor, including an
                // event arriving after its logical time.
                for (auto* Bike : R.Bikes)
                    Bike->Enqueue({.001,E::Steer,0.f,(R.Point+.5)/120.});
            }
            int32 Delivered=0;
            while (Clock.StepIndex()<R.End)
            {
                R.Advance();
                FString S,Events,C;
                if (!Snapshot.Sample(R.Bikes,S,Events,C,R.Events))
                {
                    Test.AddError(R.Name+TEXT(" sample ")+Snapshot.Error);
                    return false;
                }
                for (auto* Bike : R.Bikes) Delivered+=Bike->ConsumedInputs.Num();
                Samples+=FString::Printf(TEXT("%s,%llu,%s,%s,%s\n"),*R.Name,Clock.StepIndex(),*S,*Events,*C);
            }
            const int32 Extra=Kind==TEXT("wrapped") ? 2 : Kind==TEXT("rewind") ? 1 : 0;
            if (!Test.TestTrue(TEXT("Consume suffix once"),Delivered==Count*(Kind==TEXT("wait") ? 3 : 4)+Extra)) return false;
            if (Kind==TEXT("toss") && Count>1 && !Test.TestTrue(TEXT("Restored projectile reached recipient"),
                R.Storage[1].GetState().Hits==1)) return false;
            Test.AddInfo(TEXT("SnapshotCase ")+R.Name);
        }
        const auto UTF8=FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM;
        return FFileHelper::SaveStringToFile(Samples,*(Root/(Resume ? TEXT("replay.csv") : TEXT("reference.csv"))),UTF8) &&
               FFileHelper::SaveStringToFile(Costs,*(Root/(Resume ? TEXT("restore.csv") : TEXT("capture.csv"))),UTF8);
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSnapshotCaptureTest,"RidgeSnapshot.Capture",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSnapshotCaptureTest::RunTest(const FString&) { return RunSnapshots(*this,false); }

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSnapshotRestoreTest,"RidgeSnapshot.Restore",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FSnapshotRestoreTest::RunTest(const FString&) { return RunSnapshots(*this,true); }
#endif
