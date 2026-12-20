#pragma once

#include "CoreMinimal.h"

enum class ERidgeKind : uint8 { Rider, Bike, Board, Skis };

// Immutable after startup. The menu cursor is local to this catalog, not a persistent ID.
struct FRidgeItem
{
    ERidgeKind Kind{};
    FString Id, Name, Mesh, Idle, IdleAccent, Atlas, Size;
    int32 CardSlot = 0, Score = 0;
    double Values[6]{};
    double WheelbaseMm = 0., LengthMm = 0.;
    double SaddleY = 0., SaddleZ = 0., BootCenter = 0., BootSole = 0.;

    FString Contact, Motion, Anchors, Actions;
    bool bDisplayOnly = false, bSpecial = false;
    double CoastRate = 0.;
    int32 Attack = 0, Defense = 0;
};

namespace RidgeCatalog
{
    bool Load(FString& Error);
    const FRidgeItem* Find(const FString& Id);
    int32 Count(ERidgeKind Kind);
    int32 DefaultIndex(ERidgeKind Kind);
    int32 Index(const FRidgeItem& Item);
    const FRidgeItem& At(ERidgeKind Kind, int32 Index);
    const FString& EquipmentVersion();
}
