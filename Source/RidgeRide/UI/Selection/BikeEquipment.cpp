#include "UI/Menu/RidgeFrontEnd.h"
#include "Loadout/RidgeCatalog.h"

int32 FRidgeSelection::BikeCount()
{
    return RidgeCatalog::Count(ERidgeKind::Bike);
}

void FRidgeSelection::AdjustBike(int32 Step)
{
    const int32 Size = BikeCount();
    Bike = (Bike + Step % Size + Size) % Size;
}

FRidgeChoice FRidgeSelection::HomeBike() const
{
    // The home page has no live preview scene. Fall back to the catalog default atlas.
    const FRidgeChoice Selected = GetBikeChoice(Bike);
    return Selected.PreviewPath.IsEmpty() ? GetBikeChoice(RidgeCatalog::DefaultIndex(ERidgeKind::Bike)) : Selected;
}

FRidgeChoice GetBikeChoice(int32 Index)
{
    const auto& Item = RidgeCatalog::At(ERidgeKind::Bike, Index);
    const FString Wheelbase = Item.WheelbaseMm > 0.
        ? FString::Printf(TEXT("轴距 %g mm"), Item.WheelbaseMm) : TEXT("仅车架");
    return FRidgeChoice::FromItem(Item, FString::Printf(TEXT("%02d / %02d     %s   ·   %s"),
        Index + 1, FRidgeSelection::BikeCount(), *Item.Size, *Wheelbase));
}
