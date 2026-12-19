#include "RidgeHUD.h"
#include "Simulation/Common/RideUnits.h"
#include "RidgeHUDFrame.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Framework/RidgeGameMode.h"

using RidePractice::EGroup;
using RidePractice::ELayout;

void ARidgeHUD::DrawTiming(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const bool Solo = View.Players == 1;
    const auto& Lab = View.Mode->GetLab();
    const auto& Run = View.Bike->LabRun;
    const auto& Drill = View.Drill();
    const ELayout Layout = Drill.Id;
    const double Distance = (State.Position.X - Lab.StartX()) * .01;
    FString Name = Drill.Title;
    if (Drill.Group == EGroup::Range) Name = TEXT("TOSS / ") + Name;
    FString Detail = TEXT("W / RT  PEDAL     SPACE / LB  JUMP     F8  DETAIL");
    const auto& Config=FRidgeLaunch::Get();
    const bool Portable = !RideSurface::Course().HasDrills() || !Config.LabTools();
    if (Portable && Layout == ELayout::Free)
    {
        Name=FString::Printf(TEXT("%s    %.1f m"), Config.LabTools()? TEXT("PHYSICS"):TEXT("SPEED"),RideUnits::ToMeters(Run.Distance));
        Detail=FString::Printf(TEXT("0-60  %.2fs     100m  %.2fs     %.0fm  %.2fs"),
            Run.ToSixty,Run.Hundred,RideUnits::ToMeters(Lab.TimedLength()),Run.Finish);
    }
    else if (Lab.Straight >= 0)
    {
        Name = FString::Printf(TEXT("SPRINT %+.0f%%    %.0f m"), RideSurface::Course().Straights[Lab.Straight].Y*100., Distance);
        auto Seconds = [](double Time) { return Time ? FString::Printf(TEXT("%.2fs"),Time) : FString(TEXT("--")); };
        Detail = FString::Printf(TEXT("0-60 km/h   %s       100 m   %s       %.0f m   %s"),
            *Seconds(Run.ToSixty), *Seconds(Run.Hundred), RideUnits::ToMeters(Lab.TimedLength()), *Seconds(Run.Finish));
    }
    else if (Lab.Jump >= 0)
    {
        int32 Index;
        const double Metres=RideSurface::Course().RampDistance(State.Position.X,Index);
        Name = FString::Printf(TEXT("JUMP %d    %.1f m %s LIP"), Index+1, FMath::Abs(Metres),
            Metres >= 0. ? TEXT("TO") : TEXT("PAST"));
        Detail = Run.Air ? FString::Printf(TEXT("LAST AIR   %.2fs      CLEARANCE   %.2f m      %s"),
            Run.Air,Run.Height,Run.Failed ? TEXT("FALL") : TEXT("LANDED")) :
            FString::Printf(TEXT("HOLD %s     CROSS ORANGE LIP     TAP %s IN AIR"),
                View.Pad ? TEXT("RT") : TEXT("W"), *RideStyle::Keys(1, View.Pad));
    }
    else if (Drill.Group == EGroup::Contact || Drill.Group == EGroup::Range)
    {
        if (Drill.SideStrike())
        {
            const bool Right = Drill.StrikeRight(View.Seat);
            Name = View.Pad ? (Right ? TEXT("RIGHT / B") : TEXT("LEFT / X")) : RidePractice::Describe(Right ? ELayout::StrikeRight : ELayout::StrikeLeft).Title;
        }
        const TCHAR* Action = Drill.Group == EGroup::Range ? (View.Pad ? TEXT("RB  TOSS") : TEXT("C  TOSS")) :
            Layout == ELayout::BikeContact ? (View.Seat == 0 ? TEXT("PEDAL TO CONTACT") : TEXT("HOLD POSITION")) :
            (View.Pad ? TEXT("X / B  STRIKE") : TEXT("Z / X  STRIKE"));
        Detail = FString::Printf(TEXT("%s%s      HITS TAKEN %d     CONTACTS %d"), Action,
            Solo && Layout != ELayout::BikeContact ? TEXT("    F7  PARTNER") : TEXT(""), State.Hits, State.Contacts);
    }
    else if (Layout == ELayout::Obstacle || Drill.Group == EGroup::Impact)
    {
        Detail = FString::Printf(TEXT("W / RT  PEDAL      NORMAL   %.1f km/h      LIFT   %.1f deg"),
            RideUnits::ToKmh(State.Impact.NormalSpeed),State.Impact.Peak);
    }
    const float Y = Canvas->ClipY - 108;
    DrawRect(FLinearColor(.008f,.022f,.036f,.94f),16,Y,View.PanelWidth,98);
    DrawRect(View.Accent,16,Y,3,98);
    const bool Compact = View.SplitLab && View.PanelWidth < 460.f;
    const TCHAR* Retry = View.Pad ? TEXT("VIEW") : TEXT("R");
    const FString Settings = !Config.LabTools() ? TEXT("SPEED TEST") : FString::Printf(TEXT("[  G %.1fx     ]  DRAG %.1fx"),
        RidePractice::Gravity[Lab.GravityIndex],RidePractice::Drag[Lab.DragIndex]);
    if (Compact)
    {
        DrawPanelLine(View, FString::Printf(TEXT("%s    %s RETRY"), *Name, Retry),View.Color,Y+1);
        DrawPanelLine(View, Settings,View.Color,Y+17);
    }
    else
    {
        DrawPanelLine(View, FString::Printf(TEXT("LAB   /   %s      %s     %s  RETRY"),*Name,*Settings,Retry),View.Color,Y+5);
    }
    DrawPanelLine(View, FString::Printf(TEXT("%+.1f%%   %+.2f m/s²   CAP %.1f   PEAK %.1f km/h"),
        State.Grade*100.,RideUnits::ToMeters(State.Acceleration),RideUnits::ToKmh(State.SpeedCap),Run.Peak),FLinearColor::White,Y+(Compact ? 33 : 28));
    DrawPanelLine(View, Detail,View.Accent,Y+(Compact ? 49 : 51));
    if (Portable)
        DrawPanelLine(View, Config.LabTools() ? TEXT("F3 TIER    F4 IMPACT    F9 CONTACT    BACKSPACE RESET") : TEXT("HORIZONTAL DISTANCE    /    TIME IN SECONDS"),FLinearColor::White,Y+74);
    else if (Compact)
    {
        DrawPanelLine(View, TEXT("F1 SPEED   F2 AIR   F3 TIER   F4 IMPACT"),FLinearColor::White,Y+65);
        DrawPanelLine(View, TEXT("F5 FALL   F6 TOSS   F9 VS"),FLinearColor::White,Y+81);
    }
    else
    {
        DrawPanelLine(View, TEXT("F1 SPEED   F2 AIR   F3 TIER   F4 IMPACT   F5 FALL   F6 TOSS   F9 VS"),
            FLinearColor::White,Y+74);
    }
}

void ARidgeHUD::DrawReview(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto& R=View.Bike->Review;
    const TCHAR* Angles[]={TEXT("CHASE"),TEXT("REAR 3/4"),TEXT("SIDE"),TEXT("FRONT 3/4"),TEXT("TOP")};
    const float Y=Canvas->ClipY-106, W=FMath::Min(View.Width,526.f);
    const FLinearColor Panel(.008f,.022f,.036f,.91f);
    DrawRect(Panel,16,Y,W,94);
    if (R.Playing)
    {
        const int32 Diff=R.Frame()-R.Last.Contact;
        DrawText(FString::Printf(TEXT("%s   /   %s    FRAME %+d    %+.3f s   /   TOUCHDOWN"),
            R.Paused ? TEXT("PAUSE") : TEXT("REPLAY  0.25x"),Angles[R.Camera],Diff,Diff*FBikeSimulation::Step),
            View.Color,28,Y+5,GEngine->GetSmallFont());
        const float Scale=(W-26)/FMath::Max(1,R.Last.Frames.Num()-1);
        DrawRect(FLinearColor(.12f, .18f, .22f),29,Y+29,W-26,4);
        DrawRect(View.Color,29,Y+29,Scale*R.Frame(),4);
        DrawRect(View.Accent,29+Scale*R.Last.Contact,Y+25,2,12);
        DrawRect(FLinearColor::White,28+Scale*R.Frame(),Y+25,3,12);
        DrawText(View.Pad ? TEXT("A  PAUSE     LB / RB  STEP     Y  BEFORE LAND     X  VIEW     B  EXIT") :
            TEXT("SPACE  PAUSE     , / .  STEP     END  BEFORE LAND     F3  VIEW     TAB  EXIT"),
            FLinearColor::White,28,Y+42,GEngine->GetSmallFont());
        DrawText(FString::Printf(TEXT("PITCH %+.1f     ROLL %+.1f     SPIN %+.1f     RETURN %.2fs"),
            FMath::UnwindDegrees(State.Support.Pitch+State.Flip),FMath::UnwindDegrees(State.Support.Roll+State.TrickPose),
            FMath::UnwindDegrees(State.Turn),State.TrickTime),View.Color,28,Y+66,GEngine->GetSmallFont());
    }
    else if (RideSurface::Course().Stations.IsEmpty())
    {
        DrawText(FString::Printf(TEXT("TRICK PRACTICE    /    %s    /    %d PTS"), Angles[R.Camera], State.TrickScore),View.Color,28,Y+5,GEngine->GetSmallFont());
        DrawText(View.Pad ? TEXT("MENU  REPLAY    UP  SWAP") : TEXT("TAB  REPLAY    F3  VIEW    V  SWAP"),View.Accent,28,Y+30,GEngine->GetSmallFont());
        DrawText(FString::Printf(TEXT("LAST JUMP    %.2f m"),R.Last.Peak*.01),View.Color,28,Y+56,GEngine->GetSmallFont());
    }
    else
    {
        const auto& Course=RideSurface::Course();
        const auto& Stations=Course.Stations;
        int32 Next=0;
        while (Next<Stations.Num() && State.Position.X>=Stations[Next].Y) ++Next;
        const bool Runout=Next==Stations.Num();
        const FString Name=Runout ? FString(TEXT("RUNOUT")) :
            FString::Printf(TEXT("JUMP %d / %d"),Next+1,Stations.Num());
        const double Distance=FMath::Max(0.,(Runout ? Course.FinishX : Stations[Next].Y)-State.Position.X);
        DrawText(FString::Printf(TEXT("TRICKS    /    %s    %.0f m     /     %s"),*Name,Distance*.01,Angles[R.Camera]),
            View.Color,28,Y+5,GEngine->GetSmallFont());
        const float Scale=(W-26)/Course.FinishX;
        DrawRect(FLinearColor(.12f, .18f, .22f),29,Y+29,W-26,4);
        DrawRect(View.Color,29,Y+29,FMath::Clamp(float(State.Position.X*Scale),0.f,W-26),4);
        for (const auto& Point : Stations) DrawRect(View.Accent,29+Point.Y*Scale,Y+26,3,10);
        const auto& C=R.Last;
        FString Info=TEXT("CROSS THE ORANGE LIPS");
        if (C.Contact)
        {
            const auto& Land=C.Frames[C.Contact];
            Info=FString::Printf(TEXT("LAST    %.2f s    %.2f m    %s    +%d pts     %s"),
                (C.Contact-1)*FBikeSimulation::Step,C.Peak*.01,C.Failed ? TEXT("FALL") :
                Land.PerfectStep==Land.LandingStep ? TEXT("PERFECT") : TEXT("LANDED"),
                Land.TrickScore-C.Frames[0].TrickScore,View.Pad ? TEXT("MENU  REPLAY") : TEXT("TAB  REPLAY"));
        }
        DrawText(Info,View.Accent,28,Y+42,GEngine->GetSmallFont());
        DrawText(View.Pad ? TEXT("X  STATION    VIEW  RETRY    UP  SWAP    MENU  REPLAY") :
            TEXT("F2  STATION    R  RETRY    V  SWAP    TAB  REPLAY    F3  VIEW"),
            FLinearColor::White,28,Y+66,GEngine->GetSmallFont());
    }
}

void ARidgeHUD::DrawRecovery(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto& R = State.Recovery;
    const FVector Local = FRotator(0,State.Yaw,0).UnrotateVector(State.Position - R.Rider);
    FString Prompt;
    switch (R.Phase)
    {
    case ERecovery::Falling: Prompt = R.Cause == EFallCause::Obstacle ? TEXT("IMPACT") : TEXT("DOWN"); break;
    case ERecovery::Rising: Prompt = TEXT("GETTING UP"); break;
    case ERecovery::Running:
        Prompt = FString::Printf(TEXT("RUN TO BIKE   %.1f m   %s %s   /   LEFT STICK"),
            (R.bSteep ? Local.Size() : Local.Size2D()) * .01, Local.X > 50 ? TEXT("W") : Local.X < -50 ? TEXT("S") : TEXT(""),
            Local.Y > 100 ? TEXT("D") : Local.Y < -100 ? TEXT("A") : TEXT(""));
        break;
    case ERecovery::Lifting: Prompt = R.Cause == EFallCause::Helmet ? TEXT("ONE-HANDED PICKUP") : TEXT("LIFTING BIKE"); break;
    default: Prompt = TEXT("REMOUNTING"); break;
    }
    DrawRect(FLinearColor(.01f,.02f,.03f,.9f),16,Canvas->ClipY-104,FMath::Min(View.Width,440.f),32);
    DrawText(Prompt, View.Color, 28, Canvas->ClipY-97,GEngine->GetSmallFont());
    if (R.Phase == ERecovery::Running)
    {
        const FVector Tag = Project(State.Position + FVector(0,0,100), true);
        if (Tag.Z > 0)
        {
            DrawRect(FLinearColor(.01f,.02f,.03f,.92f),Tag.X-26,Tag.Y-12,52,24);
            DrawText(TEXT("BIKE"),View.Color,Tag.X-17,Tag.Y-10,GEngine->GetSmallFont());
        }
    }
}

void ARidgeHUD::DrawPracticeHints(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto& Drill = View.Drill();
    const auto Step = RidePractice::Progress(Drill);
    if (State.bMixedCourse)
    {
        DrawRect(FLinearColor(.014f,.025f,.044f,.83f),16,Canvas->ClipY-106,FMath::Min(View.Width,415.f),92);
        DrawText(State.SnowRecovery > 0. ? TEXT("RECOVER BEFORE SWITCHING") :
            !State.CanSwap() ? TEXT("LAND TRICK TO SWITCH") :
            TEXT("F2   NEXT RUN     V / D-PAD UP   SWAP IN PLACE"),View.Color,
            28,Canvas->ClipY-97,GEngine->GetSmallFont());
    }
    else if (Drill.Group == EGroup::Impact)
    {
        DrawText(FString::Printf(TEXT("F4   %d/%d   %s     W / RT"), Step.Index, Step.Total, Drill.Title),
            View.Color, 28, Canvas->ClipY-97, GEngine->GetSmallFont());
    }
    else if (Drill.Group == EGroup::Recovery)
    {
        DrawText(Drill.Id == ELayout::Obstacle ? TEXT("F5   OBSTACLE     W / RT") : TEXT("F5   NEXT RECOVERY"),
            View.Color,28,Canvas->ClipY-97,GEngine->GetSmallFont());
    }
    else if (Drill.Group == EGroup::Range)
    {
        DrawRect(FLinearColor(.01f,.02f,.03f,.9f), 16, Canvas->ClipY - 104, FMath::Min(View.Width, 440.f), 32);
        DrawText(FString::Printf(TEXT("F6  %d/%d   %s      C / RB    THROW"), Step.Index, Step.Total, Drill.Title),
            View.Color, 28, Canvas->ClipY - 97, GEngine->GetSmallFont());
    }
    else if (Drill.Group == EGroup::Contact)
    {
        const bool bRight = Drill.StrikeRight(View.Seat);
        const TCHAR* Action = Drill.Id == ELayout::BikeContact ? (View.Seat == 0 ? TEXT("PEDAL TO CONTACT") : TEXT("HOLD POSITION"))
            : (bRight ? TEXT("RIGHT  X / RB") : TEXT("LEFT  Z / LB"));
        DrawRect(FLinearColor(.01f, .02f, .03f, .85f), 16, Canvas->ClipY - 104, FMath::Min(View.Width, 440.f), 32);
        DrawText(FString::Printf(TEXT("F9  %d/%d    %s    TAKEN %d   CONTACTS %d"), Step.Index, Step.Total, Action,
            State.Hits, State.Contacts), View.Color, 28, Canvas->ClipY - 97, GEngine->GetSmallFont());
    }
}

void ARidgeHUD::DrawControls(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    if (!FRidgeLaunch::Get().Review() && State.bMixedCourse)
    {
        DrawText(State.Rig == ERideRig::Board ? TEXT("G / R3   SWITCH STANCE AT REST     F8   SIDE VIEW") :
            TEXT("HOLD JUMP, RELEASE, THEN TRICK    /    R   RESET"),FLinearColor::White,28,Canvas->ClipY-63,GEngine->GetSmallFont());
    }
    else if (!FRidgeLaunch::Get().Timing() && !FRidgeLaunch::Get().Review() && !View.Bike->GetSelectedRiderName().IsEmpty())
    {
        DrawText(View.Bike->GetSelectedRiderName() + TEXT("  /  ") + View.Bike->GetActiveEquipmentName()
                + (State.ReserveRig != ERideRig::Bike ? TEXT("    V / D-Pad ↑  切换") : TEXT("")),
            FLinearColor::White, 26.0f, Canvas->ClipY - 63.0f, GEngine->GetSmallFont(), 1.0f);
    }

    if (FRidgeLaunch::Get().StartGate && State.bAtGate)
    {
        DrawRect(FLinearColor(.012f,.023f,.03f,.84f),16,Canvas->ClipY-42,415,30);
        DrawText(TEXT("A / D  steer     S  brake     DOWN  rewind     R  restart"),View.Color,28,Canvas->ClipY-35,GEngine->GetSmallFont());
    }
    else if (!FRidgeLaunch::Get().Timing() && !FRidgeLaunch::Get().Review() && View.Seat == 0 && View.Players == 1)
    {
        const auto& Drill = View.Drill();
        const FString JoinHint = State.bMixedCourse ? TEXT("BIKE   /   SNOWBOARD   /   SKIS   /   EXIT") : Drill.Group == EGroup::Impact ? TEXT("F4   Next impact     F8   Telemetry / Side")
            : Drill.Group == EGroup::Recovery ? TEXT("F5   Fall / Helmet / Obstacle / Exit")
            : Drill.Group == EGroup::Range ? TEXT("F7   Partner throws      F6   Next setup")
            : Drill.SideStrike()
            ? TEXT("F7   Partner attacks      F9   Next setup")
            : FRidgeLaunch::Get().Mode==ERideMode::ContactPractice ? TEXT("F4  IMPACT    F5  FALL    F6  TOSS    F9  CONTACT    F7  PARTNER")
            : RideSurface::Course().HasDrills() ? TEXT("RIDER 2   Menu/Options on a free gamepad     F2   Snow     F4   Impacts     F9   Contact")
            : TEXT("RIDER 2   Menu/Options on a free gamepad");
        DrawText(JoinHint, FLinearColor::White, 26.0f, Canvas->ClipY - 34.0f, GEngine->GetSmallFont(), 1.0f);
    }
}
