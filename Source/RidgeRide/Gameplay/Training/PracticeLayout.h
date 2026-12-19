#pragma once

#include "Gameplay/Tricks/RideStyle.h"

namespace RideSurface { struct FCourse; }

namespace RidePractice
{
    enum class EGroup : uint8 { Free, Contact, Range, Recovery, Impact, Style };
    enum class ELayout : uint8
    {
        Free, StrikeRight, StrikeLeft, BikeContact, Open, Branch, LongRange,
        Fall, Helmet, Obstacle, Tap, RearLift, Glance, Descent, Climb, HighSpeed,
        Bike, Board, Skis, Count
    };

    struct FLayout
    {
        ELayout Id;
        EGroup Group;
        const TCHAR* Title;
        double Offset = 0.;
        double TreeAhead = 0.; // Centimetres relative to StartX. Zero means no obstacle.
        double TreeY = -190.;
        ERideRig Rig = ERideRig::Bike;

        double StartX(const RideSurface::FCourse& Course) const;
        constexpr bool SideStrike() const { return Id == ELayout::StrikeRight || Id == ELayout::StrikeLeft; }
        constexpr bool StrikeRight(int32 Seat) const { return (Id == ELayout::StrikeRight) == (Seat == 0); }
        constexpr int32 RiderCount() const { return Group == EGroup::Range ? 3 : Group == EGroup::Contact ? 2 : 0; }
    };

    // Each group's order here defines the sequence for its hotkey.
    inline constexpr FLayout Layouts[] = {
        {ELayout::Free,        EGroup::Free,     TEXT("OPEN SLOPE")},
        {ELayout::StrikeRight, EGroup::Contact,  TEXT("RIGHT / X")},
        {ELayout::StrikeLeft,  EGroup::Contact,  TEXT("LEFT / Z")},
        {ELayout::BikeContact, EGroup::Contact,  TEXT("BIKE CONTACT")},
        {ELayout::Open,        EGroup::Range,    TEXT("OPEN")},
        {ELayout::Branch,      EGroup::Range,    TEXT("BRANCH"),    0., 330., 420.},
        {ELayout::LongRange,   EGroup::Range,    TEXT("RANGE")},
        {ELayout::Fall,        EGroup::Recovery, TEXT("FALL")},
        {ELayout::Helmet,      EGroup::Recovery, TEXT("HELMET")},
        {ELayout::Obstacle,    EGroup::Recovery, TEXT("OBSTACLE"),  0., 650.},
        {ELayout::Tap,         EGroup::Impact,   TEXT("TAP"),       0., 129.},
        {ELayout::RearLift,    EGroup::Impact,   TEXT("REAR LIFT"), 0., 235.},
        {ELayout::Glance,      EGroup::Impact,   TEXT("GLANCE"),    0., 560., -225.},
        {ELayout::Descent,     EGroup::Impact,   TEXT("DESCENT"),   350., 235.},
        {ELayout::Climb,       EGroup::Impact,   TEXT("CLIMB"),     300., 385.},
        {ELayout::HighSpeed,   EGroup::Impact,   TEXT("HIGH SPEED"),350., 1560.},
        {ELayout::Bike,        EGroup::Style,    TEXT("BIKE"),      450.},
        {ELayout::Board,       EGroup::Style,    TEXT("SNOWBOARD"),450., 0., 0., ERideRig::Board},
        {ELayout::Skis,        EGroup::Style,    TEXT("SKIS"),      450., 0., 0., ERideRig::Skis}
    };
    static_assert(UE_ARRAY_COUNT(Layouts) == int32(ELayout::Count));
    static_assert([]
    {
        for (int32 I = 0; I < UE_ARRAY_COUNT(Layouts); ++I)
            if (int32(Layouts[I].Id) != I) return false;
        return true;
    }());

    constexpr const FLayout& Describe(ELayout Id)
    {
        return Layouts[int32(Id < ELayout::Count ? Id : ELayout::Free)];
    }

    constexpr ELayout Next(ELayout Current, EGroup Group)
    {
        bool Select = Describe(Current).Group != Group;
        for (const FLayout& Layout : Layouts)
        {
            if (Layout.Group != Group) continue;
            if (Select) return Layout.Id;
            Select = Layout.Id == Current;
        }
        return ELayout::Free;
    }

    struct FProgress { int32 Index = 0; int32 Total = 0; };

    constexpr FProgress Progress(const FLayout& Current)
    {
        FProgress Result;
        for (const FLayout& Layout : Layouts)
        {
            if (Layout.Group != Current.Group) continue;
            ++Result.Total;
            if (Layout.Id == Current.Id) Result.Index = Result.Total;
        }
        return Result;
    }
}
