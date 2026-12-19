#include "UI/Menu/RidgeFrontEnd.h"
#include "Misc/PackageName.h"

namespace
{
    struct FSnowModel
    {
        const TCHAR* Name;
        int32 LengthMm;
        FRidgeRating Stats;
    };

    // Ordered by the permanent model IDs in Docs/Art/雪具模型索引.md.
    constexpr FSnowModel Boards[] = {
        {TEXT("Rossignol XV 156"), 1560, {85, {83, .29, .95, 88, 11.2, 1.04}}},
        {TEXT("Salomon Highpath"), 1590, {73, {77, .29, .90, 85, 12.0, 1.08}}},
        {TEXT("Salomon Assassin Pro"), 1590, {83, {79, .25, .91, 87, 11.8, 1.21}}},
        {TEXT("HEAD E.B.I. LYT"), 1560, {83, {81, .28, .93, 87, 11.7, 1.11}}},
        {TEXT("HEAD Daymaker LYT"), 1560, {63, {74, .30, .84, 83, 12.2, 1.08}}},
        {TEXT("Burton Custom Camber"), 1580, {76, {79, .27, .89, 86, 12.0, 1.15}}},
        {TEXT("CAPiTA Mercury"), 1580, {78, {80, .28, .92, 87, 11.7, 1.13}}},
        {TEXT("GNU Ladies Choice"), 1515, {70, {75, .26, .86, 84, 12.5, 1.19}}},
        {TEXT("Jones Flagship"), 1610, {81, {82, .29, .94, 88, 11.4, 1.05}}},
        {TEXT("K2 Alchemist"), 1600, {84, {83, .26, .94, 88, 11.4, 1.09}}},
        {TEXT("K2 Excavator"), 1580, {76, {78, .27, .91, 86, 11.6, 1.06}}},
        {TEXT("Lib Tech Golden Orca"), 1590, {82, {81, .26, .93, 87, 11.6, 1.14}}},
        {TEXT("Lib Tech T. Rice Pro"), 1640, {80, {80, .26, .91, 88, 11.9, 1.18}}},
        {TEXT("RIDE TWINPIG"), 1510, {67, {74, .28, .85, 85, 12.6, 1.18}}},
    };
    constexpr FSnowModel Skis[] = {
        {TEXT("Atomic Redster G9 FIS Revoshock W 183"), 1830, {87, {92, .24, 1.06, 88, 10.2, .91}}},
        {TEXT("Rossignol Hero Athlete FIS GS Factory 188 R22"), 1880, {86, {91, .25, 1.07, 90, 10.1, .91}}},
        {TEXT("HEAD Worldcup Rebels e-Speed Pro"), 1800, {75, {86, .25, .97, 87, 10.6, .95}}},
        {TEXT("Fischer RC4 Noize LT Pro"), 1730, {73, {84, .23, .96, 85, 10.7, 1.00}}},
        {TEXT("Stöckli Laser GS"), 1750, {77, {87, .26, 1.02, 88, 10.9, .92}}},
        {TEXT("Blizzard Anomaly 94"), 1820, {71, {86, .27, .96, 86, 11.0, .95}}},
        {TEXT("Blizzard Rustler 10"), 1800, {68, {83, .28, .94, 87, 11.4, 1.00}}},
        {TEXT("Elan Ripstick 96"), 1820, {69, {83, .25, .95, 85, 11.2, .99}}},
        {TEXT("Faction Dancer 2"), 1770, {67, {82, .28, .94, 86, 11.6, 1.01}}},
        {TEXT("K2 Mindbender 101"), 1850, {72, {86, .27, .97, 87, 11.1, .96}}},
        {TEXT("LINE Bacon 108"), 1840, {63, {81, .30, .89, 86, 11.9, 1.07}}},
        {TEXT("Völkl M7 Mantra"), 1770, {76, {87, .25, 1.01, 87, 10.8, .97}}},
        {TEXT("Völkl Revolt 104"), 1800, {66, {81, .27, .91, 87, 11.8, 1.06}}},
    };

    int32 ModelCount(ERideRig Rig)
    {
        return Rig == ERideRig::Board ? UE_ARRAY_COUNT(Boards) : UE_ARRAY_COUNT(Skis);
    }
}

FRidgeChoice FRidgeSelection::EquipmentChoice() const
{
    if (Rig == ERideRig::Bike)
    {
        return GetRidgeChoice(false, Bike);
    }
    const bool bBoard = Rig == ERideRig::Board;
    const int32 Index = bBoard ? BoardIndex : SkisIndex;
    const FSnowModel& Model = bBoard ? Boards[Index] : Skis[Index];
    return {Model.Name,
        FString::Printf(TEXT("%s   ·   %g cm   ·   %02d / %02d"), bBoard ? TEXT("单板") : TEXT("双板"),
            Model.LengthMm * .1, Index + 1, ModelCount(Rig)),
        FString(), FString::Printf(TEXT("%s%02d"), bBoard ? TEXT("Snowboard") : TEXT("Ski"), Index + 1), .12, false, Model.Stats};
}

void FRidgeSelection::AdjustSnow(int32 Direction)
{
    check(Rig != ERideRig::Bike);
    int32& Index = Rig == ERideRig::Board ? BoardIndex : SkisIndex;
    const int32 Count = ModelCount(Rig);
    Index = (Index + Direction + Count) % Count;
}

bool FRidgeSelection::HasSnowEquipment()
{
#if UE_BUILD_SHIPPING
    return false;
#else
    static const bool bAvailable = []()
    {
        for (ERideRig Type : {ERideRig::Board, ERideRig::Skis})
        {
            FRidgeSelection Item;
            Item.Rig = Type;
            const FString Root = Type == ERideRig::Board ? TEXT("/Game/RidgeRide/Vehicles/Snowboards")
                                                         : TEXT("/Game/RidgeRide/Vehicles/Skis");
            for (int32 Index = 0; Index < ModelCount(Type); ++Index)
            {
                const FString Id = Item.EquipmentChoice().ModelId;
                if (!FPackageName::DoesPackageExist(Root / Id / (TEXT("SM_") + Id)))
                {
                    return false;
                }
                Item.AdjustSnow(1);
            }
        }
        return true;
    }();
    return bAvailable;
#endif
}

// Keep browser focus separate from the committed loadout until A / Enter.
int32 FRidgeSelection::Count() const
{
    return Stage == ERidgeSelectionStage::Rider ? 2 : Rig == ERideRig::Bike ? BikeCount() : ModelCount(Rig);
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
    const int32 Base = Stage == ERidgeSelectionStage::Rider ? 0 : Rig == ERideRig::Bike ? 2 :
        2 + BikeCount() + (Rig == ERideRig::Board ? 0 : UE_ARRAY_COUNT(Boards));
    return Base + Index();
}
