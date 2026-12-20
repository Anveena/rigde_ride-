#pragma once

#include "Widgets/SCompoundWidget.h"
#include "Gameplay/Tricks/RideStyle.h"

class URidgeViewport;

enum class ERidgeMenuPage : uint8
{
    Title, Players, Mode, Selection
};

enum class ERidgeSelectionStage : uint8
{
    Rider, Bike, Snow, Ready
};

struct FRidgeChoice;
struct FRidgeItem;

struct FRidgeSelection
{
    int32 Rider = 0;
    int32 Bike = 0;
    ERidgeSelectionStage Stage = ERidgeSelectionStage::Rider;
    ERideRig Rig = ERideRig::Bike;
    ERideRig SnowRig = ERideRig::Board;
    int32 BoardIndex = 0;
    int32 SkisIndex = 0;

    int32 CardFocus = INDEX_NONE;

    void ResetToDefaults();
    int32 Count() const;
    int32 Index() const;
    void SetIndex(int32 NewIndex);
    FRidgeChoice CurrentChoice() const;
    int32 CardSlot() const;
    const FRidgeItem& EquipmentItem() const;
    FRidgeChoice EquipmentChoice() const;
    static int32 BikeCount();
    void AdjustBike(int32 Step);
    FRidgeChoice HomeBike() const;
    void AdjustSnow(int32 Direction);
    static bool HasSnowEquipment();
};

// Design targets in display units, clockwise from the top of the chart.
struct FRidgeRating
{
    int32 Score = 0;
    double Values[6] = {};
    const TCHAR* Grade() const;
    FLinearColor Color() const;
};

struct FRidgeChoice
{
    FString Name;
    FString Rating;
    FString PreviewPath;
    FString ModelId;
    double CoastRate = .12;
    bool bDisplayOnly = false;
    FRidgeRating Stats;

    static FRidgeChoice FromItem(const FRidgeItem& Item, FString Specs);
};

FRidgeChoice GetBikeChoice(int32 Index);
FRidgeChoice GetRidgeChoice(bool bRider, int32 Index);

class SRidgeFrontEnd : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SRidgeFrontEnd) {}
    SLATE_END_ARGS()

    void Construct(const FArguments& Args, URidgeViewport* InViewport);
    void Refresh();
    void UpdatePreviewBrushes();

private:
    TSharedRef<SWidget> MakeHome(int32 Page);
    TSharedRef<SWidget> MakeLoadout();
    TSharedRef<SWidget> MakePreview(int32 Seat, bool bRider);
    TSharedRef<SWidget> MakeButton(const FString& Label, const FString& Detail,
        TFunction<void()> OnAction, bool bHighlighted, bool bEnabled = true);

    TWeakObjectPtr<URidgeViewport> Viewport;
    FSlateBrush PreviewBrushes[4];
    FSlateBrush LiveBrushes[4];

};
