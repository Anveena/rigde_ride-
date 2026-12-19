#include "UI/Menu/RidgeFrontEnd.h"

namespace
{
    struct FBikeEntry
    {
        const TCHAR* Name;
        const TCHAR* Size;
        double WheelbaseMm; // A frameset has no wheel pair.
        FRidgeRating Stats;
    };

    // Preserve the order in Assets/Vehicles/Bikes/README.md, including the M1 frameset.
    constexpr FBikeEntry Bikes[] = {
        {TEXT("Specialized S-Works Demo 11"), TEXT("S3"), 1260, {83, {81, 4.20, .18, 88, 7.80, 1.00}}},
        {TEXT("Santa Cruz V10"), TEXT("M MX"), 1275, {82, {80, 4.00, .19, 91, 7.50, .97}}},
        {TEXT("Commencal Supreme DH V5 Signature Pure White 2026"), TEXT("L Low"), 1311, {80, {81, 4.05, .22, 92, 7.60, .92}}},
        {TEXT("Trek Session 9 X01 2025"), TEXT("R2 Low"), 1277, {70, {77, 3.85, .20, 87, 7.80, .95}}},
        {TEXT("Canyon Sender CFR CLLCTV"), TEXT("M"), 1273, {83, {82, 4.28, .18, 86, 8.25, 1.04}}},
        {TEXT("Mondraker Summum Carbon RR 2024"), TEXT("L"), 1295, {73, {80, 4.10, .21, 87, 8.15, .95}}},
        {TEXT("Orbea Rallon D-LTD"), TEXT("L"), 1266.6, {74, {78, 3.90, .20, 87, 7.90, .99}}},
        {TEXT("SCOTT Gambler RC"), TEXT("L"), 1300, {82, {81, 4.05, .19, 90, 7.80, .98}}},
        {TEXT("Norco Torrent DH"), TEXT("3"), 1272, {61, {75, 3.62, .22, 87, 8.00, .90}}},
        {TEXT("Giant Glory Advanced 2027"), TEXT("M/L Mid"), 1292, {73, {78, 3.91, .20, 89, 8.00, .98}}},
        {TEXT("Banshee Legend"), TEXT("L"), 1308, {74, {79, 3.94, .21, 89, 7.83, .96}}},
        {TEXT("Cannondale Jekyll 1"), TEXT("L"), 1264, {68, {76, 3.98, .20, 84, 8.35, 1.02}}},
        {TEXT("Devinci Wilson GX DH 7S"), TEXT("MD Low"), 1286, {72, {78, 3.91, .22, 88, 7.75, .96}}},
        {TEXT("INTENSE M1 Frameset"), TEXT("L"), 0, {}},
        {TEXT("Kona Process X"), TEXT("L"), 1276, {67, {76, 3.86, .23, 85, 8.22, 1.04}}},
        {TEXT("Pivot Firebird"), TEXT("M"), 1248, {72, {77, 4.02, .19, 85, 8.20, 1.02}}},
        {TEXT("Pivot Phoenix"), TEXT("L"), 1282, {82, {81, 4.08, .19, 91, 7.58, .99}}},
        {TEXT("Rocky Mountain Slayer Park"), TEXT("LG 62.6°"), 1284.4, {74, {79, 3.94, .21, 89, 7.91, .98}}},
        {TEXT("Trek Session 8 29 GX 2026"), TEXT("R2 Low"), 1277, {69, {77, 3.82, .21, 87, 7.97, .95}}},
        {TEXT("Trek Session 8 29 2027"), TEXT("R2"), 1277, {71, {78, 3.85, .20, 88, 7.92, .96}}},
        {TEXT("Trek Slash 8 Gen 6"), TEXT("L"), 1277.7, {65, {76, 3.89, .23, 84, 8.43, .99}}},
        {TEXT("Trek Slash 9.8 XT Di2 Gen 6"), TEXT("ML"), 1253, {73, {77, 4.06, .20, 86, 8.12, 1.01}}},
        {TEXT("Trek Slash+ 9.7"), TEXT("L"), 1267, {69, {78, 4.14, .24, 85, 8.38, .89}}},
        {TEXT("Trek Remedy 8 2022"), TEXT("L Low"), 1206, {62, {74, 3.84, .21, 82, 8.73, 1.04}}},
        {TEXT("Trek Fuel EX 9.9 X0 AXS Gen 7"), TEXT("M"), 1225, {66, {75, 4.09, .20, 81, 8.52, .99}}},
        {TEXT("Trek Fuel MX 9.9 X0 AXS Gen 7"), TEXT("M"), 1228, {67, {75, 4.00, .19, 82, 8.56, 1.02}}},
        {TEXT("Trek Fuel LX 9.9 X0 AXS Gen 7"), TEXT("L"), 1273, {68, {76, 3.97, .21, 85, 8.48, .98}}},
        {TEXT("Trek Top Fuel 9.9 XX AXS Gen 4"), TEXT("M Low"), 1188, {60, {74, 4.13, .19, 77, 8.96, .95}}},
        {TEXT("Trek Rail+ 9.8 GX AXS T-Type Gen 5"), TEXT("M Low"), 1230, {65, {76, 4.19, .25, 83, 8.52, .85}}},
        {TEXT("Trek Roscoe 8 Gen 4"), TEXT("L"), 1224, {53, {73, 3.85, .24, 77, 9.00, .95}}},
        {TEXT("Trek Marlin 7 Gen 3"), TEXT("L"), 1197, {46, {72, 3.76, .25, 74, 9.40, .91}}},
        {TEXT("Trek Procaliber 9.7 Gen 3"), TEXT("ML"), 1155, {52, {74, 4.11, .21, 73, 9.45, .89}}},
        {TEXT("Trek Supercaliber SLR 9.9 XTR Di2 Gen 2"), TEXT("L"), 1172, {58, {75, 4.24, .20, 76, 9.10, .91}}},
        {TEXT("Trek Farley 7"), TEXT("L"), 1182, {48, {72, 3.66, .27, 78, 8.92, .87}}},
        {TEXT("Specialized Enduro Expert"), TEXT("S4 Low"), 1274, {72, {77, 4.02, .21, 87, 8.06, 1.01}}},
        {TEXT("Specialized Stumpjumper 15 Pro"), TEXT("S4"), 1244, {66, {75, 4.05, .20, 82, 8.57, 1.02}}},
        {TEXT("Santa Cruz Nomad 90 2026"), TEXT("L High MX"), 1269, {74, {78, 4.04, .20, 86, 8.04, 1.05}}},
        {TEXT("Santa Cruz Megatower 90 2026"), TEXT("L High"), 1266, {75, {79, 3.99, .21, 88, 7.94, 1.01}}},
        {TEXT("Giant Reign Advanced 1 2025"), TEXT("M MID MX"), 1245, {70, {77, 3.94, .21, 86, 8.24, .99}}},
        {TEXT("Giant Trance X Advanced 1 2024"), TEXT("L Mid 29"), 1246, {64, {75, 4.02, .21, 81, 8.56, .99}}},
    };
}

int32 FRidgeSelection::BikeCount()
{
#if UE_BUILD_SHIPPING
    return 2; // The extended catalog is only cooked for internal development.
#else
    return UE_ARRAY_COUNT(Bikes);
#endif
}

void FRidgeSelection::AdjustBike(int32 Step)
{
    const int32 Count = BikeCount();
    Bike = (Bike + Step % Count + Count) % Count;
}

FRidgeChoice FRidgeSelection::HomeBike() const
{
    // The home page uses an atlas. Only the selection page has a live preview scene.
    const FRidgeChoice Selected = GetBikeChoice(Bike);
    return Selected.PreviewPath.IsEmpty() ? GetBikeChoice(0) : Selected;
}

FRidgeChoice GetBikeChoice(int32 Index)
{
    check(Index >= 0 && Index < FRidgeSelection::BikeCount());
    const FBikeEntry& Model = Bikes[Index];
    const FString Id = FString::Printf(TEXT("Bike%02d"), Index + 1);
    const FString Wheelbase = Model.WheelbaseMm > 0.
        ? FString::Printf(TEXT("轴距 %g mm"), Model.WheelbaseMm) : TEXT("仅车架");
    const FString Specs = FString::Printf(TEXT("%02d / %02d     %s   ·   %s"),
        Index + 1, FRidgeSelection::BikeCount(), Model.Size, *Wheelbase);
    FString Atlas;
    if (Index < 2)
    {
        Atlas = FString::Printf(TEXT("/Game/RidgeRide/UI/Selection/Turntables/%sTurntable.%sTurntable"), *Id, *Id);
    }
    return {Model.Name, Specs, Atlas, Id, .12, Model.WheelbaseMm == 0., Model.Stats};
}
