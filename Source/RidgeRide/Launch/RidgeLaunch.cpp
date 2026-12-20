#include "RidgeLaunch.h"
#include "Debug/RideBaseline.h"
#include "Debug/RideInputStream.h"
#include "Loadout/RidgeCatalog.h"
#include "Simulation/Common/RideUnits.h"
#include "Misc/CommandLine.h"
#include "RidgeScenes.h"
#include "Misc/CoreDelegates.h"
#include "Misc/Parse.h"
#include "HAL/FileManager.h"

namespace
{
    void FinishLaunch(uint8 Status)
    {
        // Stopping during module startup leaves plugin registries only partially initialized.
        // Keep the UE switches but ensure that no option value can become a travel URL.
        FCommandLine::Set(*(FString(TEXT("/Engine/Maps/Entry "))+FCommandLine::Get()));
        FCoreDelegates::OnFEngineLoopInitComplete.AddLambda([Status]()
        {
            FPlatformMisc::RequestExitWithStatus(false,Status);
        });
    }

    constexpr const TCHAR* Help = TEXT("--scene ID --variant ID ")
        TEXT("--mode free|physics_lab|speed_test|contact_practice|trick_practice --quick_start 0|1|2 --spawn ID ")
        TEXT("--start_gate 0|1 --vehicle bike|snowboard|ski --spawn_xyz x,y,z --spawn_yaw degrees --initial_speed km/h --p1_rider ID --p2_rider ID ")
        TEXT("--p1_vehicle ID --p2_vehicle ID --enable_hud 0|1 --enable_debug_hud 0|1 ")
        TEXT("--debug_page physics|contact|events --record 0|1 --replay file --fps_limit n ")
        TEXT("--resolution WxH --window_mode windowed|fullscreen");

    // One parser per invocation. Consuming each option leaves only unrecognised
    // switches in Args. UE single-dash switches remain on the original line.
    class FLaunchParser
    {
    public:
        FRidgeLaunch Parse(const TCHAR* Line);

    private:
        FRidgeLaunch Config;
        TMap<FString, FString> Args;
        bool Tokenize(const TCHAR* Line);
        FString Take(const TCHAR* Key, const FString& Default = FString());
        double Number(const TCHAR* Key, double Min, double Max, bool Integer = false, double Default = 0.);
        bool Flag(const TCHAR* Key, bool Default = false);
        void ReadMode();
        void ReadStart();
        void ReadPosition();
        void ReadLoadout();
        void ValidateSession();
        void ReadDisplay();
    };

    FRidgeLaunch FLaunchParser::Parse(const TCHAR* Line)
    {
        if (!Tokenize(Line)) return Config;
        if (Args.Remove(TEXT("help")))
        {
            Config.Options = TEXT("help");
            return Config;
        }

        Config.Scene = Take(TEXT("scene"));
        Config.Spawn = Take(TEXT("spawn"), Config.Spawn);
        const FString Variant = Take(TEXT("variant"));
        RidgeScenes::Resolve(Config, Line, Variant);
        if (!Config.Error.IsEmpty()) return Config;
        if (!RidgeCatalog::Load(Config.Error)) return Config;
        ReadMode();
        ReadStart();
        ReadLoadout();
        Config.Record = Flag(TEXT("record"));
        Config.Replay = Take(TEXT("replay"));
        ValidateSession();
        ReadDisplay();
        for (const auto& Arg : Args)
        {
            Config.Error = TEXT("Unknown option --") + Arg.Key;
            break;
        }
        return Config;
    }

    bool FLaunchParser::Tokenize(const TCHAR* Line)
    {
        const TCHAR* Cursor = Line;
        while (*Cursor)
        {
            FString Key = FParse::Token(Cursor, false);
            if (!Key.RemoveFromStart(TEXT("--"))) continue;
            FString Value;
            int32 Eq;
            if (Key.FindChar('=', Eq))
            {
                Value = Key.Mid(Eq + 1).TrimQuotes();
                Key.LeftInline(Eq);
            }
            else if (Key != TEXT("help")) Value = FParse::Token(Cursor, false);
            if (Key == TEXT("scence")) Key = TEXT("scene");
            if (Key == TEXT("start_right_way")) Key = TEXT("quick_start");
            if (Args.Contains(Key) || (Key != TEXT("help") && (Value.IsEmpty() || Value.StartsWith(TEXT("--")))))
            {
                Config.Error = TEXT("Duplicate or missing argument --") + Key;
                return false;
            }
            Args.Add(Key, Value);
        }
        return true;
    }

    FString FLaunchParser::Take(const TCHAR* Key, const FString& Default)
    {
        FString Value;
        return Args.RemoveAndCopyValue(Key, Value) ? Value : Default;
    }

    double FLaunchParser::Number(const TCHAR* Key, double Min, double Max, bool Integer, double Default)
    {
        if (!Args.Contains(Key)) return Default;
        const FString Value = Take(Key);
        double V = 0.;
        if (!Value.IsNumeric() || !LexTryParseString(V, *Value) || !FMath::IsFinite(V) || V < Min || V > Max ||
            (Integer && V != FMath::TruncToDouble(V)))
        {
            Config.Error = FString::Printf(TEXT("Invalid --%s %s"), Key, *Value);
            return 0.;
        }
        return V;
    }

    bool FLaunchParser::Flag(const TCHAR* Key, bool Default)
    {
        return Number(Key, 0, 1, true, Default ? 1. : 0.) != 0.;
    }

    void FLaunchParser::ReadMode()
    {
        Config.SetMode(Take(TEXT("mode"), Config.ModeName));
    }

    void FLaunchParser::ReadStart()
    {
        Config.ExplicitQuick = Args.Contains(TEXT("quick_start"));
        Config.Quick = int32(Number(TEXT("quick_start"), 0, 2, true));
        Config.StartGate = Flag(TEXT("start_gate"));

        Config.Speed = RideUnits::FromKmh(Number(TEXT("initial_speed"), 0, 250));
        if (Config.StartGate && Config.Speed > 0.) Config.Error = TEXT("Start gate conflicts with initial speed");
        if (Args.Contains(TEXT("spawn_yaw"))) Config.Yaw = Number(TEXT("spawn_yaw"), -360, 360);
        if (Args.Contains(TEXT("spawn_xyz"))) ReadPosition();
    }

    void FLaunchParser::ReadPosition()
    {
        TArray<FString> Components;
        Take(TEXT("spawn_xyz")).ParseIntoArray(Components, TEXT(","), false);
        if (Components.Num() != 3 || !Config.At(TEXT("Start")))
        {
            Config.Error = TEXT("Invalid --spawn_xyz or conflicting spawn");
            return;
        }

        FVector Meters = FVector::ZeroVector;
        for (int32 Axis = 0; Axis < 3; ++Axis)
        {
            const FString& Value = Components[Axis];
            if (!Value.IsNumeric() || !LexTryParseString(Meters[Axis], *Value) ||
                !FMath::IsFinite(Meters[Axis]) || FMath::Abs(Meters[Axis]) > 100000.)
            {
                Config.Error = TEXT("Invalid --spawn_xyz");
                return;
            }
        }
        Config.Position = Meters * RideUnits::FromMeters(1.);
    }

    void FLaunchParser::ReadLoadout()
    {
        Config.Rider[0] = Take(TEXT("p1_rider"));
        Config.Rider[1] = Take(TEXT("p2_rider"));
        Config.Vehicle[0] = Take(TEXT("p1_vehicle"));
        Config.Vehicle[1] = Take(TEXT("p2_vehicle"));
        if (Args.Contains(TEXT("vehicle")))
        {
            const FString Type = Take(TEXT("vehicle"));
            ERidgeKind Kind;
            if (Type == TEXT("bike")) Kind = ERidgeKind::Bike;
            else if (Type == TEXT("snowboard")) Kind = ERidgeKind::Board;
            else if (Type == TEXT("ski")) Kind = ERidgeKind::Skis;
            else
            {
                Config.Error = TEXT("Invalid --vehicle");
                return;
            }
            if (!Config.Quick) Config.Error = TEXT("--vehicle requires quick start");
            // A per-seat choice takes precedence over the session default.
            for (int32 Seat = 0; Seat < Config.Quick; ++Seat)
            {
                if (!Config.Vehicle[Seat].IsEmpty()) continue;
                const int32 Index = RidgeCatalog::DefaultIndex(Kind);
                if (Index == INDEX_NONE)
                {
                    Config.Error = TEXT("Unavailable --vehicle ") + Type;
                    return;
                }
                Config.Vehicle[Seat] = RidgeCatalog::At(Kind, Index).Id;
            }
        }
        // Canonical IDs must be visible to input preflight and diagnostics, before any seats exist.
        auto Resolve = [this](FString& Id, bool bRider)
        {
            if (Id.IsEmpty()) return true;
            const auto* Item = RidgeCatalog::Find(Id);
            if (!Item || (Item->Kind == ERidgeKind::Rider) != bRider || Item->bDisplayOnly)
            {
                Config.Error = TEXT("Unavailable loadout ID ") + Id;
                if (Item && Item->bDisplayOnly) Config.Error += TEXT(" (display only, no ride capability)");
                return false;
            }
            Id = Item->Id;
            return true;
        };
        for (int32 Seat = 0; Seat < Config.Quick; ++Seat)
            if (!Resolve(Config.Rider[Seat], true) || !Resolve(Config.Vehicle[Seat], false)) return;
    }

    void FLaunchParser::ValidateSession()
    {
        const bool Replaying = !Config.Replay.IsEmpty();
        const bool HasSecondSeat = !Config.Rider[1].IsEmpty() || !Config.Vehicle[1].IsEmpty();
        const bool HasLoadout = !Config.Rider[0].IsEmpty() || !Config.Vehicle[0].IsEmpty();
        const bool HasStartPose = Config.Speed != 0. || Config.Yaw.IsSet() || Config.Position.IsSet();

        if (Replaying && Config.Quick == 2 && !Config.Replay.Contains(TEXT("{seat}")))
            Config.Error = TEXT("Two-player --replay requires a {seat} path template");
        if (HasSecondSeat && Config.Quick != 2) Config.Error = TEXT("P2 requires --quick_start 2");
        if (!Config.Quick && (HasLoadout || Replaying || HasStartPose))
            Config.Error = TEXT("Reproduction and loadout options require --quick_start 1 or 2");
        if (Config.Record && Replaying) Config.Error = TEXT("Cannot record during replay");
    }

    void FLaunchParser::ReadDisplay()
    {
        Config.Hud = Flag(TEXT("enable_hud"), true);
        Config.Debug = Flag(TEXT("enable_debug_hud"));
        Config.Fps = int32(Number(TEXT("fps_limit"), 0, 1000, true));
        Config.DebugPage = Take(TEXT("debug_page"), Config.DebugPage);
        if (Config.DebugPage != TEXT("physics") && Config.DebugPage != TEXT("events") &&
            Config.DebugPage != TEXT("contact"))
            Config.Error = TEXT("Unknown debug page");
        if (Args.Contains(TEXT("resolution")))
        {
            FString X, Y;
            if (!Take(TEXT("resolution")).Split(TEXT("x"), &X, &Y) || !X.IsNumeric() || !Y.IsNumeric() ||
                X.Len() > 5 || Y.Len() > 5 || X.Contains(TEXT(".")) || Y.Contains(TEXT(".")) ||
                FCString::Atoi(*X) < 320 || FCString::Atoi(*Y) < 240)
                Config.Error = TEXT("Invalid --resolution");
            else Config.Options += TEXT(" -ResX=") + X + TEXT(" -ResY=") + Y;
        }
        if (Args.Contains(TEXT("window_mode")))
        {
            const FString Mode = Take(TEXT("window_mode"));
            if (Mode != TEXT("windowed") && Mode != TEXT("fullscreen")) Config.Error = TEXT("Invalid --window_mode");
            else Config.Options += TEXT(" -") + Mode;
        }
    }

}

FRidgeLaunch FRidgeLaunch::Parse(const TCHAR* Line)
{
    return FLaunchParser().Parse(Line);
}

void FRidgeLaunch::SetMode(const FString& Name)
{
    ModeName=Name;
    if (ModeName == TEXT("physics_lab")) Mode = ERideMode::PhysicsLab;
    else if (ModeName == TEXT("trick_practice")) Mode = ERideMode::TrickPractice;
    else if (ModeName == TEXT("speed_test")) Mode = ERideMode::SpeedTest;
    else if (ModeName == TEXT("contact_practice")) Mode = ERideMode::ContactPractice;
    else if (ModeName == TEXT("free")) Mode=ERideMode::Free;
    else Error = TEXT("Unknown --mode ") + ModeName;
#if UE_BUILD_SHIPPING
    if (LabTools()) Error = TEXT("Physics lab requires a development build");
#endif
}

void FRidgeLaunch::Initialize()
{
#if WITH_DEV_AUTOMATION_TESTS
    RideBaseline::Initialize();
#endif
    const auto& C=Get();
    if (C.Options==TEXT("help"))
    {
        UE_LOG(LogTemp,Display,TEXT("RidgeRide %s"),Help);
        FinishLaunch(RidgeScenes::LogCatalog()?0:2);
        return;
    }
    FString Error=C.Error;
    for (const auto& File : {C.World.Mountain,C.World.Trails,C.World.ContactLayer,C.World.Field,C.World.Mesh,C.World.Solids})
        if (!File.IsEmpty() && !IFileManager::Get().FileExists(*File)) Error=TEXT("Missing scene file ")+File;
    if (!Error.IsEmpty())
    {
        UE_LOG(LogTemp,Error,TEXT("RidgeLaunch: %s. %s"),*Error,Help);
        FinishLaunch(2);
        return;
    }
    // UE treats the first non-switch token as a map URL. Supply it before project option values.
    FString Cmd = FCommandLine::Get();
    if (!C.Map.IsEmpty()) Cmd = C.Map + TEXT(" ") + Cmd;
    if (!C.Options.IsEmpty() || Cmd!=FCommandLine::Get()) FCommandLine::Set(*(Cmd+C.Options));
    UE_LOG(LogTemp,Display,TEXT("RideMode %s lanes=%d stations=%d contact=%s"),*C.ModeName,C.World.HasDrills(),C.UseStations(),*C.World.ContactLayer);
    UE_LOG(LogTemp,Display,TEXT("RidgeOptions P1=%s/%s P2=%s/%s xyz_cm=%s yaw=%s window=%s"),
        *C.Rider[0],*C.Vehicle[0],*C.Rider[1],*C.Vehicle[1],C.Position.IsSet()?*C.Position.GetValue().ToString():TEXT("auto"),
        C.Yaw.IsSet()?*FString::SanitizeFloat(C.Yaw.GetValue()):TEXT("auto"),*C.Options);
    UE_LOG(LogTemp,Display,TEXT("RidgeLaunch scene=%s level=%s spawn=%s quick=%d hud=%d debug=%d page=%s record=%d replay=%s speed=%.2f km/h fps=%d terrain=%s trails=%s"),
        *C.Scene,*C.Map,*C.Spawn,C.Quick,C.Hud,C.Debug,*C.DebugPage,C.Record,*C.Replay,RideUnits::ToKmh(C.Speed),C.Fps,*C.World.Mountain,*C.World.Trails);
}
