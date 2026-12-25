#include "RideSnapshot.h"
#include "Debug/RideTraceIdentity.h"
#include "Hash/Blake3.h"
#include "World/Terrain/WorldDefinition.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "Snapshot/ride_snapshot.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace Wire = ridge::snapshot;
namespace
{
    constexpr int32 MaxSnapshotBytes=128*1024*1024;
    constexpr uint32 SnapshotVersion=1;

    FString Digest(const std::string& Bytes)
    {
        return LexToString(FBlake3::HashBuffer(Bytes.data(),Bytes.size()));
    }

    bool ValidScalar(double X) { return FMath::IsFinite(X); }
    template<class T> bool ValidScalar(T) { return true; }
}

// A single field map is used in both directions. Never copy structure padding,
// process pointers or the internal representation of a name or container.
struct FSnapshotCodec
{
    const FContactIdentity& Keys;
    TConstArrayView<FBikeSimulation*> Roster;
    uint64 Step;

    template<bool Read>
    bool Reference(const TCHAR* Kind, int32& Slot, Wire::Reference& P)
    {
        if constexpr (Read) return Keys.Decode(Kind,P.instance(),P.part(),Slot);
        uint64 Id=0,Part=0;
        if (!Keys.Encode(Kind,Slot,Id,Part)) return false;
        P.set_instance(Id);
        P.set_part(Part);
        return true;
    }

#define FIELD(Member, Name) \
    if constexpr (Read) V.Member=P.Name(); else P.set_##Name(V.Member); \
    if (!ValidScalar(V.Member)) return false
#define BYTE_FIELD(Member, Name) \
    if constexpr (Read) { if (P.Name()>255) return false; V.Member=static_cast<decltype(V.Member)>(P.Name()); } \
    else P.set_##Name(uint32(V.Member))
#define NEST(Member, Name) if (!Transfer<Read>(V.Member,*P.mutable_##Name())) return false

    template<bool Read>
    bool Transfer(FVector& V, Wire::Vector& P)
    {
        FIELD(X, x);
        FIELD(Y, y);
        FIELD(Z, z);
        return true;
    }

    template<bool Read>
    bool Transfer(FRideState::FObjectHit& V, Wire::Hit& P)
    {
        FIELD(Step, step);
        NEST(Point, point);
        NEST(Normal, normal);
        FIELD(Magnitude, magnitude);
        if constexpr (!Read) P.set_probe(TCHAR_TO_UTF8(*V.Part.ToString().ToLower()));
        for (const TCHAR* Name : {TEXT("none"),TEXT("front"),TEXT("rear"),TEXT("bar"),TEXT("nose"),TEXT("tail"),
                                  TEXT("frame"),TEXT("torso"),TEXT("head"),TEXT("volume"),TEXT("support")})
        {
            if (P.probe()!=TCHAR_TO_UTF8(Name)) continue;
            if constexpr (Read) V.Part=FName(Name);
            return Reference<Read>(TEXT("object"),V.Body,*P.mutable_body()) &&
                   (V.Body==INDEX_NONE)==(V.Step==0) && (V.Step==0)==V.Part.IsNone() && V.Step<=Step;
        }
        return false;
    }

    template<bool Read>
    bool Transfer(FTossState& V, Wire::Toss& P)
    {
        BYTE_FIELD(Phase, phase);
        FIELD(TargetPlayer, target_player);
        FIELD(TargetGeneration, target_generation);
        FIELD(TargetLife, target_life);
        FIELD(LockStep, lock_step);
        FIELD(ReleaseStep, release_step);
        FIELD(EndStep, end_step);
        FIELD(FlightSteps, flight_steps);
        FIELD(Range, range);
        FIELD(HandPose, hand_pose);
        NEST(Start, start);
        NEST(Location, location);
        NEST(Marker, marker);
        if (V.Phase>ETossPhase::Lost || (V.Phase==ETossPhase::Flying && V.FlightSteps<=0)) return false;
        if constexpr (Read) V.Target=INDEX_NONE;
        for (auto* Bike : Roster)
        {
            const auto& Id=Bike->GetIdentity();
            if (Id.Player!=V.TargetPlayer || Id.Generation!=V.TargetGeneration) continue;
            if constexpr (Read) V.Target=int32(Id.Seat)-1;
            return true;
        }
        return !V.Active();
    }

    template<bool Read>
    bool Transfer(FRecovery& V, Wire::Recovery& P)
    {
        BYTE_FIELD(Phase, phase);
        BYTE_FIELD(Cause, cause);
        NEST(Rider, rider);
        NEST(Origin, origin);
        NEST(Slide, slide);
        NEST(RiderSlide, rider_slide);
        FIELD(Severity, severity);
        FIELD(bSteep, b_steep);
        NEST(Approach, approach);
        FIELD(Facing, facing);
        FIELD(Stride, stride);
        FIELD(Gait, gait);
        FIELD(Progress, progress);
        FIELD(Frames, frames);
        FIELD(PickupStep, pickup_step);
        FIELD(MountedStep, mounted_step);
        return V.Phase<=ERecovery::Mounting && V.Cause<=EFallCause::Obstacle;
    }

    template<bool Read>
    bool Transfer(FImpact& V, Wire::Impact& P)
    {
        BYTE_FIELD(Kind, kind);
        FIELD(Step, step);
        FIELD(NormalSpeed, normal_speed);
        FIELD(SlopeAngle, slope_angle);
        FIELD(Load, load);
        FIELD(Peak, peak);
        FIELD(Compression, compression);
        FIELD(Remaining, remaining);
        FIELD(Duration, duration);
        FIELD(StartPitch, start_pitch);
        FIELD(bPinned, b_pinned);
        NEST(FrontAxle, front_axle);
        if (V.Kind>EImpact::Ejection || (V.Remaining>0 && V.Duration<=0)) return false;
        if constexpr (!Read) P.set_source(TCHAR_TO_UTF8(V.Source));
        for (const TCHAR* Source : {TEXT("solid"),TEXT("rider"),TEXT("tree"),TEXT("post"),
                                    TEXT("shoulder"),TEXT("trail"),TEXT("object")})
        {
            if (P.source()!=TCHAR_TO_UTF8(Source)) continue;
            if constexpr (Read) V.Source=Source;
            if (!Reference<Read>(Source,V.ObjectId,*P.mutable_object())) return false;
            const bool Named=P.source()=="object" || P.source()=="trail" || P.source()=="tree";
            return V.Step<=Step && Named==(V.ObjectId!=INDEX_NONE);
        }
        return false;
    }

    template<bool Read>
    bool Transfer(FRideSupport& V, Wire::Support& P)
    {
        NEST(Front, front);
        NEST(Rear, rear);
        FIELD(FrontGap, front_gap);
        FIELD(RearGap, rear_gap);
        FIELD(Height, height);
        FIELD(Pitch, pitch);
        FIELD(Roll, roll);
        return true;
    }

    template<bool Read>
    bool Transfer(FBikeSimulation::FControls& V, Wire::Controls& P)
    {
        FIELD(Steer, steer);
        FIELD(Left, left);
        FIELD(Right, right);
        FIELD(Weight, weight);
        FIELD(Forward, forward);
        FIELD(Back, back);
        FIELD(Pedal, pedal);
        FIELD(Brake, brake);
        FIELD(HeldJumpTime, held_jump_time);
        FIELD(ReleasedJumpTime, released_jump_time);
        FIELD(bJumpHeld, b_jump_held);
        FIELD(bJumpReleased, b_jump_released);
        FIELD(bSprint, b_sprint);
        FIELD(bTuck, b_tuck);
        FIELD(bDrift, b_drift);
        BYTE_FIELD(Held, held);
        BYTE_FIELD(Combo, combo);
        BYTE_FIELD(Ready, ready);
        FIELD(Flick, flick);
        FIELD(Axis, axis);
        FIELD(Window, window);
        FIELD(bPadBrake, b_pad_brake);
        FIELD(bPadPedal, b_pad_pedal);
        FIELD(bResetPressed, b_reset_pressed);
        FIELD(bRewind, b_rewind);
        FIELD(bToss, b_toss);
        FIELD(Preview, preview);
        FIELD(bNextRig, b_next_rig);
        FIELD(Attack, attack);
        return true;
    }

    template<bool Read>
    bool Transfer(FRideTuning& V, Wire::Tuning& P)
    {
        FIELD(WheeliePitch, wheelie_pitch);
        FIELD(StoppiePitch, stoppie_pitch);
        FIELD(AirPitch, air_pitch);
        FIELD(AeroDrag, aero_drag);
        FIELD(TuckReduction, tuck_reduction);
        FIELD(UprightPenalty, upright_penalty);
        FIELD(PedalAcceleration, pedal_acceleration);
        FIELD(BrakeDeceleration, brake_deceleration);
        FIELD(TopSpeed, top_speed);
        FIELD(SteerRate, steer_rate);
        FIELD(AirSteerRatio, air_steer_ratio);
        FIELD(StandingAcceleration, standing_acceleration);
        FIELD(StandingSpeed, standing_speed);
        FIELD(StaminaDrain, stamina_drain);
        FIELD(DriveRatio, drive_ratio);
        FIELD(DriftTraction, drift_traction);
        FIELD(GroundTraction, ground_traction);
        FIELD(MinJumpSpeed, min_jump_speed);
        FIELD(MaxJumpSpeed, max_jump_speed);
        FIELD(FullChargeTime, full_charge_time);
        FIELD(HardLandingSpeed, hard_landing_speed);
        FIELD(LandingPitchTolerance, landing_pitch_tolerance);
        FIELD(GradeLimitGain, grade_limit_gain);
        FIELD(Gravity, gravity);
        FIELD(CrestMinSpeed, crest_min_speed);
        FIELD(CrestPrediction, crest_prediction);
        FIELD(CompressedClearance, compressed_clearance);
        FIELD(CrestClearance, crest_clearance);
        FIELD(CrestPitchRate, crest_pitch_rate);
        FIELD(AlignedLandingGain, aligned_landing_gain);
        FIELD(LandingCarry, landing_carry);
        FIELD(CleanDrop, clean_drop);
        FIELD(CleanWheelGap, clean_wheel_gap);
        FIELD(CleanSpeedGain, clean_speed_gain);
        FIELD(CleanDuration, clean_duration);
        FIELD(SteepGrade, steep_grade);
        FIELD(SlideLimit, slide_limit);
        FIELD(SeparationLimit, separation_limit);
        FIELD(PickupRadius, pickup_radius);
        FIELD(RunSpeed, run_speed);
        FIELD(LiftSpeed, lift_speed);
        FIELD(ObstacleFallSpeed, obstacle_fall_speed);
        FIELD(EjectionSpeed, ejection_speed);
        FIELD(MaxImpactPitch, max_impact_pitch);
        return true;
    }

    template<bool Read>
    bool Transfer(FRideState& V, Wire::State& P)
    {
        BYTE_FIELD(Rig, rig);
        FIELD(ParkStation, park_station);
        BYTE_FIELD(ReserveRig, reserve_rig);
        FIELD(bMixedCourse, b_mixed_course);
        FIELD(bSnow, b_snow);
        FIELD(bGoofy, b_goofy);
        FIELD(bTrickCompleted, b_trick_completed);
        FIELD(SwapStep, swap_step);
        BYTE_FIELD(InputChord, input_chord);
        FIELD(bExtended, b_extended);
        FIELD(bHolding, b_holding);
        FIELD(HeldFrames, held_frames);
        FIELD(PendingScore, pending_score);
        FIELD(ComboCount, combo_count);
        FIELD(LastCombo, last_combo);
        FIELD(LastPoints, last_points);
        FIELD(Meter, meter);
        FIELD(PreviousCode, previous_code);
        FIELD(Repeats, repeats);
        FIELD(RejectTime, reject_time);
        FIELD(CoastRate, coast_rate);
        FIELD(Current, current);
        FIELD(TrickFrames, trick_frames);
        FIELD(Style, style);
        FIELD(Turn, turn);
        FIELD(Flip, flip);
        FIELD(RewardTime, reward_time);
        FIELD(LastRestore, last_restore);
        FIELD(Stand, stand);
        FIELD(bDriving, b_driving);
        FIELD(WheelAngle, wheel_angle);
        FIELD(CrankAngle, crank_angle);
        FIELD(Cadence, cadence);
        FIELD(DrivenDistance, driven_distance);
        FIELD(SnowRecovery, snow_recovery);
        FIELD(BoardHeight[0], board_height0);
        FIELD(BoardHeight[1], board_height1);
        FIELD(bAlternateSignature, b_alternate_signature);
        return Transfer<Read>(V,*P.mutable_motion());
    }

    template<bool Read>
    bool Transfer(FRideState& V, Wire::Motion& P)
    {
        NEST(Position, position);
        FIELD(Yaw, yaw);
        FIELD(TravelYaw, travel_yaw);
        FIELD(Speed, speed);
        FIELD(VerticalSpeed, vertical_speed);
        NEST(Recovery, recovery);
        NEST(Impact, impact);
        FIELD(Grade, grade);
        FIELD(SpeedCap, speed_cap);
        FIELD(Acceleration, acceleration);
        FIELD(Pitch, pitch);
        FIELD(WeightShift, weight_shift);
        FIELD(Drag, drag);
        NEST(Support, support);
        FIELD(TakeoffStep, takeoff_step);
        FIELD(LandingStep, landing_step);
        FIELD(CrashStep, crash_step);
        FIELD(Lean, lean);
        FIELD(Energy, energy);
        FIELD(JumpCharge, jump_charge);
        FIELD(TrickTime, trick_time);
        FIELD(TrickPose, trick_pose);
        FIELD(AttackWindup, attack_windup);
        FIELD(AttackCooldown, attack_cooldown);
        NEST(Toss, toss);
        FIELD(Life, life);
        FIELD(bTossPressed, b_toss_pressed);
        FIELD(Stability, stability);
        FIELD(Strike, strike);
        FIELD(FeedbackTime, feedback_time);
        FIELD(ContactTime, contact_time);
        FIELD(Reaction, reaction);
        NEST(PushVelocity, push_velocity);
        FIELD(HitStep, hit_step);
        FIELD(ContactStep, contact_step);
        FIELD(Hits, hits);
        FIELD(Contacts, contacts);
        FIELD(bHitConfirmed, b_hit_confirmed);
        FIELD(TrickScore, trick_score);
        FIELD(AttackSide, attack_side);
        FIELD(CombatTier, combat_tier);
        FIELD(bGrounded, b_grounded);
        FIELD(bDrifting, b_drifting);
        FIELD(bSprinting, b_sprinting);
        FIELD(bTucked, b_tucked);
        FIELD(bAtGate, b_at_gate);
        FIELD(bHillHold, b_hill_hold);
        FIELD(FootPlant, foot_plant);
        FIELD(FlightGap, flight_gap);
        FIELD(LandingBoost, landing_boost);
        FIELD(PerfectStep, perfect_step);
        FIELD(TrailHits, trail_hits);
        FIELD(TrailContactTime, trail_contact_time);
        NEST(WorldHit, contact);
        return V.Rig<=ERideRig::Skis && V.ReserveRig<=ERideRig::Skis &&
            RideStyle::List(V.Rig).IsValidIndex(V.Current) && V.ParkStation>=0 &&
            (!V.ParkStation || RideSurface::Course().Stations.IsValidIndex(V.ParkStation)) &&
            Reference<Read>(TEXT("trail"),V.TrailFeature,*P.mutable_trail());
    }

    template<bool Read>
    bool Transfer(FBikeSimulation& V, Wire::Rider& P)
    {
        FIELD(StartGate, start_gate);
        FIELD(UseStations, use_stations);
        FIELD(Power, power);
        FIELD(Resistance, resistance);
        NEST(ContactTuning, contact_tuning);
        FIELD(CoastRate, coast_rate);
        FIELD(bAlternateSignature, b_alternate_signature);
        FIELD(Life, life);
        FIELD(bCoastingFlight, b_coasting_flight);
        FIELD(LaunchPitch, launch_pitch);
        FIELD(SpawnHeading, spawn_heading);
        NEST(Spawn, spawn);
        NEST(State, state);
        NEST(PreviousState, previous_state);
        NEST(Controls, controls);
        FIELD(NextSequence, next_sequence);
        FIELD(Origin, origin);
        FIELD(Blend, blend);
        FIELD(ActiveAttack, active_attack);
        FIELD(TrickDirection, trick_direction);
        FIELD(ConsumedCount, consumed_count);
        FIELD(ReplayInput, replay_input);
        const auto& Id=V.Identity;
        if constexpr (Read)
        {
            if (P.player()!=Id.Player || P.equipment()!=Id.Equipment || P.seat()!=Id.Seat ||
                P.generation()!=Id.Generation) return false;
        }
        else
        {
            P.set_player(Id.Player);
            P.set_equipment(Id.Equipment);
            P.set_seat(Id.Seat);
            P.set_generation(Id.Generation);
        }
        return V.Origin==0. && V.Resistance>0. && V.NextSequence && V.NextSequence<MAX_uint64 &&
               V.ConsumedCount<V.NextSequence && (!V.UseStations || !RideSurface::Course().Stations.IsEmpty());
    }

    template<bool Read>
    bool History(FBikeSimulation& Bike, Wire::Rider& P)
    {
        using Sim=FBikeSimulation;
        // Normalize the ring to the surviving path only. Discarded futures
        // are never reachable after a local rewind.
        if constexpr (Read)
        {
            Bike.HistoryCount=P.history_size();
            if (Bike.HistoryCount>Sim::HistoryCapacity) return false;
            Bike.HistoryHead=Bike.HistoryCount%Sim::HistoryCapacity;
            Bike.History.Reserve(Sim::HistoryCapacity);
            Bike.History.SetNum(Bike.HistoryCount);
        }
        uint64 Last=0;
        for (int32 I=0;I<Bike.HistoryCount;++I)
        {
            const int32 Index=(Bike.HistoryHead+Sim::HistoryCapacity-Bike.HistoryCount+I)%Sim::HistoryCapacity;
            auto& H=Bike.History[Index];
            auto& Frame=*(Read ? P.mutable_history(I) : P.add_history());
            if (!FrameFields<Read>(H,Frame) || H.RecordedStep>=Step || (I && H.RecordedStep<=Last)) return false;
            Last=H.RecordedStep;
        }
        return true;
    }

    template<bool Read>
    bool FrameFields(FBikeSimulation::FRewindFrame& V, Wire::History& P)
    {
        NEST(State, state);
        FIELD(RecordedStep, step);
        FIELD(LaunchPitch, pitch);
        FIELD(TrickDirection, direction);
        FIELD(bCoastingFlight, coasting);
        return true;
    }

    template<bool Read>
    bool Input(FRideInputEvent& V, ridge::input::Event& P)
    {
        FIELD(Time, logical);
        FIELD(Capture, captured);
        FIELD(Sequence, sequence);
        FIELD(ConsumedStep, consumed_step);
        BYTE_FIELD(Action, action);
        FIELD(Value, value);
        if (V.Action>ERideAction::Suspend || !FMath::IsFinite(V.Value) || V.Time<0. || V.Time>100000000*FBikeSimulation::Step ||
            (V.Capture<0. && V.Capture!=-1.) || V.Capture>100000000*FBikeSimulation::Step || !V.Sequence) return false;
        switch (V.Action)
        {
        case ERideAction::Steer:
        case ERideAction::Weight: return FMath::Abs(V.Value)<=1.f;
        case ERideAction::PadPedal:
        case ERideAction::PadBrake: return V.Value>=0.f && V.Value<=1.f;
        case ERideAction::Clear:
        case ERideAction::Suspend: return V.Value==0.f;
        default: return V.Value==0.f || V.Value==1.f;
        }
    }

#undef FIELD
#undef BYTE_FIELD
#undef NEST

    template<bool Read>
    bool Queue(FBikeSimulation& Bike, Wire::Rider& P)
    {
        const int32 Count=Read ? P.pending_size() : Bike.Events.Num();
        if (Count>500000 || uint64(Count)>=Bike.NextSequence-Bike.ConsumedCount) return false;
        if constexpr (Read) Bike.Events.SetNum(Count);
        TSet<uint64> Seen;
        for (int32 I=0;I<Count;++I)
        {
            auto& E=Bike.Events[I];
            if (!Input<Read>(E,*(Read ? P.mutable_pending(I) : P.add_pending())) ||
                E.Sequence>=Bike.NextSequence || Seen.Contains(E.Sequence)) return false;
            Seen.Add(E.Sequence);
            if (Bike.ReplayInput && E.Capture!=-1.)
            {
                if (E.ConsumedStep<=Step || E.ConsumedStep>100000000 || E.Time>E.ConsumedStep*FBikeSimulation::Step) return false;
            }
            else if (E.ConsumedStep || (E.Capture==-1. && !Bike.ReplayInput)) return false;
            if (!I) continue;
            const auto& Prev=Bike.Events[I-1];
            if (E.ConsumedStep<Prev.ConsumedStep || (E.ConsumedStep==Prev.ConsumedStep &&
                (E.Time<Prev.Time || (E.Time==Prev.Time && E.Sequence<=Prev.Sequence)))) return false;
        }
        return true;
    }
};

bool FRideSnapshot::ResumeAreas(TConstArrayView<uint8> Bytes,TArray<FVector>& Positions,TArray<FVector>& Velocities)
{
    Wire::Snapshot Message;
    if (Bytes.IsEmpty() || Bytes.Num()>MaxSnapshotBytes || !Message.ParseFromArray(Bytes.GetData(),Bytes.Num()))
        return false;
    const auto& F=Message.frame();
    if (F.version()!=SnapshotVersion || F.riders_size()<1 || F.riders_size()>16 ||
        Message.blake3()!=TCHAR_TO_UTF8(*Digest(F.SerializeAsString()))) return false;
    TArray<FVector> Areas;
    auto Add=[&](const Wire::Vector& V)
    {
        FVector P(V.x(),V.y(),V.z());
        if (P.ContainsNaN() || P.GetAbsMax()>4000000.) return false;
        if (!Areas.ContainsByPredicate([&](FVector A){return FVector::DistSquared2D(A,P)<1000.*1000.;}))
            Areas.Add(P);
        return true;
    };
    auto Contacts=[&](const Wire::Motion& M)
    {
        return (!M.contact().step() || Add(M.contact().point())) &&
               (M.impact().source()!="object" || Add(M.impact().front_axle()));
    };
    for (const auto& Rider : F.riders())
    {
        if (Rider.history_size()>FBikeSimulation::HistoryCapacity || !Add(Rider.state().motion().position()) ||
            !Contacts(Rider.state().motion()) || !Contacts(Rider.previous_state().motion())) return false;
        for (const auto& H : Rider.history()) if (!Contacts(H.state().motion())) return false;
    }
    if (F.riders_size()!=Positions.Num()) return false;
    // Prime the restored views first. Original spawn and older contacts only
    // need physics for initial binding, reset and history reconstruction.
    TArray<FVector> Current,Motion;
    for (const auto& Rider : F.riders())
    {
        const auto& M=Rider.state().motion();
        const auto& P=M.position();
        const auto& U=M.push_velocity();
        if (!FMath::IsFinite(M.travel_yaw()) || !FMath::IsFinite(M.speed())) return false;
        const auto V=FRotator(0.,M.travel_yaw(),0.).Vector()*M.speed()+FVector(U.x(),U.y(),U.z());
        if (V.ContainsNaN() || V.GetAbsMax()>4000000.) return false;
        Current.Emplace(P.x(),P.y(),P.z());
        Motion.Add(V);
    }
    Current.Append(Positions);
    for (const FVector P : Areas)
        if (!Current.Contains(P)) Current.Add(P);
    Motion.SetNumZeroed(Current.Num());
    Positions=MoveTemp(Current);
    Velocities=MoveTemp(Motion);
    return true;
}

bool FRideSnapshot::Bind(uint64 World, uint64 Session, const FString& Dependencies)
{
    Error.Reset();
    Instance=Round=0;
    if (!World || !Session || Dependencies.IsEmpty()) return Fail(TEXT("missing identity"));
    if (!References.Build(FRideWorld::Get())) return Fail(TEXT("ambiguous world"));
    Build=FRideTraceIdentity::Manifest().Build;
    if (Build.IsEmpty()) return Fail(TEXT("missing build"));
    Content=Digest(TCHAR_TO_UTF8(*(References.Digest+Dependencies)));
    Instance=World;
    Round=Session;
    return true;
}

#if WITH_DEV_AUTOMATION_TESTS
bool FRideSnapshot::RefreshTestWindow(uint64 World,uint64 Session)
{
    return Instance && World==Instance && Session==Round && References.RefreshWindow(FRideWorld::Get());
}
#endif

bool FRideSnapshot::Roster(TArrayView<FBikeSimulation*> Bikes,TArray<FBikeSimulation*>& Sorted)
{
    Error.Reset();
    if (!Instance || !References.Current(FRideWorld::Get())) return Fail(TEXT("expired world"));
    if (Bikes.IsEmpty() || Bikes.Num()>16) return Fail(TEXT("seat count"));
    Sorted.Append(Bikes.GetData(),Bikes.Num());
    if (!FBikeInteractions::Order(Sorted)) return Fail(TEXT("duplicate or missing participant"));
    return true;
}

bool FRideSnapshot::Capture(TArrayView<FBikeSimulation*> Bikes,const FRideClock& Clock,TArray<uint8>& Bytes)
{
    TArray<FBikeSimulation*> Sorted;
    if (!Roster(Bikes,Sorted)) return false;
    const uint64 Step=Clock.StepIndex();
    const auto Generation=FRideWorld::Get().Contacts.ForQuery().Generation();
    if (!Step || Step>100000000 || !Clock.Running() || Clock.StepSeconds!=FBikeSimulation::Step ||
        Clock.StartTime()!=0.) return Fail(TEXT("clock boundary"));
    Wire::Snapshot Message;
    auto& F=*Message.mutable_frame();
    F.set_version(SnapshotVersion);
    F.set_build(TCHAR_TO_UTF8(*Build));
    F.set_content(TCHAR_TO_UTF8(*Content));
    F.set_world(Instance);
    F.set_session(Round);
    F.set_step(Step);
    F.set_rate(Clock.PlaybackRate());
    FSnapshotCodec Codec{References,Sorted,Step};
    for (auto* Bike : Sorted)
    {
        if (Bike->ContactGeneration!=Generation) return Fail(TEXT("expired rider binding"));
        if (Bike->StepIndex!=Step || Bike->ResolvedStep!=Step) return Fail(TEXT("uncommitted step"));
        auto& P=*F.add_riders();
        if (!Codec.Transfer<false>(*Bike,P)) return Fail(TEXT("invalid state or contact"));
        if (!Codec.Queue<false>(*Bike,P)) return Fail(TEXT("invalid pending input"));
        if (!Codec.History<false>(*Bike,P)) return Fail(TEXT("invalid history"));
        if (F.ByteSizeLong()>MaxSnapshotBytes) return Fail(TEXT("snapshot too large"));
    }
    Message.set_blake3(TCHAR_TO_UTF8(*Digest(F.SerializeAsString())));
    std::string Data;
    if (!Message.SerializeToString(&Data) || Data.size()>MaxSnapshotBytes) return Fail(TEXT("snapshot size or encoding"));
    Bytes.Reset();
    Bytes.Append(reinterpret_cast<const uint8*>(Data.data()),int32(Data.size()));
    return true;
}

bool FRideSnapshot::Restore(TArrayView<FBikeSimulation*> Bikes,FRideClock& Clock,double Now,TConstArrayView<uint8> Bytes)
{
    TArray<FBikeSimulation*> Sorted;
    if (!Roster(Bikes,Sorted)) return false;
    Wire::Snapshot Message;
    if (Bytes.IsEmpty() || Bytes.Num()>MaxSnapshotBytes || !Message.ParsePartialFromArray(Bytes.GetData(),Bytes.Num()) ||
        !Message.IsInitialized() || Message.ByteSizeLong()!=size_t(Bytes.Num())) return Fail(TEXT("truncated or invalid snapshot"));
    auto& F=*Message.mutable_frame();
    if (F.version()!=SnapshotVersion) return Fail(TEXT("version mismatch"));
    if (F.build()!=TCHAR_TO_UTF8(*Build)) return Fail(TEXT("build mismatch"));
    if (F.content()!=TCHAR_TO_UTF8(*Content)) return Fail(TEXT("content mismatch"));
    if (F.world()!=Instance || F.session()!=Round) return Fail(TEXT("world or session mismatch"));
    if (Message.blake3()!=TCHAR_TO_UTF8(*Digest(F.SerializeAsString()))) return Fail(TEXT("checksum mismatch"));
    if (!FMath::IsFinite(Now) || !F.step() || F.step()>100000000 || Clock.StepSeconds!=FBikeSimulation::Step ||
        (F.rate()!=0. && F.rate()!=.25 && F.rate()!=1.)) return Fail(TEXT("invalid clock"));
    if (F.riders_size()!=Sorted.Num()) return Fail(TEXT("roster mismatch"));

    // Nothing below writes into the active simulation until all seats, queued
    // input and reachable rewind frames have been validated and rebound.
    TArray<FBikeSimulation> Stage;
    Stage.SetNum(Sorted.Num());
    FSnapshotCodec Codec{References,Sorted,F.step()};
    for (int32 I=0;I<Sorted.Num();++I)
    {
        auto& Sim=Stage[I];
        Sim.Identity=Sorted[I]->Identity;
        Sim.StepIndex=Sim.ResolvedStep=F.step();
        Sim.CaptureInput=Sorted[I]->CaptureInput;
        if (Sim.CaptureInput) Sim.ConsumedInputs.Reserve(64);
        Sim.ContactGeneration=FRideWorld::Get().Contacts.ForQuery().Generation();
        Sim.ResistanceQuery.Prepare(FRideWorld::Get().Contacts.ForQuery().VolumeCapacity());
        auto& P=*F.mutable_riders(I);
        if (!Codec.Transfer<true>(Sim,P)) return Fail(TEXT("state, contact or participant mismatch"));
        if (!Codec.Queue<true>(Sim,P)) return Fail(TEXT("invalid pending input"));
        if (!Codec.History<true>(Sim,P)) return Fail(TEXT("invalid history"));
    }
    for (auto& Sim : Stage)
    {
        auto& T=Sim.State.Toss;
        if (T.Target==INDEX_NONE) continue;
        const auto* Target=Stage.FindByPredicate([&](const auto& S){return S.Identity.Player==T.TargetPlayer;});
        if (!Target || T.TargetLife!=Target->State.Life || Target==&Sim)
        {
            if (T.Active()) return Fail(TEXT("expired toss target"));
            T.Target=INDEX_NONE;
        }
    }
    for (int32 I=0;I<Sorted.Num();++I) *Sorted[I]=MoveTemp(Stage[I]);
    RideSurface::ResetSupportCursor();
    // A new wall-time anchor at the complete step. No frame debt, old machine
    // ticks, fractional presentation pose or uncommitted waiting interval.
    Clock.Start(0.);
    Clock.Index=F.step();
    Clock.Rate=F.rate();
    Clock.SimAnchor=F.step()*Clock.StepSeconds;
    Clock.WallAnchor=Now;
    return true;
}

bool FRideSnapshot::Sample(TArrayView<FBikeSimulation*> Bikes,FString& State,FString& Events,FString& Contacts,
                           TConstArrayView<FRideInteraction> Interactions)
{
    TArray<FBikeSimulation*> Sorted;
    if (!Roster(Bikes,Sorted)) return false;
    const uint64 Step=Sorted[0]->StepIndex;
    FSnapshotCodec Codec{References,Sorted,Step};
    FBlake3 S,E,C;
    auto Append=[](FBlake3& Hash,const auto&... Fields) { (Hash.Update(&Fields,sizeof(Fields)),...); };
    auto Message=[&](FBlake3& Hash,const auto& Value)
    {
        const auto Data=Value.SerializeAsString();
        Append(Hash,uint64(Data.size()));
        Hash.Update(Data.data(),Data.size());
    };
    for (auto* H : {&S,&E,&C}) Append(*H,Instance,Round,Step);
    for (auto* Bike : Sorted)
    {
        if (Bike->ContactGeneration!=FRideWorld::Get().Contacts.ForQuery().Generation()) return Fail(TEXT("expired rider binding"));
        if (!Step || Bike->StepIndex!=Step || Bike->ResolvedStep!=Step) return Fail(TEXT("uncommitted sample"));
        Wire::Rider P;
        if (!Codec.Transfer<false>(*Bike,P) || !Codec.Queue<false>(*Bike,P)) return Fail(TEXT("invalid sample"));
        // Retained frames are checked by replaying them, without rehashing the
        // full eight-second ring for every 120 Hz diagnostic sample.
        Append(S,Bike->HistoryCount);
        Message(S,P);
        Append(C,P.player());
        Message(C,P.state().motion().contact());
        Message(C,P.state().motion().impact());
        Message(C,P.state().motion().trail());
        for (const auto& Input : Bike->ConsumedInputs)
            Append(E,P.player(),Input.ConsumedStep,Input.Sequence,Input.Time,Input.Capture,Input.Action,Input.Value,Input.ReleasedHold);
    }
    for (const auto& Event : Interactions) Append(E,Event.Kind,Event.Actor,Event.Target);
    State=LexToString(S.Finalize());
    Events=LexToString(E.Finalize());
    Contacts=LexToString(C.Finalize());
    return true;
}
