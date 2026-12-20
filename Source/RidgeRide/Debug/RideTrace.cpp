#include "RideTrace.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Common/RideUnits.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Launch/RidgeLaunch.h"
#include "World/Terrain/RideSurface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/Integration/RideInputFixture.h"
#endif
#include "HAL/FileManager.h"

namespace
{
    const TCHAR* ActionName(ERideAction Action)
    {
        static constexpr const TCHAR* Names[]={
            TEXT("Steer"),TEXT("Left"),TEXT("Right"),TEXT("Weight"),TEXT("Forward"),TEXT("Back"),TEXT("Pedal"),TEXT("Brake"),
            TEXT("Sprint"),TEXT("Tuck"),TEXT("PadBottom"),TEXT("PadTop"),TEXT("PadLeft"),TEXT("PadRight"),TEXT("Jump"),
            TEXT("Drift"),TEXT("PadJump"),TEXT("PadThrow"),TEXT("PadBrake"),TEXT("PadPedal"),TEXT("LB"),TEXT("LT"),TEXT("RB"),
            TEXT("RT"),TEXT("Y"),TEXT("X"),TEXT("AttackLeft"),TEXT("AttackRight"),TEXT("Toss"),TEXT("Reset"),TEXT("Clear"),
            TEXT("PreviewFall"),TEXT("PreviewHelmet"),TEXT("NextRig"),TEXT("SwitchStance"),TEXT("NextStation"),TEXT("Rewind"),TEXT("Suspend")
        };
        static_assert(UE_ARRAY_COUNT(Names)==int32(ERideAction::Suspend)+1);
        return Names[int32(Action)];
    }

    const TCHAR* ObjectName(int32 Index)
    {
        constexpr const TCHAR* Kinds[]={TEXT("solid"),TEXT("tape"),TEXT("crate"),TEXT("rock"),TEXT("boulder"),
            TEXT("log"),TEXT("stump"),TEXT("roots"),TEXT("root"),TEXT("ice"),TEXT("ice fin"),TEXT("fence")};
        if (Index==-2) return TEXT("tape");
        const auto Objects=RideSurface::Objects();
        if (!Objects.IsValidIndex(Index)) return TEXT("solid");
        const int32 Kind=int32(Objects[Index].Kind);
        return Kind>=0 && Kind<int32(UE_ARRAY_COUNT(Kinds)) ? Kinds[Kind] : Kinds[0];
    }

    bool LoadLegacy(FBikeSimulation& Sim, const FString& Path)
    {
        TArray<FString> Lines;
        if (IFileManager::Get().FileSize(*Path)>32*1024*1024 || !FFileHelper::LoadFileToStringArray(Lines,*Path) ||
            Lines.IsEmpty() || Lines[0]!=TEXT("step,action,value")) return false;
        uint64 Previous=0;
        for (int32 I=1; I<Lines.Num(); ++I)
        {
            TArray<FString> Fields;
            Lines[I].ParseIntoArray(Fields,TEXT(","),false);
            int32 Action=0;
            uint64 Step=0;
            float Value=0.f;
            if (Fields.Num()!=3 || !Fields[0].IsNumeric() || !Fields[1].IsNumeric() ||
                !LexTryParseString(Step,*Fields[0]) || !Step || Step<Previous || Step>100000000 ||
                !LexTryParseString(Action,*Fields[1]) || Action<0 || Action>int32(ERideAction::Rewind) ||
                !LexTryParseString(Value,*Fields[2]) || !FMath::IsFinite(Value)) return false;
            // Old CSV has only a step. Preserve its convention without inventing a capture timestamp.
            Sim.Enqueue({(Step-.5)*FBikeSimulation::Step,ERideAction(Action),Value,-1.});
            Previous=Step;
        }
        Sim.ReplayInput=true;
        UE_LOG(LogTemp,Display,TEXT("RidgeReplay %d events legacy step-only from %s"),Lines.Num()-1,*Path);
        return true;
    }
}

bool FRideTrace::Fail(const TCHAR* Reason)
{
    Failed=true;
    UE_LOG(LogTemp,Error,TEXT("%s P%d %s"),Reason,Seat,*Folder);
    FPlatformMisc::RequestExitWithStatus(false,5);
    return false;
}

bool FRideTrace::Start(FBikeSimulation& Sim, int32 LocalSeat, uint64 StartCycles, const FString& Session)
{
    *this=FRideTrace{};
    WallStart=StartCycles;
    Seat=LocalSeat;
    const auto& C=FRidgeLaunch::Get();
    ActiveSpawn=C.Spawn;
    Frames.Reserve(600);
    Folder=FPaths::ProjectSavedDir()/TEXT("Reports/Tests/Ride")/
        FString::Printf(TEXT("%s-P%d-%s"),*C.Scene,Seat,*FGuid::NewGuid().ToString(EGuidFormats::Digits));
    Sim.CaptureInput=true;
    Sim.ConsumedInputs.Reserve(64);
#if WITH_DEV_AUTOMATION_TESTS
    Audit=FRideInputFixture::Enabled();
    if (Audit)
    {
        Consumed=TEXT("step,sequence,capture,time,action,value,held,commit\n");
        Detail=TEXT("step,takeoff,landing,grounded,vz,x,y,z,charge,body,hit,part,contact,impact,crash,phase,speed,yaw,front,rear,height,nx,ny,nz,magnitude,energy,stability,chord,score\n");
    }
#endif
    if (C.Record)
    {
        const FString Path=Folder/TEXT("inputs.pb");
        if (!IFileManager::Get().MakeDirectory(*Folder,true) || !Stream.Open(Path,Seat,Session,Sim))
            return Fail(TEXT("Cannot open input recording"));
        UE_LOG(LogTemp,Display,TEXT("RidgeRecord P%d %s"),Seat,*Path);
    }
    if (!C.Replay.IsEmpty())
    {
        const FString Path=C.Replay.Replace(TEXT("{seat}"),*FString::FromInt(Seat));
        if (Path.EndsWith(TEXT(".csv")))
        {
            if (!LoadLegacy(Sim,Path)) return Fail(TEXT("Invalid replay CSV"));
        }
        else
        {
            if (!FRideInputStream::Load(Path,Seat,Sim)) return Fail(TEXT("Invalid replay identity or input"));
            UE_LOG(LogTemp,Display,TEXT("RidgeReplay PB P%d from %s"),Seat,*Path);
        }
    }
    return true;
}

// Included in the allocation hook and step timer. Formatting and disk IO stay outside.
void FRideTrace::Capture(const FBikeSimulation& Sim)
{
    if (!Failed && Stream.Active() && !Sim.ConsumedInputs.IsEmpty() && Sim.GetStepIndex()!=LastStep &&
        !Stream.Append(Sim.ConsumedInputs)) Fail(TEXT("Input recording overflow or invalid event"));
}

void FRideTrace::Flush()
{
    FlushedStep=LastStep;
    if (!Failed && !Stream.Flush(false)) Fail(TEXT("Cannot write input recording"));
}

void FRideTrace::Close()
{
    if (!Failed && !Stream.Flush(true)) Fail(TEXT("Cannot finish input recording"));
#if WITH_DEV_AUTOMATION_TESTS
    if (Audit)
    {
        IFileManager::Get().MakeDirectory(*Folder,true);
        const auto Encoding=FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM;
        if (!FFileHelper::SaveStringToFile(Consumed,*(Folder/TEXT("consumed.csv")),Encoding) ||
            !FFileHelper::SaveStringToFile(Detail,*(Folder/TEXT("detail.csv")),Encoding))
            Fail(TEXT("Cannot save input audit"));
    }
#endif
}

#if WITH_DEV_AUTOMATION_TESTS
void FRideTrace::AuditStep(const FBikeSimulation& Sim)
{
    const double Commit=FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()-WallStart);
    for (const auto& E : Sim.ConsumedInputs)
        Consumed+=FString::Printf(TEXT("%llu,%llu,%.17g,%.17g,%d,%.17g,%.17g,%.17g\n"),
            E.ConsumedStep,E.Sequence,E.Capture,E.Time,int32(E.Action),double(E.Value),E.ReleasedHold,Commit);
    const auto& S=Sim.GetState();
    const auto& H=S.WorldHit;
    Detail+=FString::Printf(TEXT("%llu,%llu,%llu,%d,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%llu,%s,%llu,%llu,%llu,%d,")
        TEXT("%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%d\n"),
        LastStep,S.TakeoffStep,S.LandingStep,int32(S.bGrounded),S.VerticalSpeed,S.Position.X,S.Position.Y,S.Position.Z,
        S.JumpCharge,H.Body,H.Step,*H.Part.ToString(),S.ContactStep,S.Impact.Step,S.CrashStep,int32(S.Recovery.Phase),
        S.Speed,S.TravelYaw,S.Support.FrontGap,S.Support.RearGap,S.Support.Height,H.Normal.X,H.Normal.Y,H.Normal.Z,
        H.Magnitude,S.Energy,S.Stability,int32(S.InputChord),S.TrickScore);
}
#endif

void FRideTrace::Event(const FString& Message)
{
    LastEvent=Message;
    if (Events.Num()==12) Events.RemoveAt(0);
    Events.Add(Message);
    if (FRidgeLaunch::Get().Record || FRidgeLaunch::Get().Debug)
        UE_LOG(LogTemp,Display,TEXT("RidgeEvent P%d %s"),Seat,*Message);
}

void FRideTrace::Sample(FBikeSimulation& Sim)
{
    const uint64 Step=Sim.GetStepIndex();
    if (!Step || Step==LastStep) return;
    LastStep=Step;
#if WITH_DEV_AUTOMATION_TESTS
    if (Audit) AuditStep(Sim);
#endif
    const auto& S=Sim.GetState();
    const auto& Prev=Sim.GetPreviousState();
    const FFrame Frame{Step,S.Position,S.Speed,S.VerticalSpeed,S.Support.Height,S.Support.FrontGap,
        S.Support.RearGap,S.Grade,S.TravelYaw,S.bGrounded,
        FRideWorld::Get().Contacts.ForQuery().Generation(),
        S.WorldHit.Step==Step ? S.WorldHit.Body : INDEX_NONE,S.WorldHit.Part};
    if (Frames.Num()<600) Frames.Add(Frame);
    else Frames[Next]=Frame;
    Next=(Next+1)%600;
    for (const auto& Input : Sim.ConsumedInputs)
    {
        LastInput=FString::Printf(TEXT("#%llu %s = %.3f"),Step,ActionName(Input.Action),Input.Value);
    }
    Sim.ConsumedInputs.Reset();
    auto Where=[&]() { return FString::Printf(TEXT("#%llu @ %.2f %.2f %.2fm"),Step,RideUnits::ToMeters(S.Position.X),RideUnits::ToMeters(S.Position.Y),RideUnits::ToMeters(S.Position.Z)); };
    if (Step==S.TakeoffStep && !Sim.IsRewinding())
    {
        LastLaunch=FString::Printf(TEXT("%s %s vz %.1f > %.1f m/s"),*Where(),Sim.WasJump()?TEXT("input"):TEXT("crest"),
            RideUnits::ToMeters(Prev.VerticalSpeed),RideUnits::ToMeters(S.VerticalSpeed));
        Event(LastLaunch);
    }
    if (Step==S.LandingStep) Event(Where()+TEXT(" landing"));
    if (Step==S.Impact.Step || S.TrailHits>Prev.TrailHits || S.ContactStep==Step)
    {
        const bool Hit=Step==S.Impact.Step;
        const int32 Id=Hit ? S.Impact.ObjectId : S.ContactStep==Step ? INDEX_NONE : S.TrailFeature;
        const TCHAR* Name=Hit ? S.Impact.Source : S.ContactStep==Step ? TEXT("rider") : TEXT("trail");
        if (FCString::Strcmp(Name,TEXT("trail"))==0) Name=ObjectName(Id);
        LastImpact=Where()+TEXT(" ")+Name;
        if (Id>=0) LastImpact+=FString::Printf(TEXT("[%d]"),Id);
        if (Hit) LastImpact+=FString::Printf(TEXT(" normal %.2f m/s"),S.Impact.NormalSpeed*.01);
        Event(LastImpact);
    }
    const auto& Object=S.WorldHit;
    if (Step==Object.Step && (Object.Body!=Prev.WorldHit.Body || Prev.WorldHit.Step+1!=Step))
    {
        const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
        if (Scene.Bodies.IsValidIndex(Object.Body))
        {
            const auto& Body=Scene.Bodies[Object.Body];
            LastImpact=Where()+FString::Printf(TEXT(" %s %s %s"),*Scene.Label(Body.Id),
                *Scene.Materials[Body.Material].Name.ToString(),*Object.Part.ToString());
            Event(LastImpact);
        }
    }
    if (Step==S.CrashStep)
    {
        constexpr const TCHAR* Causes[]={TEXT("landing"),TEXT("contact"),TEXT("helmet"),TEXT("obstacle")};
        Event(Where()+TEXT(" fall / ")+Causes[int32(S.Recovery.Cause)]);
    }
    const bool Abnormal=S.VerticalSpeed>3000. || (S.VerticalSpeed-Prev.VerticalSpeed>2400. && S.VerticalSpeed>1000.);
    if (Abnormal && !Alarm && Tail==0)
    {
        Event(Where()+TEXT(" abnormal vertical velocity"));
        Save(TEXT("trigger"));
        Tail=121;
    }
    Alarm=Abnormal;
    if (Tail && --Tail==0) Save(TEXT("after"));
}

void FRideTrace::Save(const TCHAR* Reason) const
{
    if (Folder.IsEmpty()) return;
    IFileManager::Get().MakeDirectory(*Folder,true);
    const FString Base=Folder/FString::Printf(TEXT("%llu-%s"),LastStep,Reason);
    FString Csv=TEXT("step,x_m,y_m,z_m,speed_kmh,vz_mps,ground_m,front_cm,rear_cm,grade,yaw_deg,grounded,instance,part,material\n");
    const auto& Scene=FRideWorld::Get().Contacts.ForQuery();
    for (int32 I=0; I<Frames.Num(); ++I)
    {
        const auto& F=Frames[(Next+I)%Frames.Num()];
        Csv+=FString::Printf(TEXT("%llu,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.3f,%.3f,%.5f,%.3f,%d"),
            F.Step,RideUnits::ToMeters(F.Position.X),RideUnits::ToMeters(F.Position.Y),RideUnits::ToMeters(F.Position.Z),RideUnits::ToKmh(F.Speed),RideUnits::ToMeters(F.Vz),RideUnits::ToMeters(F.Ground),
            F.FrontGap,F.RearGap,F.Grade,F.Yaw,F.Grounded);
        if (Scene.Resolve({F.Generation,F.Body}))
        {
            const auto& Body=Scene.Bodies[F.Body];
            Csv+=FString::Printf(TEXT(",%s,%s,%s\n"),*Scene.Label(Body.Id),*F.Part.ToString(),
                *Scene.Materials[Body.Material].Name.ToString());
        }
        else Csv+=TEXT(",,,\n");
    }
    const auto& C=FRidgeLaunch::Get();
    FString Details=FString::Printf(TEXT("Scene %s / mode %s / seat %d / spawn %s / 120 Hz\nLaunch %s\nImpact %s\nInput %s\n"),
        *C.Scene,*C.ModeName,Seat,*ActiveSpawn,*LastLaunch,*LastImpact,*LastInput)+FString::Join(Events,TEXT("\n"));
    Details+=FString::Printf(TEXT("\nStart gate %d / Initial speed %.3f km/h / players %d / terrain %s / rider %s / equipment %s"),
        int32(C.StartGate),RideUnits::ToKmh(C.Speed),C.Quick,*C.World.Mountain,*C.Rider[Seat-1],*C.Vehicle[Seat-1]);
    if (!Frames.IsEmpty())
    {
        const auto& F=Frames[Next%Frames.Num()];
        Details+=FString::Printf(TEXT("\nApproximate start: --scene %s --mode %s --quick_start 1 --spawn_xyz %.4f,%.4f,%.4f --spawn_yaw %.3f --initial_speed %.4f --enable_debug_hud 1\n"),
            *C.Scene,*C.ModeName,RideUnits::ToMeters(F.Position.X),RideUnits::ToMeters(F.Position.Y),RideUnits::ToMeters(F.Position.Z),F.Yaw,RideUnits::ToKmh(F.Speed));
    }
    if (!FFileHelper::SaveStringToFile(Csv,*(Base+TEXT(".csv"))) || !FFileHelper::SaveStringToFile(Details,*(Base+TEXT(".txt"))))
    {
        UE_LOG(LogTemp,Error,TEXT("Cannot save %s"),*Base);
    }
    else
    {
        UE_LOG(LogTemp,Display,TEXT("RidgeTrace %s"),*Base);
    }
}
