#include "UI/Menu/RidgeFrontEnd.h"
#include "Loadout/RidgeCatalog.h"

namespace
{
    ERidgeKind EquipmentKind(ERideRig Rig)
    {
        if (Rig == ERideRig::Bike) return ERidgeKind::Bike;
        return Rig == ERideRig::Board ? ERidgeKind::Board : ERidgeKind::Skis;
    }
}

void FRidgeSelection::ResetToDefaults()
{
    *this = {};
    Rider = RidgeCatalog::DefaultIndex(ERidgeKind::Rider);
    Bike = RidgeCatalog::DefaultIndex(ERidgeKind::Bike);
    BoardIndex = RidgeCatalog::DefaultIndex(ERidgeKind::Board);
    SkisIndex = RidgeCatalog::DefaultIndex(ERidgeKind::Skis);
}

FRidgeChoice FRidgeChoice::FromItem(const FRidgeItem& Item, FString Specs)
{
    FRidgeChoice Choice{Item.Name, MoveTemp(Specs), Item.Atlas, Item.Id, Item.CoastRate, Item.bDisplayOnly, {Item.Score}};
    for (int32 Axis = 0; Axis < UE_ARRAY_COUNT(Choice.Stats.Values); ++Axis)
        Choice.Stats.Values[Axis] = Item.Values[Axis];
    return Choice;
}

FRidgeChoice GetRidgeChoice(bool bRider, int32 Index)
{
    return bRider ? FRidgeChoice::FromItem(RidgeCatalog::At(ERidgeKind::Rider, Index), FString()) : GetBikeChoice(Index);
}

const FRidgeItem& FRidgeSelection::EquipmentItem() const
{
    return RidgeCatalog::At(EquipmentKind(Rig), Rig == ERideRig::Bike ? Bike :
        Rig == ERideRig::Board ? BoardIndex : SkisIndex);
}

FRidgeChoice FRidgeSelection::EquipmentChoice() const
{
    if (Rig == ERideRig::Bike) return GetBikeChoice(Bike);
    const auto& Item = EquipmentItem();
    return FRidgeChoice::FromItem(Item, FString::Printf(TEXT("%s   ·   %g cm   ·   %02d / %02d"),
        Rig == ERideRig::Board ? TEXT("单板") : TEXT("双板"), Item.LengthMm * .1,
        RidgeCatalog::Index(Item) + 1, RidgeCatalog::Count(Item.Kind)));
}

void FRidgeSelection::AdjustSnow(int32 Direction)
{
    check(Rig != ERideRig::Bike);
    int32& Slot = Rig == ERideRig::Board ? BoardIndex : SkisIndex;
    const int32 Size = RidgeCatalog::Count(EquipmentKind(Rig));
    Slot = (Slot + Direction % Size + Size) % Size;
}

bool FRidgeSelection::HasSnowEquipment()
{
    return RidgeCatalog::Count(ERidgeKind::Board) > 0 && RidgeCatalog::Count(ERidgeKind::Skis) > 0;
}

// Keep browser focus separate from the committed loadout until A / Enter.
int32 FRidgeSelection::Count() const
{
    return RidgeCatalog::Count(Stage == ERidgeSelectionStage::Rider ? ERidgeKind::Rider : EquipmentKind(Rig));
}

int32 FRidgeSelection::Index() const
{
    return Stage == ERidgeSelectionStage::Rider ? Rider : Rig == ERideRig::Bike ? Bike :
        Rig == ERideRig::Board ? BoardIndex : SkisIndex;
}

void FRidgeSelection::SetIndex(int32 NewIndex)
{
    check(NewIndex >= 0 && NewIndex < Count());
    if (Stage == ERidgeSelectionStage::Rider) Rider = NewIndex;
    else if (Rig == ERideRig::Bike) Bike = NewIndex;
    else if (Rig == ERideRig::Board) BoardIndex = NewIndex;
    else SkisIndex = NewIndex;
}

FRidgeChoice FRidgeSelection::CurrentChoice() const
{
    return Stage == ERidgeSelectionStage::Rider ? GetRidgeChoice(true, Rider) : EquipmentChoice();
}

int32 FRidgeSelection::CardSlot() const
{
    return (Stage == ERidgeSelectionStage::Rider ? RidgeCatalog::At(ERidgeKind::Rider, Rider) : EquipmentItem()).CardSlot;
}
