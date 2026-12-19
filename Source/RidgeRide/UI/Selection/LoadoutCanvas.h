#pragma once

#include "UI/Menu/RidgeFrontEnd.h"

#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/DrawElements.h"
#include "Rendering/SlateRenderer.h"
#include "Styling/CoreStyle.h"

namespace Loadout
{
    using V = FVector2f;
    using Color = FLinearColor;
    using Draw = FSlateDrawElement;
    constexpr auto Normal = ESlateDrawEffect::None;

    inline Color RGB(uint32 Hex, float Opacity = 1.f)
    {
        return Color::FromSRGBColor(FColor(Hex >> 16, Hex >> 8, Hex)).CopyWithNewOpacity(Opacity);
    }

    inline const Color White = Color::White;
    inline const Color Muted = RGB(0xd4d6da);
    inline const Color Orange = RGB(0xffb470);
    inline const Color Ink = RGB(0x0b0b11);

    enum class EDevice
    {
        Mouse,
        Xbox,
        PS
    };

    struct FAxis
    {
        const TCHAR* Name;
        const TCHAR* Unit;
        int32 Decimals;
        double Low, High;
    };

    // Same anchors as Docs/Game/人物与装备能力评分.md. Shorter response times score higher.
    constexpr FAxis RiderAxes[] = {{TEXT("极速"), TEXT("km/h"), 0, 0, 8},    {TEXT("加速度"), TEXT("m/s²"), 2, 0, .8},
                                   {TEXT("落地容错"), TEXT("°"), 0, 0, 8},   {TEXT("冲刺消耗"), TEXT("%"), 0, 0, -16},
                                   {TEXT("对抗抗性"), TEXT("%"), 0, 0, 100}, {TEXT("空中横滚"), TEXT("r/s"), 2, 0, .8}};
    constexpr FAxis BikeAxes[] = {
        {TEXT("极速"), TEXT("km/h"), 0, 68, 82},    {TEXT("加速度"), TEXT("m/s²"), 2, 3, 4.4},
        {TEXT("转向响应"), TEXT("s"), 2, .34, .15}, {TEXT("落地保速"), TEXT("%"), 0, 68, 92},
        {TEXT("制动距离"), TEXT("m"), 2, 11, 7},    {TEXT("空中横滚"), TEXT("r/s"), 2, .7, 1.12}};
    constexpr FAxis BoardAxes[] = {
        {TEXT("极速"), TEXT("km/h"), 0, 64, 84},  {TEXT("换刃响应"), TEXT("s"), 2, .48, .22},
        {TEXT("抓边"), TEXT("g"), 2, .62, .98},   {TEXT("落地保速"), TEXT("%"), 0, 66, 90},
        {TEXT("制动距离"), TEXT("m"), 1, 18, 10}, {TEXT("空中横滚"), TEXT("r/s"), 2, .76, 1.22}};
    constexpr FAxis SkiAxes[] = {
        {TEXT("极速"), TEXT("km/h"), 0, 70, 93}, {TEXT("换刃响应"), TEXT("s"), 2, .45, .19},
        {TEXT("抓边"), TEXT("g"), 2, .68, 1.08}, {TEXT("落地保速"), TEXT("%"), 0, 68, 92},
        {TEXT("制动距离"), TEXT("m"), 1, 17, 9}, {TEXT("空中横滚"), TEXT("r/s"), 2, .65, 1.08}};

    struct FCanvas
    {
        const FGeometry& Geo;
        FSlateWindowElementList& List;
        int32 Layer;
        const FSlateBrush* Solid = FCoreStyle::Get().GetBrush("WhiteBrush");
        TSharedRef<FSlateFontMeasure> Fonts = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();

        FPaintGeometry At(V P, V Size) const;
        void Box(V P, V Size, Color Tint, float Radius = 0);
        void Fade(V P, V Size, Color From, Color To, bool bAcross = false);
        void Stroke(TArray<V> Points, Color Tint, float Width = 2);
        float Text(V P, const FString& Str, int32 Size, Color Tint = White, float Align = .5f, float Limit = 1920);
        void Rank(V P, const FRidgeRating& Rating, float Scale);
        float NamedRank(V P, const FRidgeChoice& Choice, int32 Size, float Scale, float MaxWidth,
                        bool bCentered = false, Color Tint = White);
        void Radar(V Center, const FRidgeRating& Stats, const FAxis* Axes, bool bSplit);
        void Chevron(V P, int32 Direction, Color Tint, float Size = 8);
        void CameraHint(V P, bool bMouse, bool bZoom, bool bCompact);
        void Keycap(V P, const FString& Label, bool Shoulder = false);
        void BrowserKey(V P, EDevice Device, bool Back = false);
        void Pair(V P, EDevice Device, bool Cards);
        void Confirm(V P, EDevice Device);
    };
} // namespace Loadout
