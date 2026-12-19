#include "LoadoutCanvas.h"
#include "Engine/Texture2D.h"
#include "GenericPlatform/InputDeviceRegistry.h"
#include "Player/Input/RidgeViewport.h"
#include "UI/Selection/RidgeModelPreview.h"
#include "Widgets/SLeafWidget.h"

namespace Loadout
{
    EDevice DeviceFor(FInputDeviceId Pad)
    {
        if (!Pad.IsValid()) return EDevice::Mouse;
        if (const auto Descriptor = FInputDeviceRegistry::FindDescriptor(Pad))
        {
            const FString Type =
                Descriptor->InputDeviceName.ToString() + Descriptor->HardwareDeviceIdentifier.ToString();
            for (const TCHAR* Id :
                 {TEXT("DualSense"), TEXT("DualShock"), TEXT("PlayStation"), TEXT("PS4"), TEXT("PS5")})
            {
                if (Type.Contains(Id)) return EDevice::PS;
            }
        }
        return EDevice::Xbox;
    }
} // namespace Loadout

class SRidgeLoadout : public SLeafWidget
{
  public:
    SLATE_BEGIN_ARGS(SRidgeLoadout)
    {
    }
    SLATE_END_ARGS()

    void Construct(const FArguments&, URidgeViewport* Menu, const FSlateBrush* InLive, const FSlateBrush* InAtlas)
    {
        View = Menu;
        Live = InLive;
        Atlas = InAtlas;
        if (Menu->GetSelection(0).CardFocus != INDEX_NONE || Menu->GetSelection(1).CardFocus != INDEX_NONE)
            Sheet.Reset(LoadObject<UTexture2D>(
                nullptr, TEXT("/Game/RidgeRide/UI/Selection/Turntables/T_LoadoutCards.T_LoadoutCards")));
    }

    FVector2D ComputeDesiredSize(float) const override
    {
        return FVector2D(1920, 1080);
    }

    int32 OnPaint(const FPaintArgs&, const FGeometry& Geo, const FSlateRect&, FSlateWindowElementList& List,
                  int32 Layer, const FWidgetStyle&, bool) const override
    {
        using namespace Loadout;
        if (!View.IsValid()) return Layer;
        Loadout::FCanvas C{Geo, List, Layer};
        const bool Split = View->IsDualRide();
        C.Fade({0, 0}, {1920, 1080}, RGB(0x15171c), RGB(0x434043));
        for (int32 Seat = 0; Seat < (Split ? 2 : 1); ++Seat)
        {
            if (!View->IsSeatConnected(Seat) || View->GetSelection(Seat).CardFocus != INDEX_NONE) continue;
            const auto& Selection = View->GetSelection(Seat);
            const bool Rider = Selection.Stage == ERidgeSelectionStage::Rider;
            const int32 Index = Seat * 2 + (Rider ? 0 : 1);
            const bool Bike = !Rider && Selection.Rig == ERideRig::Bike;
            const bool Skis = Selection.Rig == ERideRig::Skis;
            const float Mid = Bike ? (Seat ? 1200 : 698) : Skis ? (Seat ? 1305 : 715) : (Seat ? 1222 : 677);
            const V Center = Split ? V(Mid, 540) : V(1220, 540);
            const V ClipStart(Seat * 960, 0);
            const V ClipSize(Split ? 960 : 1920, 1080);
            List.PushClip(FSlateClippingZone(C.At(ClipStart, ClipSize)));
            if (View->GetLivePreview(Seat, Rider))
            {
                Draw::MakeBox(List, C.Layer++, C.At(Center - V(720, 540), V(1440, 1080)), Live + Index,
                              ESlateDrawEffect::InvertAlpha, White);
            }
            else if (View->GetPreviewTexture(Seat, Rider))
            {
                const V ImageSize = V(Atlas[Index].ImageSize) * (Split ? 1.5f : 2.8f);
                Draw::MakeBox(List, C.Layer++, C.At(Center - ImageSize * .5f, ImageSize), Atlas + Index, Normal, White);
            }
            List.PopClip();
        }
        const Color Dark = RGB(0x0d0e12, 1.f);
        const Color Clear = Dark.CopyWithNewOpacity(0);
        if (Split)
        {
            C.Fade({922, 0}, {38, 1080}, Clear, RGB(0x060709, .73f), true);
            C.Fade({960, 0}, {38, 1080}, RGB(0x060709, .73f), Clear, true);
            C.Box({959, 0}, {2, 1080}, RGB(0x08090b));
            C.Fade({0, 0}, {630, 1080}, Dark, Clear, true);
            C.Fade({1290, 0}, {630, 1080}, Clear, Dark, true);
        }
        else
        {
            C.Box({0, 0}, {504, 1080}, Dark);
            C.Fade({504, 0}, {514, 1080}, Dark, Clear, true);
        }
        C.Fade({0, 812}, {1920, 268}, Clear, RGB(0x08090e, .54f));
        PaintSeat(C, 0);
        if (Split)
        {
            PaintSeat(C, 1);
            if (View->GetSelection(0).CardFocus != INDEX_NONE || View->GetSelection(1).CardFocus != INDEX_NONE)
                return C.Layer;
            const auto A = View->GetSelection(0).Stage;
            const auto B = View->GetSelection(1).Stage;
            const bool Same = A == B && View->IsSeatConnected(0) && View->IsSeatConnected(1);
            C.Text({960, 78},
                   !Same                              ? TEXT("赛前准备")
                   : A == ERidgeSelectionStage::Rider ? TEXT("选择骑手")
                   : A == ERidgeSelectionStage::Bike  ? TEXT("选择自行车")
                   : A == ERidgeSelectionStage::Snow  ? TEXT("选择雪具")
                                                      : TEXT("已就绪"),
                   37);
        }
        if (!View->StartError.IsEmpty()) C.Text({960, 1028}, View->StartError.ToString(), 18, Orange);
        return C.Layer;
    }

    struct FCardStrip
    {
        int32 Visible;
        float Mid;
        float Step;

        FCardStrip(bool Split, int32 Seat, int32 Count)
            : Visible(FMath::Min(Count, Split ? 3 : 5)), Mid(Split ? 480 + Seat * 960 : 960), Step(Split ? 276 : 342)
        {
        }
        float X(int32 I) const
        {
            return Mid + (I - (Visible - 1) * .5f) * Step;
        }
        int32 Index(const FRidgeSelection& S, int32 I) const
        {
            return Visible == S.Count() ? I : (S.CardFocus + I - Visible / 2 + S.Count()) % S.Count();
        }
    };

    void PaintCards(Loadout::FCanvas& C, int32 Seat, Loadout::EDevice Device) const
    {
        using namespace Loadout;
        const auto& S = View->GetSelection(Seat);
        const bool Split = View->IsDualRide();
        const FCardStrip Strip(Split, Seat, S.Count());
        const float X = Strip.Mid;
        const float Width = Split ? 960 : 1920;
        const float Left = X - Width * .5f;
        const bool Rider = S.Stage == ERidgeSelectionStage::Rider;
        const bool Bike = !Rider && S.Rig == ERideRig::Bike;
        const FString Kind = Rider                     ? TEXT("骑手")
                             : Bike                    ? TEXT("自行车")
                             : S.Rig == ERideRig::Skis ? TEXT("双板")
                                                       : TEXT("单板");
        C.Box({Left, 0}, {Width, 1080}, RGB(0x090c12, .92f));
        C.Fade({Left, 120}, {Width, 420}, RGB(0x1c2534, .03f), RGB(0x293141, .78f));
        C.Fade({Left, 540}, {Width, 440}, RGB(0x293141, .78f), RGB(0x1c2534, 0.f));
        C.Text({X, 156}, Kind + TEXT("卡片"), Split ? 30 : 38);
        C.Text({X, 221}, FString::Printf(TEXT("%02d   /   %02d"), S.CardFocus + 1, S.Count()), 18, Orange);
        for (int32 I = 0; I < Strip.Visible; ++I)
        {
            FRidgeSelection Pick = S;
            Pick.SetIndex(Strip.Index(S, I));
            const auto Item = Pick.CurrentChoice();
            const bool Focus = Pick.Index() == S.CardFocus;
            const float W = Strip.Step - (Focus ? 8 : 32);
            const float H = W * .5625f;
            const float Mid = Strip.X(I);
            const V Top(Mid - W * .5f, 478 - H * .5f - 54 - (Focus ? 14 : 0));
            const V Size(W, H + 108);
            C.Box(Top + V(0, 10), Size, RGB(0x050508, .46f), 6);
            if (Focus) C.Box(Top - V(4, 4), Size + V(8, 8), Orange, 7);
            C.Box(Top, Size, RGB(0x13171e), 5);
            C.Fade(Top, V(W, H), RGB(Focus ? 0xffffff : 0x949ba4), RGB(Focus ? 0xc6cbd3 : 0x656b75));
            if (Sheet)
            {
                const int32 Slot = Pick.CardSlot();
                FSlateBrush Image;
                Image.DrawAs = ESlateBrushDrawType::Image;
                Image.SetResourceObject(Sheet.Get());
                const V UV(float(Slot % 8) / 8, float(Slot / 8) / 9);
                Image.SetUVRegion(FBox2f(UV, UV + V(1.f / 8, 1.f / 9)));
                Draw::MakeBox(C.List, C.Layer++, C.At(Top + V(6, 3.375f), V(W - 12, H - 6.75f)), &Image, Normal, White);
            }
            const V Base = Top + V(0, H);
            // Keep long model names legible even when the catalog is half a screen wide.
            const auto Font = FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 16);
            const auto Label = Focus ? White : Muted;
            int32 Break = INDEX_NONE;
            if (C.Fonts->Measure(Item.Name, Font).X > W - 30)
            {
                for (int32 J = 1; J < Item.Name.Len() - 1; ++J)
                    if (Item.Name[J] == ' ' && (Break == INDEX_NONE || FMath::Abs(2 * J - Item.Name.Len()) <
                                                                           FMath::Abs(2 * Break - Item.Name.Len())))
                        Break = J;
            }
            if (Break == INDEX_NONE)
                C.Text(Base + V(15, 27), Item.Name, 16, Label, 0, W - 30);
            else
            {
                C.Text(Base + V(15, 15), Item.Name.Left(Break), 14, Label, 0, W - 30);
                C.Text(Base + V(15, 37), Item.Name.Mid(Break + 1), 14, Label, 0, W - 30);
            }
            C.Text(Base + V(15, 72), FString::Printf(TEXT("%02d"), Pick.Index() + 1), 17, Muted, 0);
            if (Item.bDisplayOnly)
                C.Text(Base + V(W - 15, 72), TEXT("仅车架"), 16, Muted, 1);
            else
                C.Rank(Base + V(W - 111, 72), Item.Stats, .83f);
            C.Box(Base + V(0, 104), V(W, 4), Item.bDisplayOnly ? Muted : Item.Stats.Color());
        }
        C.Chevron({Left + 43, 468}, -1, Orange, 13);
        C.Chevron({Left + Width - 43, 468}, 1, Orange, 13);
        auto Pick = S;
        Pick.SetIndex(S.CardFocus);
        const auto Focused = Pick.CurrentChoice();
        C.Text({X, 735}, Focused.Name, Split ? 25 : 30, White, .5f, Width - 102);
        C.Text({X, 798},
               Rider ? FString::Printf(TEXT("滑行回体   %.0f%% / s"), Focused.CoastRate * 100) : Focused.Rating, 18,
               Muted);
        C.Pair({X - 270, 947}, Device, true);
        C.Text({X - 196, 947}, TEXT("选择"), 18, White, 0);
        C.Confirm({X - (Device == EDevice::Mouse ? 94 : 65), 947}, Device);
        C.BrowserKey({X + 222, 947}, Device, true);
        C.Text({X + 265, 947}, TEXT("返回"), 18, White, 0);
    }

    void ClickCards(FVector2D P, bool Split, FRidgeSelection& S)
    {
        const FCardStrip Strip(Split, 0, S.Count());
        const float X = Strip.Mid;
        if (P.Y > 900 && P.Y < 994)
        {
            if (FMath::Abs(P.X - X) < 112)
                View->AcceptCard(0);
            else if (P.X > X + 178 && P.X < X + 347)
                View->ToggleCards(0);
            else if (FMath::Abs(P.X - X + 270) < 62)
                View->MenuAdjust(0, P.X < X - 270 ? -1 : 1);
            return;
        }
        if (P.Y < 293 || P.Y > 635) return;
        if (P.X < 77 || P.X > 2 * X - 77)
        {
            View->MenuAdjust(0, P.X < X ? -1 : 1);
            return;
        }
        for (int32 I = 0; I < Strip.Visible; ++I)
        {
            if (FMath::Abs(P.X - Strip.X(I)) > Strip.Step * .5f - 5) continue;
            const int32 Index = Strip.Index(S, I);
            if (Index == S.CardFocus)
                View->AcceptCard(0);
            else
                S.CardFocus = Index;
            return;
        }
    }

    void PaintSeat(Loadout::FCanvas& C, int32 Seat) const
    {
        using namespace Loadout;
        const bool Split = View->IsDualRide();
        const float X = Split ? (Seat ? 1656 : 264) : 396;
        const auto& Selection = View->GetSelection(Seat);
        const auto Stage = Selection.Stage;
        const bool Rider = Stage == ERidgeSelectionStage::Rider;
        const bool Snow = Selection.Rig != ERideRig::Bike;
        const bool Ready = Stage == ERidgeSelectionStage::Ready;
        const bool Skis = Selection.Rig == ERideRig::Skis;
        const Color Player = Seat ? RGB(0x6fe2ef) : Orange;
        const EDevice Device = DeviceFor(View->Seats.Pad(Seat));
        const bool Mouse = Device == EDevice::Mouse;
        if (!View->IsSeatConnected(Seat))
        {
            C.Text({X, 325}, TEXT("等待加入"), 24, Player);
            C.Text({X, 397}, TEXT("手柄按 Menu / Options 加入"), 17);
            return;
        }
        if (Selection.CardFocus != INDEX_NONE)
        {
            PaintCards(C, Seat, Device);
            return;
        }
        const auto Body = GetRidgeChoice(true, Selection.Rider);
        const auto Item = Rider ? Body : Selection.EquipmentChoice();
        const auto Bike = GetBikeChoice(Selection.Bike);
        const FString Kind = Rider ? TEXT("骑手") : !Snow ? TEXT("自行车") : Skis ? TEXT("双板") : TEXT("单板");
        const FString Title = TEXT("选择") + Kind;
        const Color Nav = RGB(0xffb470, .85f);
        if (Split)
        {
            if (Rider)
                C.Text({X, 125}, Seat ? TEXT("玩家二") : TEXT("玩家一"), 24, Player);
            else
                C.NamedRank({X, 125}, Body, 24, .77f, 440, true, Player);
            if (Snow) C.NamedRank({X, 181}, Bike, 17, .7f, 447, true);
            if (Snow)
            {
                C.Text({X - 64, 318}, Kind, 24);
                C.Rank({X - 14, 318}, Item.Stats, 1);
                C.Text({X, 373}, Item.Name, 19, White, .5f, 445);
            }
            else
            {
                if (Stage != View->GetSelection(1 - Seat).Stage) C.Text({X, 282}, Title, 20, Player);
                C.NamedRank({X, 335}, Item, 23, .92f, 403, true);
            }
        }
        else
        {
            C.Stroke({{145, 119}, {161, 99}, {170, 111}, {183, 93}, {202, 119}}, Orange, 7);
            if (Rider)
                C.Text({225, 109}, TEXT("单人     /     比赛模式"), 18, White, 0);
            else
            {
                const float End = C.NamedRank({225, 109}, Body, 19, .76f, 375);
                if (Snow)
                {
                    C.Text({End + 32, 109}, TEXT("/"), 18, Muted);
                    C.NamedRank({End + 60, 109}, Bike, 18, .74f, 467);
                }
            }
            C.Text({140, 193}, Title, 49, White, 0);
            const float End = C.NamedRank({145, 287}, Item, 31, 1, 675);
            if (!Ready)
            {
                C.Chevron({96, 287}, -1, Nav, 12);
                C.Chevron({End + 46, 287}, 1, Nav, 12);
                NextArrowX = End + 46;
            }
        }
        const float InfoY = Split ? 421 : 337;
        if (Rider)
        {
            C.Text({X, InfoY}, FString::Printf(TEXT("滑行回体   %.0f%% / s"), Body.CoastRate * 100), 15, Muted);
        }
        else
        {
            C.Text({X, InfoY}, Item.Rating, 15, Snow ? Orange : Muted);
        }
        if (Split && !Ready)
        {
            const float Y = Snow ? 318 : 335;
            C.Chevron({X - 227, Y}, -1, Nav, 9);
            C.Chevron({X + 227, Y}, 1, Nav, 9);
        }
        if (!Item.bDisplayOnly)
        {
            C.Radar({X, Split ? 651.f : 619.f}, Item.Stats,
                    Rider   ? RiderAxes
                    : !Snow ? BikeAxes
                    : Skis  ? SkiAxes
                            : BoardAxes,
                    Split);
        }
        const bool Missing = !Rider && !View->HasEquipmentPreview(Seat);
        const bool Waiting = Ready && !View->CanStartRide();
        const V Action = Split ? V(X - (Mouse ? 94 : 65), 902) : V(144, 950);
        if (Item.bDisplayOnly || Missing || Waiting)
        {
            C.Text({Split ? X : 247.f, Action.Y},
                   Item.bDisplayOnly ? TEXT("仅车架，无法参赛")
                   : Missing         ? TEXT("模型未加载，请切换")
                                     : TEXT("已就绪，等待另一位玩家"),
                   Split ? 20 : 17, Orange);
        }
        else
            C.Confirm(Action, Device);
        if (View->GetLivePreview(Seat, Rider))
        {
            const V Hint = Split ? V(X - 93, 976) : V(424, 950);
            C.CameraHint(Hint, Mouse, false, Split);
            C.CameraHint(Hint + V(Split ? 130 : Mouse ? 174 : 146, 0), Mouse, true, Split);
            if (View->LivePreviews[Seat]->IsWaitingForMesh())
                C.Text({Split ? (Seat ? 1250.f : 670.f) : 1220.f, 540}, TEXT("正在加载…"), 18);
        }
        if (Mouse && !Seat)
        {
            C.Text({76, 45}, TEXT("‹  返回"), 15, Muted);
        }
        if (!Ready)
        {
            const float Y = Split ? 1030 : 1020;
            const float Start = Split ? X - 155 : 199;
            C.Pair({Start, Y}, Device, false);
            C.Text({Start + 69, Y}, TEXT("切换"), 15, Muted, 0);
            C.BrowserKey({Start + 161, Y}, Device);
            C.Text({Start + 190, Y}, TEXT("卡片"), 15, Muted, 0);
            if (Snow)
            {
                C.Text({Start + 265, Y}, Skis ? TEXT("↑↓ 单板") : TEXT("↑↓ 双板"), 15, Muted, 0);
            }
        }
    }

    FReply OnMouseButtonDown(const FGeometry& Geo, const FPointerEvent& Event) override
    {
        if (!View.IsValid() || Event.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
        const FVector2D P = Geo.AbsoluteToLocal(Event.GetScreenSpacePosition());
        const bool Split = View->IsDualRide();
        if ((Split && P.X > 960) || !View->IsSeatConnected(0)) return FReply::Unhandled();
        auto& Current = View->Selections[0];
        if (Current.CardFocus != INDEX_NONE)
        {
            ClickCards(P, Split, Current);
            return FReply::Handled();
        }
        const float Start = Split ? 109 : 199;
        const float X = Split ? 264 : 396;
        const bool Snow = Current.Stage == ERidgeSelectionStage::Snow;
        if (View->Seats.HasKeyboard() && P.Y < 79 && P.X < 145)
            View->RetreatSelection(0);
        else if (FMath::Abs(P.Y - (Split ? 902 : 950)) < 36 &&
                 (Split ? FMath::Abs(P.X - X) < 115 : P.X > 125 && P.X < 350))
            View->AdvanceSelection(0);
        else if (P.Y > 996 && Current.Stage != ERidgeSelectionStage::Ready)
        {
            if (P.X > Start + 123 && P.X < Start + 246)
                View->ToggleCards(0);
            else if (P.X > Start + 247 && P.X < Start + 367 && Snow)
                View->SelectRig(0, Current.Rig == ERideRig::Board ? ERideRig::Skis : ERideRig::Board);
            else if (FMath::Abs(P.X - Start) < 63)
                View->MenuAdjust(0, P.X < Start ? -1 : 1);
        }
        else if (Current.Stage != ERidgeSelectionStage::Ready &&
                 FMath::Abs(P.Y - (Split ? (Snow ? 318 : 335) : 287)) < 37 &&
                 FMath::Abs(P.X - (Split ? X - 227 : 96)) < 36)
            View->MenuAdjust(0, -1);
        else if (Current.Stage != ERidgeSelectionStage::Ready &&
                 FMath::Abs(P.Y - (Split ? (Snow ? 318 : 335) : 287)) < 37 &&
                 FMath::Abs(P.X - (Split ? X + 227 : NextArrowX)) < 36)
            View->MenuAdjust(0, 1);
        else if (View->GetLivePreview(0, true))
            return FReply::Handled().CaptureMouse(SharedThis(this));
        return FReply::Handled();
    }

    FReply OnMouseMove(const FGeometry&, const FPointerEvent& Event) override
    {
        if (!HasMouseCapture() || !View.IsValid()) return FReply::Unhandled();
        const FVector2D D = Event.GetCursorDelta();
        View->RotatePreview(0, D.X * .32, -D.Y * .32);
        return FReply::Handled();
    }

    FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent& Event) override
    {
        return HasMouseCapture() && Event.GetEffectingButton() == EKeys::LeftMouseButton
                   ? FReply::Handled().ReleaseMouseCapture()
                   : FReply::Unhandled();
    }

    FReply OnMouseWheel(const FGeometry& Geo, const FPointerEvent& Event) override
    {
        if (View.IsValid() && View->GetSelection(0).CardFocus == INDEX_NONE &&
            (!View->IsDualRide() || Geo.AbsoluteToLocal(Event.GetScreenSpacePosition()).X < 960))
            View->ZoomPreview(0, Event.GetWheelDelta());
        return FReply::Handled();
    }

  private:
    mutable float NextArrowX = 0;
    TWeakObjectPtr<URidgeViewport> View;
    const FSlateBrush* Live = nullptr;
    const FSlateBrush* Atlas = nullptr;
    TStrongObjectPtr<UTexture2D> Sheet;
};

TSharedRef<SWidget> SRidgeFrontEnd::MakeLoadout()
{
    return SNew(SRidgeLoadout, Viewport.Get(), LiveBrushes, PreviewBrushes).ForceVolatile(true);
}
