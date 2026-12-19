#include "RidgeFrontEnd.h"
#include "Launch/RidgeLaunch.h"

#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Player/Input/RidgeViewport.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

namespace
{
    const FLinearColor Background(.014f, .022f, .028f);
    const FLinearColor Card(.033f, .053f, .064f);
    const FLinearColor Active(.061f, .153f, .152f);
    const FLinearColor Accent(.34f, .85f, .74f);
    const FLinearColor Primary(.93f, .96f, .96f);
    const FLinearColor Secondary(.59f, .69f, .73f);

    TSharedRef<STextBlock> Label(const FString& Value, int32 Size, const FLinearColor& Color = Primary, bool bBold = false,
        float WrapWidth = 0.f)
    {
        return SNew(STextBlock)
            .Text(FText::FromString(Value))
            .Font(FCoreStyle::GetDefaultFontStyle(bBold ? TEXT("Bold") : TEXT("Regular"), Size))
            .ColorAndOpacity(Color)
            .ShadowOffset(FVector2D(0, 2))
            .ShadowColorAndOpacity(FLinearColor(0, 0, 0, .65f))
            .WrapTextAt(WrapWidth);
    }
}

FRidgeChoice GetRidgeChoice(bool bRider, int32 Index)
{
    if (bRider)
    {
        return Index == 0
            ? FRidgeChoice{TEXT("Loïc Bruni"), FString(), TEXT("/Game/RidgeRide/UI/Selection/Turntables/Rider01Turntable.Rider01Turntable"), TEXT("Rider01"), .12, false, {82, {7, .80, 7, -11, 78, .56}}}
            : FRidgeChoice{TEXT("尽墨for车"), FString(), TEXT("/Game/RidgeRide/UI/Selection/Turntables/Rider11Turntable.Rider11Turntable"), TEXT("Rider11"), .15, false, {100, {10, 1., 10, -20, 300, 1.}}};
    }
    return GetBikeChoice(Index);
}

void SRidgeFrontEnd::Construct(const FArguments& Args, URidgeViewport* InViewport)
{
    Viewport = InViewport;
    for (FSlateBrush& Brush : PreviewBrushes)
    {
        Brush.DrawAs = ESlateBrushDrawType::Image;
        Brush.ImageSize = FVector2D(400, 250);
    }
    for (FSlateBrush& Brush : LiveBrushes)
    {
        Brush.DrawAs = ESlateBrushDrawType::Image;
    }
    Refresh();
}

void SRidgeFrontEnd::Refresh()
{
    if (URidgeViewport* Menu = Viewport.Get())
    {
        UpdatePreviewBrushes();
        const ERidgeMenuPage Page = Menu->GetMenuPage();
        const bool bSelection = Page == ERidgeMenuPage::Selection;
        TSharedRef<SOverlay> Layers = SNew(SOverlay).Clipping(EWidgetClipping::ClipToBoundsAlways);
        Layers->AddSlot()
        [
            SNew(SScaleBox).Stretch(EStretch::ScaleToFit)
            [
                SNew(SBox).WidthOverride(bSelection ? 1920.f : 1200.f).HeightOverride(bSelection ? 1080.f : 680.f)
                [bSelection ? MakeLoadout() : MakeHome(static_cast<int32>(Page))]
            ]
        ];
        ChildSlot
        [
            SNew(SBorder)
            .BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(Background)
            .Padding(0)
            [Layers]
        ];
    }
}

void SRidgeFrontEnd::UpdatePreviewBrushes()
{
    for (int32 Seat = 0; Seat < 2; ++Seat)
    {
        const int32 Frame = Viewport->GetPreviewFrame(Seat);
        const float U = static_cast<float>(Frame % 6);
        const float V = static_cast<float>(Frame / 6);
        for (const bool bRider : {true, false})
        {
            const int32 Index = Seat * 2 + (bRider ? 0 : 1);
            FSlateBrush& Live = LiveBrushes[Index];
            Live.SetResourceObject(Viewport->GetLivePreview(Seat, bRider));
            const UTextureRenderTarget2D* Target = Viewport->GetLivePreview(Seat, bRider);
            Live.ImageSize = Target ? FVector2D(250.f * Target->SizeX / Target->SizeY, 250) : FVector2D::ZeroVector;
            FSlateBrush& Brush = PreviewBrushes[Index];
            Brush.SetResourceObject(Viewport->GetPreviewTexture(Seat, bRider));
            // The rider is centered within each turntable frame. Trim unused canvas for the paired display.
            const float Crop = bRider ? .22f : .003f;
            Brush.ImageSize = FVector2D(bRider ? 224 : 400, 250);
            Brush.SetUVRegion(FBox2f(FVector2f((U + Crop) / 6.f, (V + .004f) / 4.f),
                FVector2f((U + 1.f - Crop) / 6.f, (V + .996f) / 4.f)));
        }
    }
    Invalidate(EInvalidateWidgetReason::Paint);
}

TSharedRef<SWidget> SRidgeFrontEnd::MakeButton(const FString& Name, const FString& Detail,
    TFunction<void()> OnAction, bool bHighlighted, bool bEnabled)
{
    TSharedRef<STextBlock> DetailLabel = Label(Detail, 12, bHighlighted ? Accent : Secondary);
    DetailLabel->SetVisibility(Detail.IsEmpty() ? EVisibility::Collapsed : EVisibility::Visible);
    return SNew(SButton)
        .ButtonStyle(&FCoreStyle::Get().GetWidgetStyle<FButtonStyle>("NoBorder"))
        .IsFocusable(false)
        .IsEnabled(bEnabled)
        .ContentPadding(0)
        .OnClicked_Lambda([Action = MoveTemp(OnAction)]()
        {
            Action();
            return FReply::Handled();
        })
        [
            SNew(SBorder)
            .Padding(FMargin(14.f, 8.f))
            .BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(bHighlighted ? Active : Card)
            [
                SNew(SVerticalBox)
                + SVerticalBox::Slot().AutoHeight()[Label(Name, 18, bEnabled ? Primary : Secondary, true)]
                + SVerticalBox::Slot().AutoHeight().Padding(0, 3, 0, 0)[DetailLabel]
            ]
        ];
}

TSharedRef<SWidget> SRidgeFrontEnd::MakeHome(int32 PageIndex)
{
    URidgeViewport& Menu = *Viewport.Get();
    const ERidgeMenuPage Page = static_cast<ERidgeMenuPage>(PageIndex);
    TSharedRef<SVerticalBox> Actions = SNew(SVerticalBox);
    if (Page == ERidgeMenuPage::Title)
    {
        Actions->AddSlot().AutoHeight()
        [
            MakeButton(TEXT("开始下山"), TEXT("Enter / A / ×"), [this]()
            {
                if (!Viewport->IsSeatConnected(0))
                {
                    Viewport->ClaimKeyboard();
                }
                Viewport->MenuSelect();
            }, true)
        ];
    }
    else if (Page == ERidgeMenuPage::Players)
    {
        Actions->AddSlot().AutoHeight().Padding(0, 0, 0, 8)
        [
            MakeButton(TEXT("单人"), TEXT("一套输入 · 全屏"), [this]() { Viewport->ChoosePlayers(false); }, Menu.FocusOption == 0)
        ];
        Actions->AddSlot().AutoHeight()
        [
            MakeButton(TEXT("双人同屏"), TEXT("两套输入 · 左右分屏"), [this]() { Viewport->ChoosePlayers(true); }, Menu.FocusOption == 1)
        ];
    }
    else
    {
        Actions->AddSlot().AutoHeight().Padding(0, 0, 0, 8)
        [
            MakeButton(TEXT("比赛模式"), FRidgeLaunch::Get().Scene,
                [this]() { Viewport->ShowPage(ERidgeMenuPage::Selection); }, Menu.FocusOption == 0)
        ];
        Actions->AddSlot().AutoHeight()
        [
            MakeButton(TEXT("自由模式"), TEXT("稍后开放"), []() {}, Menu.FocusOption == 1, false)
        ];
    }
    if (Page != ERidgeMenuPage::Title)
    {
        Actions->AddSlot().AutoHeight().Padding(0, 12, 0, 0)
        [
            MakeButton(TEXT("返回"), TEXT("Esc / B / ○"), [this]() { Viewport->MenuBack(); }, false)
        ];
    }

    const FString Heading = Page == ERidgeMenuPage::Title ? TEXT("RIDGE\nRIDE")
        : (Page == ERidgeMenuPage::Players ? TEXT("选择人数") : TEXT("选择模式"));
    return SNew(SHorizontalBox)
        + SHorizontalBox::Slot().FillWidth(.38f).VAlign(VAlign_Center).Padding(52, 14, 24, 14)
        [
            SNew(SVerticalBox)
            + SVerticalBox::Slot().AutoHeight()
            [
                Label(Heading, Page == ERidgeMenuPage::Title ? 72 : 44, Primary, true)
            ]
            + SVerticalBox::Slot().AutoHeight().Padding(0, 8, 0, 24)
            [
                Label(Page == ERidgeMenuPage::Title ? TEXT("山地速降") :
                    (Page == ERidgeMenuPage::Mode ? (Menu.IsDualRide() ? TEXT("双人同屏") : TEXT("单人")) : TEXT("开始下山")),
                    18, Accent)
            ]
            + SVerticalBox::Slot().AutoHeight()[Actions]
        ]
        + SHorizontalBox::Slot().FillWidth(.62f).VAlign(VAlign_Center).Padding(8, 14, 50, 14)
        [
            SNew(SVerticalBox)
            + SVerticalBox::Slot().AutoHeight()[SNew(SBox).HeightOverride(398)[MakePreview(0, false)]]
            + SVerticalBox::Slot().AutoHeight().Padding(0, 11, 0, 0)
            [
                Label(Menu.GetSelection(0).HomeBike().Name, 14, Secondary)
            ]
        ];
}

TSharedRef<SWidget> SRidgeFrontEnd::MakePreview(int32 Seat, bool bRider)
{
    const int32 Index = Seat * 2 + (bRider ? 0 : 1);
    if (!Viewport->GetPreviewTexture(Seat, bRider))
    {
        return Label(TEXT("模型预览不可用"), 15, Secondary);
    }
    return SNew(SScaleBox).Stretch(EStretch::ScaleToFit)
        [SNew(SImage).Image(&PreviewBrushes[Index]).ForceVolatile(true)];
}
