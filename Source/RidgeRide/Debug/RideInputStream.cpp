#include "RideInputStream.h"
#include "Launch/RidgeLaunch.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "HAL/FileManager.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "Input/ride.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace RideWire
{
    using ridge::input::Recording;
    constexpr int32 MaxEvents=500000;
    constexpr uint64 MaxStep=100000000;
    constexpr uint32 Version=1;

    static bool Write(const FString& Path, const Recording& Part, bool First)
    {
        std::string Bytes;
        if (!Part.SerializePartialToString(&Bytes)) return false;
        TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*Path,First ? FILEWRITE_NoReplaceExisting : FILEWRITE_Append));
        if (!Out) return false;
        Out->Serialize(Bytes.data(),Bytes.size());
        return Out->Close() && !Out->IsError();
    }

    static bool Valid(const FRideInputEvent& E)
    {
        if (!E.Sequence || E.Sequence==MAX_uint64 || !E.ConsumedStep || E.ConsumedStep>MaxStep ||
            !FMath::IsFinite(E.Time) || E.Time<0. || E.Time>E.ConsumedStep*FBikeSimulation::Step ||
            !FMath::IsFinite(E.Capture) || E.Capture<0. || E.Capture>MaxStep*FBikeSimulation::Step ||
            !FMath::IsFinite(E.Value) || E.Value>1.f) return false;
        switch (E.Action)
        {
        case ERideAction::Steer:
        case ERideAction::Weight: return E.Value>=-1.f;
        case ERideAction::PadPedal:
        case ERideAction::PadBrake: return E.Value>=0.f;
        case ERideAction::Clear:
        case ERideAction::Suspend: return E.Value==0.f;
        default: return E.Action<=ERideAction::Suspend && (E.Value==0.f || E.Value==1.f);
        }
    }

    static bool Read(const FString& Path, int32 Seat, FString& Session, FBikeSimulation* Sim)
    {
        TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*Path));
        if (!In || In->TotalSize()<=0 || In->TotalSize()>32*1024*1024) return false;
        TArray<uint8> Bytes;
        Bytes.SetNumUninitialized(int32(In->TotalSize()));
        In->Serialize(Bytes.GetData(),Bytes.Num());
        Recording Data;
        if (In->IsError() || !Data.ParsePartialFromArray(Bytes.GetData(),Bytes.Num()) || !Data.IsInitialized() ||
            Data.events_size()>MaxEvents || Data.count()!=uint64(Data.events_size()) || Data.ByteSizeLong()!=size_t(Bytes.Num())) return false;
        const auto& H=Data.header();
        const auto Id=Sim ? FRideTraceIdentity::Get(*Sim) : FRideTraceIdentity::Manifest();
        if (H.version()!=Version || H.seat()!=uint32(Seat) || H.session().size()!=32 ||
            Id.Build.IsEmpty() || Id.Content.IsEmpty() || H.build()!=TCHAR_TO_UTF8(*Id.Build) ||
            H.content()!=TCHAR_TO_UTF8(*Id.Content) || (Sim && (!Id.Valid() || H.initial()!=TCHAR_TO_UTF8(*Id.Initial)))) return false;
        const FString Recorded=UTF8_TO_TCHAR(H.session().c_str());
        FGuid Guid;
        if (!FGuid::ParseExact(Recorded,EGuidFormats::Digits,Guid) || !Guid.IsValid() ||
            (!Session.IsEmpty() && Session!=Recorded)) return false;
        Session=Recorded;

        FBikeSimulation::FInputCursor Cursor;
        Cursor.Replay=true;
        Cursor.Pending.Reserve(Data.events_size());
        TSet<uint64> Sequences;
        Sequences.Reserve(Data.events_size());
        for (const auto& Event : Data.events())
        {
            if (Event.action()>uint32(ERideAction::Suspend)) return false;
            FRideInputEvent E{Event.logical(),ERideAction(Event.action()),Event.value(),Event.captured(),
                              Event.sequence(),Event.consumed_step()};
            if (!Valid(E) || Sequences.Contains(E.Sequence)) return false;
            if (!Cursor.Pending.IsEmpty())
            {
                const auto& Prev=Cursor.Pending.Last();
                // Only the step is globally monotone. A delayed event may have an older timestamp.
                if (E.ConsumedStep<Prev.ConsumedStep || (E.ConsumedStep==Prev.ConsumedStep &&
                    (E.Time<Prev.Time || (E.Time==Prev.Time && E.Sequence<=Prev.Sequence)))) return false;
            }
            Sequences.Add(E.Sequence);
            Cursor.NextSequence=FMath::Max(Cursor.NextSequence,E.Sequence+1);
            Cursor.Pending.Add(E);
        }
        if (Sim) Sim->RestoreInput(MoveTemp(Cursor));
        return true;
    }
}

FString FRideInputStream::Preflight(FRidgeLaunch& Launch)
{
    if (Launch.Replay.IsEmpty() || Launch.Replay.EndsWith(TEXT(".csv"))) return {};
    for (int32 Seat=1;Seat<=Launch.Quick;++Seat)
    {
        const FString Path=Launch.Replay.Replace(TEXT("{seat}"),*FString::FromInt(Seat));
        if (!RideWire::Read(Path,Seat,Launch.ReplaySession,nullptr)) return TEXT("Invalid replay file ")+Path;
    }
    return {};
}

bool FRideInputStream::Load(const FString& Path, int32 Seat, FBikeSimulation& Sim)
{
    FString Session=FRidgeLaunch::Get().ReplaySession;
    return RideWire::Read(Path,Seat,Session,&Sim);
}

bool FRideInputStream::Open(const FString& Path, int32 Seat, const FString& Session, const FBikeSimulation& Sim)
{
    const auto Id=FRideTraceIdentity::Get(Sim);
    if (Active() || !Id.Valid() || IFileManager::Get().FileExists(*Path)) return false;
    RideWire::Recording Part;
    auto* H=Part.mutable_header();
    H->set_version(RideWire::Version);
    H->set_build(TCHAR_TO_UTF8(*Id.Build));
    H->set_content(TCHAR_TO_UTF8(*Id.Content));
    H->set_initial(TCHAR_TO_UTF8(*Id.Initial));
    H->set_seat(Seat);
    H->set_session(TCHAR_TO_UTF8(*Session));
    if (!RideWire::Write(Path,Part,true)) return false;
    Written=0;
    Pending.Reserve(Capacity);
    File=Path;
    return true;
}

bool FRideInputStream::Append(TConstArrayView<FRideInputEvent> Inputs)
{
    if (!Active() || Inputs.Num()>Capacity-Pending.Num() || Inputs.Num()>RideWire::MaxEvents-Written-Pending.Num()) return false;
    for (const auto& E : Inputs)
        if (!RideWire::Valid(E)) return false;
    Pending.Append(Inputs.GetData(),Inputs.Num());
    return true;
}

bool FRideInputStream::Flush(bool Final)
{
    if (!Active() || (!Final && Pending.IsEmpty())) return true;
    RideWire::Recording Part;
    for (const auto& Input : Pending)
    {
        auto* E=Part.add_events();
        E->set_captured(Input.Capture);
        E->set_logical(Input.Time);
        E->set_sequence(Input.Sequence);
        E->set_consumed_step(Input.ConsumedStep);
        E->set_action(uint32(Input.Action));
        E->set_value(Input.Value);
    }
    Written+=Pending.Num();
    Pending.Reset();
    if (Final) Part.set_count(Written);
    const bool Ok=RideWire::Write(File,Part,false);
    if (Final || !Ok) File.Reset();
    return Ok;
}
