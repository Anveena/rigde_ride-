#if WITH_DEV_AUTOMATION_TESTS
#include "RaceDriver.h"
#include "Algo/BinarySearch.h"
#include "Algo/Find.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/course.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace
{
    FRideIdentity CourseIdentity(const ridge::course::Control& C)
    {
        return {C.player(),C.equipment(),C.seat(),C.generation()};
    }

    bool ValidControl(ERideAction Action,float Value)
    {
        if (!FMath::IsFinite(Value) || Value>1.f) return false;
        switch (Action)
        {
        case ERideAction::Steer:
        case ERideAction::Weight: return Value>=-1.f;
        case ERideAction::PadPedal:
        case ERideAction::PadBrake: return Value>=0.f;
        case ERideAction::Clear:
        case ERideAction::Suspend: return Value==0.f;
        default: return Value==0.f || Value==1.f;
        }
    }
}

bool FRaceDriver::Open(const ridge::course::Driver& Data)
{
    RaceId=0;
    Players.Reset();
    if (!Data.IsInitialized() || !Data.race() || !Data.controls_size()) return false;
    TSet<uint32> Seats;
    TSet<uint64> Equipment;
    for (const auto& C : Data.controls())
    {
        const auto Id=CourseIdentity(C);
        if (!Id.IsValid() || Players.Contains(Id.Player) || Seats.Contains(Id.Seat) ||
            Equipment.Contains(Id.Equipment)) return false;
        Seats.Add(Id.Seat);
        Equipment.Add(Id.Equipment);
        auto& Track=Players.Add(Id.Player);
        Track.Id=Id;
        Track.Events.Reserve(C.events_size());
        for (const auto& E : C.events())
        {
            // Enqueue assigns consecutive sequence numbers itself. Accept only
            // stimuli that reproduce those keys, including simultaneous events.
            if (E.sequence()!=uint64(Track.Events.Num()+1) || !E.consumed_step() ||
                E.consumed_step()>100000000 || !FMath::IsFinite(E.logical()) || E.logical()<0. ||
                E.logical()>E.consumed_step()*FBikeSimulation::Step || !FMath::IsFinite(E.captured()) ||
                E.captured()<0. || E.captured()>100000000*FBikeSimulation::Step ||
                E.action()>uint32(ERideAction::Suspend) || !ValidControl(ERideAction(E.action()),E.value())) return false;
            if (!Track.Events.IsEmpty())
            {
                const auto& Prev=Track.Events.Last();
                if (E.consumed_step()<Prev.ConsumedStep ||
                    (E.consumed_step()==Prev.ConsumedStep && E.logical()<Prev.Time)) return false;
            }
            Track.Events.Add(FRideInputEvent{E.logical(),ERideAction(E.action()),E.value(),E.captured(),
                                              E.sequence(),E.consumed_step()});
        }
    }
    RaceId=Data.race();
    return true;
}

bool FRaceDriver::At(uint64 Race,FRideIdentity Id,uint64 Step,TConstArrayView<FRideInputEvent>& Out) const
{
    Out=TConstArrayView<FRideInputEvent>();
    if (!Race || Race!=RaceId || !Id.IsValid() || !Step) return false;
    // A seat rebind must not transfer another participant's inputs.
    const auto* Track=Players.Find(Id.Player);
    if (!Track || Track->Id.Generation!=Id.Generation || Track->Id.Equipment!=Id.Equipment) return false;
    const auto& Events=Track->Events;
    const int32 Begin=Algo::LowerBoundBy(Events,Step,&FRideInputEvent::ConsumedStep);
    int32 End=Begin;
    while (End<Events.Num() && Events[End].ConsumedStep==Step) ++End;
    if (End>Begin) Out=TConstArrayView<FRideInputEvent>(Events.GetData()+Begin,End-Begin);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCourseControlsTest,"RidgeRide.Course.Controls",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FCourseControlsTest::RunTest(const FString&)
{
    const FString Folder=FPaths::ProjectSavedDir()/TEXT("Temp/Course");
    TArray<uint8> Bytes;
    ridge::course::Driver Data;
    ridge::course::Space Space;
    FRaceDriver Driver;
    if (!TestTrue(TEXT("16 controls and launch positions"),
        FFileHelper::LoadFileToArray(Bytes,*(Folder/TEXT("controls.pb"))) &&
        Data.ParseFromArray(Bytes.GetData(),Bytes.Num()) && Data.controls_size()==16 && Driver.Open(Data) &&
        FFileHelper::LoadFileToArray(Bytes,*(Folder/TEXT("space.pb"))) &&
        Space.ParseFromArray(Bytes.GetData(),Bytes.Num()) && Space.layout().grid_size()==16)) return false;

    auto Reject=[&](const TCHAR* Label,auto Change)
    {
        auto Bad=Data;
        Change(*Bad.mutable_controls(1));
        TConstArrayView<FRideInputEvent> Events;
        return TestTrue(Label,!Driver.Open(Bad) && !Driver.At(Data.race(),CourseIdentity(Data.controls(0)),1,Events));
    };
    const auto First=CourseIdentity(Data.controls(0));
    if (!Reject(TEXT("duplicate player"),[&](auto& C){ C.set_player(First.Player); }) ||
        !Reject(TEXT("duplicate seat"),[&](auto& C){ C.set_seat(First.Seat); }) ||
        !Reject(TEXT("duplicate equipment"),[&](auto& C){ C.set_equipment(First.Equipment); }) ||
        !Reject(TEXT("zero generation"),[](auto& C){ C.set_generation(0); })) return false;
    for (const auto& C : Data.controls()) if (!TestEqual(TEXT("stimuli per player"),C.events_size(),4)) return false;
    if (!Reject(TEXT("out of order"),[](auto& C){ C.mutable_events()->SwapElements(1,2); }) ||
        !Reject(TEXT("future timestamp"),[](auto& C){ C.mutable_events(0)->set_logical(1.); }) ||
        !Reject(TEXT("unknown action"),[](auto& C){ C.mutable_events(0)->set_action(256); }) ||
        !Reject(TEXT("invalid axis"),[](auto& C){ C.mutable_events(1)->set_value(-2.f); })) return false;

    const uint64 Original=Data.race();
    TArray<FBikeSimulation> Bikes;
    Bikes.SetNum(16);
    TMap<uint64,FVector> Before;
    for (int32 Pass=0;Pass<2;++Pass)
    {
        if (Pass) Data.set_race(Original==MAX_uint64 ? 1 : Original+1);
        if (!Driver.Open(Data)) return false;
        TConstArrayView<FRideInputEvent> Events;
        auto Id=First;
        ++Id.Generation;
        if (!TestTrue(TEXT("stale participant"),!Driver.At(Data.race(),Id,1,Events))) return false;
        Id=First;
        Id.Seat=Data.controls(1).seat();
        if (!TestTrue(TEXT("input follows player on rebind"),Driver.At(Data.race(),Id,2,Events) &&
            Events.Num()==1 && Events[0].Value==(float(First.Seat)-8.5f)/16.f)) return false;
        if (Pass && !TestTrue(TEXT("stale session"),!Driver.At(Original,Id,2,Events) && Events.IsEmpty())) return false;
        for (int32 I=0;I<16;++I)
        {
            const auto& C=Data.controls(Pass ? 15-I : I);
            const auto& Grid=Space.layout().grid();
            const auto* Start=Algo::FindByPredicate(Grid,[&](const auto& G){ return G.seat()==C.seat(); });
            if (!TestTrue(TEXT("matching grid slot"),Start!=nullptr)) return false;
            const auto& P=Start->feet();
            auto& Bike=Bikes[I];
            Bike.SetIdentity(CourseIdentity(C));
            Bike.Start(0.,{P.x(),P.y(),P.z()});
            Bike.ApplyStart(ERideRig::Bike,FVector(P.x(),P.y(),P.z()),Start->yaw_deg(),0.,0.);
            Bike.CaptureInput=true;
        }
        for (uint64 Step=1;Step<=6;++Step)
        for (int32 I=0;I<16;++I)
        {
            auto& Bike=Bikes[I];
            const auto& C=Data.controls(Pass ? 15-I : I);
            if (!Driver.At(Data.race(),Bike.GetIdentity(),Step,Events)) return false;
            for (const auto& E : Events) Bike.Enqueue(E);
            Bike.AdvanceTo(Step*FBikeSimulation::Step,FRideTuning{});
            const int32 Count=Step==1 ? 1 : Step<5 ? 2 : 4;
            if (!TestTrue(TEXT("per-step consumption"),Bike.GetStepIndex()==Step &&
                Bike.ConsumedInputs.Num()==Count)) return false;
            if (Step!=6) continue;
            for (int32 J=0;J<Count;++J)
            {
                const auto& A=Bike.ConsumedInputs[J];
                const auto& B=C.events(J);
                UE_LOG(LogTemp,Display,TEXT("CourseInput race=%llu player=%llu generation=%u seat=%u seq=%llu step=%llu logical=%.17g captured=%.17g action=%u value=%.9g"),
                    uint64(Data.race()),uint64(C.player()),C.generation(),C.seat(),A.Sequence,A.ConsumedStep,
                    A.Time,A.Capture,uint32(A.Action),double(A.Value));
                if (!TestTrue(TEXT("consumed identity, step, action and time"),
                    A.Time==B.logical() && A.Capture==B.captured() && uint32(A.Action)==B.action() &&
                    A.Value==B.value() && A.Sequence==B.sequence() && A.ConsumedStep==B.consumed_step())) return false;
            }
            if (!Pass) Before.Add(C.player(),Bike.GetState().Position);
            else if (!TestTrue(TEXT("same result after restart in reverse order"),
                Before.FindChecked(C.player())==Bike.GetState().Position)) return false;
        }
    }
    UE_LOG(LogTemp,Display,TEXT("CourseControls race=%llu seats=16 passes=2 steps=6 events=64"),Original);
    return true;
}
#endif
