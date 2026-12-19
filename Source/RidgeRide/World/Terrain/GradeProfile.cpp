#include "GradeProfile.h"
#include "WorldDefinition.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"

UMaterialInstanceDynamic* GradeProfile::Build(UProceduralMeshComponent& Mesh, UMaterialInterface* Base)
{
    enum { Verge, Road, Edge, Paint, Orange, Dark, Bank, Ridge, MixedRoad, Count };
    const FLinearColor Colors[Count] = {
        {.09f,.16f,.16f}, {.095f,.12f,.155f}, {.015f,.66f,.63f},
        {.86f,.90f,.84f}, {1.f,.28f,.035f}, {.016f,.032f,.052f},
        {.13f,.22f,.23f}, {.18f,.29f,.34f}, {.095f,.12f,.155f}
    };
    struct FBatch
    {
        TArray<FVector> Points, Normals;
        TArray<int32> Indices;
    } Batches[Count];
    auto Quad = [&](int32 Color, FVector A, FVector B, FVector C, FVector D)
    {
        auto& Batch = Batches[Color];
        const int32 N = Batch.Points.Num();
        Batch.Points.Append({A,B,C,D});
        Batch.Indices.Append({N,N+1,N+2,N+2,N+1,N+3});
        const FVector Normal = FVector::CrossProduct(C-A,B-A).GetSafeNormal();
        for (int32 J = 0; J < 4; ++J) Batch.Normals.Add(Normal);
    };
    const auto& Course=FRideWorld::Get();
    auto Point = [&Course](double X, double Y, double Lift)
    {
        double Grade;
        return FVector(X,Y,Height(Course,X,Grade) + Lift);
    };
    auto Strip = [&](int32 Color, double X, double Next, double Y, double Right, double Lift = 0.)
    {
        Quad(Color, Point(X,Y,Lift), Point(X,Right,Lift), Point(Next,Y,Lift), Point(Next,Right,Lift));
    };
    // A sideways bike can reach past the center clamp. Keep the full wheel
    // and rider on the sampled surface before the decorative bank rises.
    const double End=Course.EndX;
    if (!Course.HasDrills() && Course.SnowBands.IsEmpty())
    {
        for (int32 I=1; I<Course.Profile.Num(); ++I)
            Strip(Road,Course.Profile[I-1].X,Course.Profile[I].X,-Course.HalfWidth,Course.HalfWidth);
        const auto& B=Batches[Road];
        const int32 Index=Mesh.GetNumSections();
        Mesh.CreateMeshSection_LinearColor(Index,B.Points,B.Indices,B.Normals,{},{},{},false);
        Mesh.CreateDynamicMaterialInstance(Index,Base)->SetVectorParameterValue(TEXT("Color"),Colors[Road]);
        return nullptr;
    }
    const double BankStart=Course.HalfWidth+150.;
    const auto& Rows = FRideWorld::Get().Profile;
    for (int32 I = 1; I < Rows.Num(); ++I)
    {
        const double X = Rows[I-1].X, Next = Rows[I].X;
        Strip(Course.InSnowBand(X) ? MixedRoad : Road,X,Next,-800.,800.);
        for (double Side : {-1.,1.})
        {
            auto Band = [&](int32 Color, double A, double B)
            {
                Strip(Color,X,Next,Side < 0 ? -B : A,Side < 0 ? -A : B);
            };
            Band(Edge,800.,825.);
            Band(Dark,825.,910.);
            Band(Verge,910.,BankStart);
        }
    }
    // The outer banks are scenery beyond the lateral simulation bounds.
    // Match the road profile at the seam, including the short ramp faces.
    for (double Side : {-1.,1.})
    {
        auto BankPoint = [Side, &Point, BankStart](double X, int32 Band)
        {
            const double Offset[] = {BankStart, 7600., 14500., 35000.};
            const double Rise[] = {0., 960., 2700., 6400.};
            const double Phase = X*.00023 + Side*1.7 + Band;
            const double Wave = 1. + .28*FMath::Sin(Phase) + .17*FMath::Sin(Phase*2.4);
            return Point(X, Side*Offset[Band], Wave*Rise[Band]);
        };
        for (int32 I = 1; I < Rows.Num(); ++I)
        for (double X = Rows[I-1].X; X < Rows[I].X; X += 2000.)
        {
            const double Next = FMath::Min(X+2000.,Rows[I].X);
            for (int32 J = 0; J < 3; ++J)
            {
                const int32 A = Side < 0 ? J+1 : J, B = Side < 0 ? J : J+1;
                Quad(J == 0 ? Bank : Ridge, BankPoint(X,A), BankPoint(X,B), BankPoint(Next,A), BankPoint(Next,B));
            }
        }
    }
    Strip(Verge,End,End+50000.,-35000.,35000.);
    // Keep a small depth bias for distant paint. Each 1 m ramp face
    // needs its own strip so a dash cannot bridge the curved approach.
    constexpr double PaintLift = .5;
    for (double X = 0.; X < End; X += 1000.)
    {
        Strip(Paint,X,X+100.,-6.,6.,PaintLift);
        Strip(Paint,X+100.,X+180.,-6.,6.,PaintLift);
        for (double Side : {-1.,1.})
        {
            const double Y = Side * 725.;
            Strip(Paint,X,X+20.,Y-70.,Y+70.,PaintLift);
        }
    }
    auto Gate = [&](double X, int32 Color)
    {
        Strip(Color,X-50.,X,-800.,800.,PaintLift);
        // Riders can cross the shoulder, so paint the distance markers
        // within its dark strip instead of riding through upright signs.
        for (double Y : {-867.5,867.5})
        for (int32 I = 0; I < 5; ++I)
        {
            const double Begin = X - 190. + I * 38.;
            Strip(I == 0 || I == 3 ? Paint : Color,Begin,Begin+38.,Y-39.,Y+39.,PaintLift);
        }
    };
    for (const auto& Ramp : Course.Ramps)
    {
        const double Start=Ramp.X, Lip=Ramp.Y-Start;
        Gate(Start,Edge);
        Gate(Start+Lip,Orange);
        for (double X = Start+Lip-1200.; X < Start+Lip-100.; X += 300.)
        for (double Y : {-380.,380.})
        for (double Side : {-1.,1.})
        {
            const double A = Side < 0 ? Y-190. : Y, B = A+190.;
            // The entire arrow fits a single face, including its stroke.
            const double P = Side < 0 ? X : X+65., Q = Side < 0 ? X+65. : X;
            Quad(Orange,Point(P,A,PaintLift),Point(Q,B,PaintLift),
                Point(P+35.,A,PaintLift),Point(Q+35.,B,PaintLift));
        }
    }
    for (const auto& Straight : Course.Straights)
    {
        const double Start=Straight.X;
        for (int32 I = 0; 10000.*I < Course.TimedLength; ++I) Gate(Start+10000.*I,I == 1 ? Orange : Edge);
        const double X = Start+Course.TimedLength;
        Gate(X,Orange);
        for (int32 I = 0; I < 20; ++I)
        for (int32 J = 0; J < 2; ++J)
            Strip((I+J)%2 ? Paint : Dark,X-210.+J*80.,X-130.+J*80.,-800.+I*80.,-720.+I*80.,PaintLift);
    }
    UMaterialInstanceDynamic* MixedMaterial = nullptr;
    for (int32 I = 0; I < Count; ++I)
    {
        const int32 Index = Mesh.GetNumSections();
        auto& B = Batches[I];
        Mesh.CreateMeshSection_LinearColor(Index,B.Points,B.Indices,B.Normals,{}, {}, {},false);
        auto* Material = Mesh.CreateDynamicMaterialInstance(Index,Base);
        Material->SetVectorParameterValue(TEXT("Color"),Colors[I]);
        if (I == MixedRoad) MixedMaterial = Material;
    }
    return MixedMaterial;
}
