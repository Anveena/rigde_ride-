#include "LoadoutCanvas.h"
#include "Brushes/SlateRoundedBoxBrush.h"

namespace Loadout
{
    FPaintGeometry FCanvas::At(V P, V Size) const
    {
        return Geo.ToPaintGeometry(Size, FSlateLayoutTransform(P));
    }

    void FCanvas::Box(V P, V Size, Color Tint, float Radius)
    {
        if (Radius > 0)
        {
            const FSlateRoundedBoxBrush Rounded(White, Radius);
            Draw::MakeBox(List, Layer++, At(P, Size), &Rounded, Normal, Tint);
        }
        else
            Draw::MakeBox(List, Layer++, At(P, Size), Solid, Normal, Tint);
    }

    void FCanvas::Fade(V P, V Size, Color From, Color To, bool bAcross)
    {
        Draw::MakeGradient(List, Layer++, At(P, Size),
                           {FSlateGradientStop(V::ZeroVector, From), FSlateGradientStop(Size, To)},
                           bAcross ? Orient_Vertical : Orient_Horizontal);
    }

    void FCanvas::Stroke(TArray<V> Points, Color Tint, float Width)
    {
        Draw::MakeLines(List, Layer++, Geo.ToPaintGeometry(), MoveTemp(Points), Normal, Tint, true, Width);
    }

    float FCanvas::Text(V P, const FString& Str, int32 Size, Color Tint, float Align, float Limit)
    {
        FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), Size);
        V Extent(Fonts->Measure(Str, Font));
        if (Extent.X > Limit)
        {
            Font.Size = FMath::FloorToInt(Size * Limit / Extent.X);
            Extent = V(Fonts->Measure(Str, Font));
        }
        P -= V(Extent.X * Align, Extent.Y * .5f);
        Draw::MakeText(List, Layer++, At(P + V(0, 2), Extent), Str, Font, Normal, RGB(0x000000, .55f));
        Draw::MakeText(List, Layer++, At(P, Extent), Str, Font, Normal, Tint);
        return Extent.X;
    }

    void FCanvas::Rank(V P, const FRidgeRating& Rating, float Scale)
    {
        const Color Tint = Rating.Color();
        const bool bLightText = Rating.Score >= 68 && Rating.Score < 100;
        Box(P - V(0, 21) * Scale, V(116, 42) * Scale, Tint);
        Box(P + V(46, -19) * Scale, V(68, 38) * Scale, Ink);
        Text(P + V(23, 0) * Scale, Rating.Grade(), 20 * Scale, bLightText ? White : Ink);
        Text(P + V(80, 0) * Scale, FString::FromInt(Rating.Score), 20 * Scale);
    }

    float FCanvas::NamedRank(V P, const FRidgeChoice& Choice, int32 Size, float Scale, float MaxWidth,
                        bool bCentered, Color Tint)
    {
        const float LabelWidth = MaxWidth - 134 * Scale;
        if (bCentered)
        {
            const auto Font = FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), Size);
            P.X -= (FMath::Min(float(Fonts->Measure(Choice.Name, Font).X), LabelWidth) + 134 * Scale) / 2;
        }
        P.X += Text(P, Choice.Name, Size, Tint, 0, LabelWidth) + 18 * Scale;
        if (!Choice.bDisplayOnly) Rank(P, Choice.Stats, Scale);
        return P.X + 116 * Scale;
    }

    void FCanvas::Radar(V Center, const FRidgeRating& Stats, const FAxis* Axes, bool bSplit)
    {
        const float R = bSplit ? 111 : 157;
        const Color Tint = Stats.Color();
        auto Point = [=](int32 I, float Radius) {
            const float A = I * UE_PI / 3;
            return Center + V(FMath::Sin(A), -FMath::Cos(A)) * Radius;
        };
        for (int32 Ring = 1; Ring <= 5; ++Ring)
        {
            TArray<V> Grid;
            for (int32 I = 0; I <= 6; ++I)
                Grid.Add(Point(I, R * Ring / 5));
            Stroke(MoveTemp(Grid), White.CopyWithNewOpacity(Ring == 5 ? .52f : .21f), 1.5f);
        }
        TArray<V> Shape;
        TArray<FSlateVertex> Vertices;
        TArray<SlateIndex> Indices;
        const FColor Fill =
            Tint.CopyWithNewOpacity(Stats.Score >= 68 && Stats.Score < 100 ? .36f : .24f).ToFColorSRGB();
        auto Vertex = [&](V P) {
            Vertices.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(Geo.GetAccumulatedRenderTransform(), P,
                                                                            V(.5f, .5f), Fill));
        };
        Vertex(Center);
        for (int32 I = 0; I < 6; ++I)
        {
            const FAxis& Axis = Axes[I];
            const double Value = Stats.Values[I];
            const float Length = FMath::Clamp((Value - Axis.Low) / (Axis.High - Axis.Low), 0., 1.);
            const V Edge = Point(I, R);
            Stroke({Center, Edge}, White.CopyWithNewOpacity(.26f), 1.5f);
            Shape.Add(Point(I, R * Length));
            Vertex(Shape.Last());
            Indices.Add(0);
            Indices.Add(I + 1);
            Indices.Add((I + 1) % 6 + 1);
            const bool bPole = I % 3 == 0;
            const V Label = Edge + V(bPole ? 0 : (I < 3 ? 1 : -1) * (bSplit ? 66 : 98),
                                     (Edge.Y < Center.Y ? -1 : 1) * (bPole ? (bSplit ? 43 : 55) : 11));
            Text(Label - V(0, bSplit ? 14 : 18), Axis.Name, bSplit ? 15 : 18, Muted);
            const FString Number = FString::Printf(
                TEXT("%s%.*f"), Axes == RiderAxes && Value > 0 ? TEXT("+") : TEXT(""), Axis.Decimals, Value);
            const int32 Size = bSplit ? 17 : 22;
            const int32 Small = bSplit ? 12 : 15;
            const float UnitWidth =
                Fonts->Measure(FString(Axis.Unit), FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), Small)).X;
            const V Pos = Label + V(-.5f * UnitWidth, bSplit ? 14 : 17);
            const float W = Text(Pos, Number, Size);
            Text(Pos + V(.5f * W + 3, 3), Axis.Unit, Small, Muted, 0);
        }
        Draw::MakeCustomVerts(List, Layer++, FSlateApplication::Get().GetRenderer()->GetResourceHandle(*Solid),
                              Vertices, Indices, nullptr, 0, 0);
        const V First = Shape[0];
        Shape.Add(First);
        Stroke(Shape, Tint, 4);
        for (int32 I = 0; I < 6; ++I)
        {
            Box(Shape[I] - V(6, 6), V(12, 12), Tint, 6);
            Box(Shape[I] - V(4, 4), V(8, 8), White, 4);
        }
    }

    void FCanvas::Chevron(V P, int32 Direction, Color Tint, float Size)
    {
        Stroke({P + V(-Direction * Size, -Size), P, P + V(-Direction * Size, Size)}, Tint, 3);
    }

    void FCanvas::CameraHint(V P, bool bMouse, bool bZoom, bool bCompact)
    {
        if (bMouse)
        {
            Box(P - V(14, 21), V(28, 42), White, 14);
            Box(P - V(12, 19), V(24, 38), Ink, 12);
            if (!bZoom) Box(P - V(11, 18), V(11, 16), White, 5);
            Box(P - V(4, 16), V(8, 13), Ink, 4);
            Box(P - V(2, 14), V(4, 9), bZoom ? White : Muted, 2);
            Stroke({P + V(-12, -1), P + V(12, -1)}, White, 1.5f);
        }
        else
        {
            Box(P - V(16, 11), V(32, 32), Muted, 16);
            Box(P - V(18, 18), V(36, 36), White, 18);
            Box(P - V(16, 16), V(32, 32), RGB(0x23272d), 16);
            Text(P, bZoom ? TEXT("LS") : TEXT("RS"), 13);
            if (!bZoom)
            {
                Chevron(P - V(28, 0), -1, White, 5);
                Chevron(P + V(28, 0), 1, White, 5);
            }
        }
        if (!bMouse || bZoom)
        {
            for (float Y : {-1.f, 1.f})
                Stroke({P + V(-5, 24 * Y), P + V(0, 28 * Y), P + V(5, 24 * Y)}, White, 2);
        }
        const FString Label = bMouse && !bCompact ? (bZoom ? TEXT("滚轮缩放") : TEXT("拖动环视"))
                                                  : (bZoom ? TEXT("缩放") : TEXT("环视"));
        Text(P + V(bMouse ? 25 : 38, 0), Label, bCompact ? 16 : 18, Muted, 0);
    }

    void FCanvas::Keycap(V P, const FString& Label, bool Shoulder)
    {
        const float W = Label.Len() > 1 ? 52 : 37;
        Box(P - V(W * .5f, 17), V(W, 34), Muted, Shoulder ? 11 : 6);
        Box(P - V(W * .5f - 2, 15), V(W - 4, 29), RGB(0x171920), Shoulder ? 9 : 4);
        if (Label == TEXT("Left") || Label == TEXT("Right"))
        {
            const float Sign = Label == TEXT("Left") ? -1.f : 1.f;
            Stroke({P - V(Sign * 10, 0), P + V(Sign * 10, 0)}, White, 2);
            Chevron(P + V(Sign * 10, 0), Sign, White, 6);
        }
        else
            Text(P - V(0, 1), Label, 14);
    }

    void FCanvas::BrowserKey(V P, EDevice Device, bool Back)
    {
        if (Device == EDevice::Mouse)
        {
            Keycap(P, Back ? TEXT("Esc") : TEXT("X"));
            return;
        }
        const bool PS = Device == EDevice::PS;
        const Color Tint = RGB(Back ? 0xff786e : PS ? 0xff9fc8 : 0x62baff);
        Box(P - V(18, 18), V(36, 36), Tint, 18);
        Box(P - V(16, 16), V(32, 32), RGB(0x20232a), 16);
        if (!PS)
            Text(P, Back ? TEXT("B") : TEXT("X"), 18, Tint);
        else if (Back)
        {
            Box(P - V(11, 11), V(22, 22), Tint, 11);
            Box(P - V(8, 8), V(16, 16), RGB(0x20232a), 8);
        }
        else
            Stroke({P + V(-9, -9), P + V(9, -9), P + V(9, 9), P + V(-9, 9), P + V(-9, -9)}, Tint, 3);
    }

    void FCanvas::Pair(V P, EDevice Device, bool Cards)
    {
        const bool PS = Device == EDevice::PS;
        const bool Mouse = Device == EDevice::Mouse;
        Keycap(P - V(31, 0),
               Mouse   ? TEXT("Left")
               : Cards ? (PS ? TEXT("L1") : TEXT("LB"))
                       : (PS ? TEXT("L2") : TEXT("LT")),
               !Mouse);
        Keycap(P + V(31, 0),
               Mouse   ? TEXT("Right")
               : Cards ? (PS ? TEXT("R1") : TEXT("RB"))
                       : (PS ? TEXT("R2") : TEXT("RT")),
               !Mouse);
    }

    void FCanvas::Confirm(V P, EDevice Device)
    {
        Text(P, TEXT("确认"), 26, White, 0);
        P.X += 108;
        if (Device == EDevice::Mouse)
        {
            Box(P - V(23, 20), V(103, 40), White, 6);
            Box(P - V(21, 18), V(99, 34), Ink, 5);
            Text(P + V(13, -1), TEXT("Enter"), 16);
            Stroke({P + V(68, -10), P + V(68, 1), P + V(49, 1)}, White, 2);
            Chevron(P + V(49, 1), -1, White, 6);
            return;
        }
        const bool bPS = Device == EDevice::PS;
        Box(P - V(22, 22), V(44, 44), RGB(bPS ? 0xadc8e8 : 0x9cc577), 22);
        Box(P - V(20, 20), V(40, 40), RGB(0x21232a), 20);
        if (bPS)
        {
            for (float Y : {-11.f, 11.f})
                Stroke({P - V(11, Y), P + V(11, Y)}, RGB(0x86beff), 4);
        }
        else
            Text(P, TEXT("A"), 23, RGB(0x92e540));
    }
} // namespace Loadout

const TCHAR* FRidgeRating::Grade() const
{
    return Score == 100  ? TEXT("EX")
           : Score >= 80 ? TEXT("S")
           : Score >= 68 ? TEXT("A")
           : Score >= 56 ? TEXT("B")
                         : TEXT("C");
}

FLinearColor FRidgeRating::Color() const
{
    switch (Grade()[0])
    {
    case 'E':
        return Loadout::RGB(0xff8000);
    case 'S':
        return Loadout::RGB(0xa335ee);
    case 'A':
        return Loadout::RGB(0x0070dd);
    case 'B':
        return Loadout::RGB(0x1eff00);
    default:
        return FLinearColor::White;
    }
}
