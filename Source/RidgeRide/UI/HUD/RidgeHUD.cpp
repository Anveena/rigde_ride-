#include "RidgeHUD.h"
#include "Simulation/Common/RideUnits.h"
#include "RidgeHUDFrame.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Camera/PlayerCameraManager.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Framework/RidgeGameMode.h"
#include "Player/Input/RidgeViewport.h"

void ARidgeHUD::DrawHUD()
{
    Super::DrawHUD();
    APlayerController* Controller = GetOwningPlayerController();
    const ARidgeBike* Bike = Controller ? Cast<ARidgeBike>(Controller->GetPawn()) : nullptr;
    const UGameInstance* Instance = GetGameInstance();
    const URidgeViewport* Viewport = Instance ? Cast<URidgeViewport>(Instance->GetGameViewportClient()) : nullptr;
    if (!Canvas || !Bike || !Viewport || Viewport->IsFrontEndActive())
    {
        return;
    }

    const int32 Seat = Instance->GetLocalPlayers().IndexOfByKey(Controller->GetLocalPlayer());
    const auto* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (FRidgeLaunch::Get().Hud)
    {
        const int32 Players = Instance->GetLocalPlayers().Num();
        const FString Device = Viewport->DescribeSeat(Seat);
        const bool SplitLab = FRidgeLaunch::Get().Timing() && Players > 1;
        const float Width = FMath::Min(float(Canvas->ClipX) - 32.f, 560.f);
        const double ViewYaw = Controller->PlayerCameraManager
            ? Controller->PlayerCameraManager->GetCameraRotation().Yaw - Bike->GetBikeState().Yaw : 0.;
        static const auto* Debug = IConsoleManager::Get().FindConsoleVariable(TEXT("ridge.BikeDebug"));
        const FRidgeHUDFrame View{
            Bike, Bike->GetBikeState(), Mode, Seat, Players, Device, Device.StartsWith(TEXT("GAMEPAD")),
            Viewport->ShowTrailGuide(), SplitLab, Width, SplitLab ? SplitLabWidth(Canvas->ClipX) : Width,
            ViewYaw, Debug ? Debug->GetInt() : 0,
            Seat == 0 ? FLinearColor(.3f, .95f, .8f) : FLinearColor(1.f, .63f, .33f)
        };
        DrawRidePanels(View);
    }

    // Diagnostics stay on top and can be enabled without the normal HUD.
    if (Mode && Mode->ShowDebug) DrawDiagnostics(*Bike, *Mode, Seat);
}

void ARidgeHUD::DrawRidePanels(const FRidgeHUDFrame& View)
{
    DrawSpeed(View);
    if (RideSurface::HasGuide()) DrawRoute(View);
    DrawStamina(View);
    if (!View.State.IsDown()) DrawTrickStatus(View);
    DrawTelemetry(View);
    DrawFeedback(View);
    DrawTargetStatus(View);

    const auto& Launch = FRidgeLaunch::Get();
    if (Launch.Timing() && View.Mode && !View.State.IsDown()) DrawTiming(View);
    else if (Launch.Review()) DrawReview(View);
    else if (View.State.IsDown()) DrawRecovery(View);
    else DrawPracticeHints(View);

    DrawControls(View);
    DrawRideEffects(View);
}

const RidePractice::FLayout& FRidgeHUDFrame::Drill() const
{
    return RidePractice::Describe(Mode ? Mode->GetPracticeMode() : RidePractice::ELayout::Free);
}

FString FRidgeHUDFrame::Posture() const
{
    if (!State.bGrounded)
        return FString::Printf(TEXT("AIR   %.2f s   %.1f m"), Bike->AirTime(),
            FMath::Max(0., State.Position.Z - State.Support.Height) * .01);
    if (State.SnowRig())
    {
        if (State.Rig != ERideRig::Board) return TEXT("PARALLEL");
        return State.bGoofy ? TEXT("GOOFY") : TEXT("REGULAR");
    }
    if (State.bAtGate) return TEXT("READY   /   W TO START");
    if (State.bHillHold) return TEXT("HILL HOLD   /   STEER ACROSS");
    if (State.bTucked) return TEXT("TUCK");
    if (State.bSprinting) return TEXT("STANDING");
    return State.bDriving ? TEXT("SEATED") : TEXT("COAST");
}

void ARidgeHUD::DrawPanelLine(const FRidgeHUDFrame& View, const FString& Text, FLinearColor Ink, float Y)
{
    float Scale = 1.f;
    if (View.SplitLab && View.PanelWidth < 560.f)
    {
        float W, H;
        GetTextSize(Text, W, H, GEngine->GetSmallFont());
        if (W > View.PanelWidth - 24.f) Scale = (View.PanelWidth - 24.f) / W;
    }
    DrawText(Text, Ink, 28, Y, GEngine->GetSmallFont(), Scale);
}

void ARidgeHUD::DrawSpeed(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const FString Speed = FString::Printf(TEXT("RIDER %d   /   %02d km/h"), View.Seat + 1, FMath::RoundToInt32(RideUnits::ToKmh(State.Speed)));
    DrawRect(FLinearColor(.012f, .023f, .03f, .86f), 16.0f, 16.0f, View.Width, 62.0f);
    DrawRect(View.Color, 16.0f, 16.0f, 3.0f, 62.0f);
    DrawText(Speed, View.Color, 29.0f, 23.0f, GEngine->GetMediumFont(), 1.0f);
    const FBikeSimulation& Simulation = View.Bike->GetSimulation();
    if (Simulation.IsRewinding())
    {
        const double Left = Simulation.RewindSecondsLeft();
        const FString Rewind = Left > 0.
            ? FString::Printf(TEXT("<<  REWIND  %dx     %.1f s LEFT"), FBikeSimulation::RewindRate, Left)
            : TEXT("<<  LIMIT     RELEASE TO RIDE");
        DrawText(Rewind, View.Color, 29.f, 48.f, GEngine->GetMediumFont());
    }
    else
    {
        DrawText(State.SnowRig() ? TEXT("W / RT   PUSH      S / LT   BRAKE      SPACE / LB   POP") : View.Device, FLinearColor::White, 29.0f, 50.0f, GEngine->GetSmallFont(), 1.0f);
    }
}

void ARidgeHUD::DrawStamina(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const float Meter = FMath::Min(148.f,View.Width*.28f);
    const FString Posture = View.Posture();
    DrawText(FString::Printf(TEXT("%s    /    %s"),RideStyle::RigName(State.Rig),*Posture),View.Color,
        198,23,GEngine->GetSmallFont());
    DrawRect(FLinearColor(.012f,.023f,.03f,.9f),16,84,View.Width,31);
    DrawText(FString::Printf(TEXT("STAMINA  %d"),FMath::RoundToInt32(State.Energy*100)),FLinearColor::White,
        29,91,GEngine->GetSmallFont());
    DrawRect(FLinearColor(.16f,.22f,.26f),129,96,Meter,7);
    DrawRect(State.Energy < .2 ? View.Accent : View.Color,129,96,Meter*State.Energy,7);
    const FString Status = State.bMixedCourse ? FString::Printf(TEXT("%s    SCORE %d"),State.bSnow ? TEXT("SNOW") : TEXT("DIRT"),State.TrickScore)
        : FString::Printf(TEXT("PTS %d   ATTACK %d   STABILITY %.0f"),State.TrickScore,State.CombatTier+1,State.Stability);
    DrawText(Status,FLinearColor::White,142+Meter,91,GEngine->GetSmallFont());
}

void ARidgeHUD::DrawTrickStatus(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto& Move = State.Move();
    const FString Air = State.SnowRecovery > 0. ? TEXT("FALL    /    RECOVERING") :
        State.RejectTime>0. ? TEXT("MISSED INPUT   /   CHECK CHORD OR METER") :
        State.InputChord ? RideStyle::Keys(State.InputChord,View.Pad) :
        State.TrickFrames ? FString::Printf(TEXT("%s   %s   %s %.2fs"),Move.Name,*RideStyle::Keys(Move.Code,View.Pad),
            State.bHolding ? TEXT("HOLD") : State.bExtended ? TEXT("STYLE") : TEXT("RETURN"),State.TrickTime) :
        State.RewardTime > 0. ? FString::Printf(TEXT("%s  x%d  +%d pts   +%.0f stamina"),Move.Name,
            State.LastCombo,State.LastPoints,State.LastRestore*100.) :
        State.ComboCount ? FString::Printf(TEXT("COMBO x%d   %d pts   /   LAND OR LINK"),State.ComboCount,State.PendingScore) :
        FString::Printf(TEXT("AIR   %s   /   STYLE %d/300"),View.Pad ? TEXT("LB LT RB RT + Y") : TEXT("J K U I + F"),State.Meter);
    DrawRect(FLinearColor(.014f,.025f,.044f,.89f),16,Canvas->ClipY-142,FMath::Min(View.PanelWidth,415.f),31);
    DrawPanelLine(View, Air,State.RewardTime > 0. ? View.Accent : View.Color,Canvas->ClipY-136);
}

void ARidgeHUD::DrawTelemetry(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    if (View.DebugLevel > 0)
    {
        DrawRect(FLinearColor(.012f,.023f,.03f,.86f),16,248,FMath::Min(500.f,View.Width),30);
        DrawText(FString::Printf(TEXT("SLOPE %+.1f deg (%+.1f%%)   ACCEL %+.2f m/s^2   CAP %.1f km/h"),
            FMath::RadiansToDegrees(FMath::Atan(State.Grade)),State.Grade * 100., RideUnits::ToMeters(State.Acceleration), RideUnits::ToKmh(State.SpeedCap)),View.Color,29,254,GEngine->GetSmallFont());
        if (State.SnowRig())
        {
            DrawRect(FLinearColor(.012f,.023f,.03f,.86f),16,157,FMath::Min(410.f,View.Width),32);
            DrawText(FString::Printf(TEXT("EDGE %+.1f deg    BASE Z   %.1f / %.1f cm"),State.Lean,State.BoardHeight[0],State.BoardHeight[1]),
                FLinearColor::White,29,164,GEngine->GetSmallFont());
        }
        else
        {
            const auto& Contact = State.Support;
            DrawRect(FLinearColor(.012f, .023f, .03f, .86f), 16, 148, FMath::Min(410.f, View.Width), 60);
            DrawText(FString::Printf(TEXT("GAP cm   FRONT %.2f   REAR %.2f   PITCH %.1f deg"),
                Contact.FrontGap, Contact.RearGap, Contact.Pitch), View.Color, 29, 155, GEngine->GetSmallFont());
            DrawText(FString::Printf(TEXT("SHIFT %+.2f   DRAG %.1f cm/s^2   %s"),
                State.WeightShift, State.Drag, State.bGrounded ? TEXT("GROUND") : TEXT("AIR")),
                FLinearColor::White, 29, 180, GEngine->GetSmallFont());
            DrawRect(FLinearColor(.012f,.023f,.03f,.86f),16,208,FMath::Min(410.f,View.Width),26);
            DrawText(FString::Printf(TEXT("CRANK %.0f rpm    DRIVE %.2f m"),State.Cadence,State.DrivenDistance*.01),
                FLinearColor::White,29,212,GEngine->GetSmallFont());
        }
    }
    if (View.DebugLevel && State.Impact.Step > 0)
    {
        const auto& I = State.Impact;
        DrawRect(FLinearColor(.01f,.02f,.03f,.86f),16,283,FMath::Min(460.f,View.Width),26);
        DrawText(FString::Printf(TEXT("IMPACT %+.1f deg    NORMAL %.1f km/h    LIFT %.1f deg"),
            I.SlopeAngle,RideUnits::ToKmh(I.NormalSpeed),I.Peak),View.Color,29,287,GEngine->GetSmallFont());
    }
    if (State.JumpCharge > 0.0)
    {
        DrawRect(View.Color, 16.0f, 113.0f, 180.0f * State.JumpCharge, 4.0f);
    }
}

void ARidgeHUD::DrawFeedback(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const bool bWarning = !View.Bike->GetSimulation().IsRewinding() && View.Mode && View.Mode->IsThreatened(View.Bike);
    FString Feedback;
    const auto& Impact = State.Impact;
    if (State.IsDown()) Feedback = Impact.Kind == EImpact::Ejection ? TEXT("HARD CRASH") : TEXT("RECOVERING");
    else if (Impact.Pivoting()) Feedback = TEXT("REAR LIFT");
    else if (Impact.Remaining > 0.) Feedback = Impact.Kind == EImpact::Scrape ? TEXT("GLANCING CONTACT") : TEXT("BUMP");
    else if (bWarning) Feedback = TEXT("INCOMING ATTACK");
    else if (State.AttackSide) Feedback = State.AttackSide < 0 ? TEXT("LEFT ...") : TEXT("RIGHT ...");
    else if (State.FeedbackTime > 0) Feedback = State.bHitConfirmed ? TEXT("HIT") : TEXT("MISS");
    else if (FMath::Abs(State.Reaction) > .05 && State.ContactTime <= 0) Feedback = TEXT("STAGGER");
    else if (State.ContactTime > 0) Feedback = TEXT("CONTACT");
    if (!Feedback.IsEmpty())
    {
        DrawRect(FLinearColor(.05f, .02f, .01f, .85f), 16, 118, 200, 26);
        DrawText(Feedback, FLinearColor(1.f, .52f, .18f), 29, 120, GEngine->GetMediumFont());
    }
}

void ARidgeHUD::DrawTargetStatus(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto& Toss = State.Toss;
    if (Toss.Phase != ETossPhase::Idle || View.Drill().Group == RidePractice::EGroup::Range)
    {
        const FLinearColor Gold(1.f, .74f, .16f);
        FString Label;
        switch (Toss.Phase)
        {
        case ETossPhase::Locked: Label = TEXT("LOCKED"); break;
        case ETossPhase::Flying: Label = TEXT("IN FLIGHT"); break;
        case ETossPhase::Hit: Label = TEXT("HELMET HIT"); break;
        case ETossPhase::Blocked: Label = TEXT("BLOCKED"); break;
        case ETossPhase::OutOfRange: Label = Toss.Range > 0 ? TEXT("OUT OF RANGE") : TEXT("NO TARGET"); break;
        case ETossPhase::Lost: Label = TEXT("CANCELLED"); break;
        default: Label = TEXT("AUTO   /   NEAREST RIDER"); break;
        }
        if (Toss.Target != INDEX_NONE) Label += FString::Printf(TEXT("   R%d"), Toss.Target + 1);
        if (Toss.Range > 0) Label += FString::Printf(TEXT("   %.1f m"), Toss.Range / 100.);
        Label += FString::Printf(TEXT("   /   %.0f m"), FBikeInteractions::TossRange / 100.);
        const float LineY = View.DebugLevel > 0 ? 315 : 150;
        DrawRect(FLinearColor(.015f,.023f,.034f,.9f), 16, LineY, FMath::Min(View.Width, 420.f), 30);
        DrawText(Label, Gold, 29, LineY + 5, GEngine->GetSmallFont());
        if (Toss.Active() || Toss.Phase == ETossPhase::Blocked || Toss.Phase == ETossPhase::Hit)
        {
            const FVector Marker = Project(Toss.Phase == ETossPhase::Blocked ? Toss.Location : Toss.Marker, true);
            if (Marker.Z > 0)
            {
                const float X = Marker.X, Y = Marker.Y;
                for (float Side : {-1.f, 1.f})
                {
                    for (float Height : {-1.f, 1.f})
                    {
                        DrawLine(X + 15*Side, Y + 15*Height, X + 7*Side, Y + 15*Height, Gold, 2);
                        DrawLine(X + 15*Side, Y + 15*Height, X + 15*Side, Y + 7*Height, Gold, 2);
                    }
                }
                if (Toss.Active())
                {
                    DrawRect(FLinearColor(.015f,.023f,.034f,.9f), X - 17, Y - 40, 34, 21);
                    DrawText(FString::Printf(TEXT("R%d"), Toss.Target + 1), Gold, X - 9, Y - 38, GEngine->GetSmallFont());
                }
            }
        }
    }
}

void ARidgeHUD::DrawRideEffects(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    if (State.LandingBoost > 0. && !State.IsDown())
    {
        // Two converging rows stay in the owning player's viewport.
        const float Fade = FMath::Min(1.f,float(State.LandingBoost)*5.f);
        const float Wave = FMath::Frac(float(State.LandingBoost)*3.f);
        const float Span = FMath::Min(Canvas->ClipX,Canvas->ClipY);
        for (int32 I=0; I<6; ++I)
        {
            const float T = (I+Wave)/6.f;
            const float Y = Canvas->ClipY * (.55f + .235f*T);
            const float Size = Span * (.012f + .030f*T);
            const float Alpha = Fade * FMath::Min(1.f, FMath::Min(T,1.f-T)*6.f);
            for (float Side : {-1.f,1.f})
            {
                const float X = Canvas->ClipX*.5f + Side*Span*(.115f + .145f*T);
                for (float Arm : {-1.f,1.f})
                {
                    const float End = X + (Side*.6f + Arm)*Size;
                    DrawLine(X,Y,End,Y+Size*.8f,FLinearColor(.005f,.19f,.045f,.6f*Alpha),Size*.49f);
                    DrawLine(X,Y,End,Y+Size*.8f,FLinearColor(.26f,1.f,.10f,Alpha),Size*.26f);
                }
            }
        }
        DrawRect(FLinearColor(.01f,.09f,.045f,.88f*Fade),Canvas->ClipX*.5f-89,Canvas->ClipY*.23f,178,26);
        DrawText(TEXT("CLEAN LANDING   +BOOST"), FLinearColor(.47f,1.f,.30f,Fade),
            Canvas->ClipX*.5f-76,Canvas->ClipY*.23f+5,GEngine->GetSmallFont());
    }
    if (State.bMixedCourse && View.Bike->SwapAge() < .46 && !State.IsDown() && State.SnowRecovery <= 0.)
    {
        const FVector Anchor = Project(View.Bike->GetActorLocation() + FVector(0,0,28),true);
        if (Anchor.Z > 0.) DrawGearBurst(FVector2D(Anchor.X,Anchor.Y),View.Bike->SwapAge()/.46);
    }
}
