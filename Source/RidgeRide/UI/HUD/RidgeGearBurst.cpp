#include "RidgeHUD.h"
#include "Engine/Canvas.h"

// An equipment-sized comic puff. The entire effect is batched in one canvas item.
void ARidgeHUD::DrawGearBurst(FVector2D Anchor,double Phase)
{
    using V = FVector2D;
    using C = FLinearColor;
    const C Ink(.012f,.015f,.042f), Coral(1.f,.105f,.033f), Sun(1.f,.72f,.026f), Paper(1.f,.994f,.81f);
    const double ViewScale = FMath::Min(double(Canvas->ClipY)/720.,double(Canvas->ClipX)/540.);
    const double Pop = .83 + .32 * FMath::SmoothStep(0.,.21,Phase) - .15 * FMath::SmoothStep(.21,.45,Phase);
    const double End = 1. - FMath::SmoothStep(.61,1.,Phase);
    const double Size = ViewScale * Pop * End;
    if (Size < .015) return;
    Anchor.Y -= ViewScale * 46. * Phase;
    const auto Point = [&](V P) { return Anchor + Size * V(P.X + .09 * P.Y,P.Y - .09 * P.X); };
    TArray<FCanvasUVTri> Mesh;
    Mesh.Reserve(850);
    auto Triangle = [&](V A,V B,V D,C Color)
    {
        auto& Tri = Mesh.AddDefaulted_GetRef();
        Tri.V0_Pos = Point(A);
        Tri.V1_Pos = Point(B);
        Tri.V2_Pos = Point(D);
        Tri.V0_UV = Tri.V1_UV = Tri.V2_UV = V::ZeroVector;
        Tri.V0_Color = Tri.V1_Color = Tri.V2_Color = Color;
    };
    const auto Polar = [](double Angle){return V(FMath::Cos(Angle),FMath::Sin(Angle));};
    auto Dot = [&](V Center,double Radius,C Color)
    {
        for (int32 J=0;J<12;++J)
            Triangle(Center,Center+Polar(J*UE_DOUBLE_PI/6.)*Radius,Center+Polar((J+1)*UE_DOUBLE_PI/6.)*Radius,Color);
    };
    // Expanding sparks and small satellite puffs.
    for (int32 I=0;I<11;++I)
    {
        const V Ray = Polar(I*2.*UE_DOUBLE_PI/11.+.19);
        const V Right(-Ray.Y,Ray.X);
        const V Start = Ray * V(118.,64.);
        const V Center = Start + Ray * (29.*Phase);
        if (I%3==0)
        {
            Dot(Center,9.,Ink);
            Dot(Center,6.,Paper);
        }
        else
        {
            Triangle(Center+Right*6.,Center+Ray*(I%2 ? 25. : 17.),Center-Right*6.,Ink);
            Triangle(Center+Right*3.,Center+Ray*(I%2 ? 18. : 11.),Center-Right*3.,Sun);
        }
    }
    // Scalloped outer cloud, hot burst and cream centre.
    const auto Fan = [&](double Radius,C Color,bool Star)
    {
        const auto Vertex = [&](int32 I)
        {
            const double A = 2.*UE_DOUBLE_PI*I / (Star ? 26. : 144.);
            const double K = Star ? (I%2 ? .76 : 1.05+.06*FMath::Sin(A*5.))
                : 1. + .067*FMath::Sin(A*12.+.6) + .024*FMath::Cos(A*7.);
            return Polar(A)*V(110.,56.)*(Radius*K);
        };
        for (int32 I=0; I<(Star ? 26 : 144); ++I)
            Triangle(V::ZeroVector,Vertex(I),Vertex(I+1),Color);
    };
    Fan(1.06,Ink,false);
    Fan(.97,Paper,false);
    Fan(1.12,Ink,true);
    Fan(1.02,Coral,true);
    Fan(.88,Sun,true);

    // Original block lettering in local space, sheared forward and outlined.
    const auto Lettering = [&](double Half,C Color,double Shadow)
    {
        const auto Stroke = [&](V A,V B)
        {
            A += V(-.15*A.Y,Shadow);
            B += V(-.15*B.Y,Shadow);
            const V Along = (B-A).GetSafeNormal()*Half;
            const V Cross(-Along.Y,Along.X);
            A -= Along; B += Along;
            Triangle(A+Cross,A-Cross,B-Cross,Color);
            Triangle(A+Cross,B-Cross,B+Cross,Color);
        };
        const V Paths[] = {
            {-73,15},{-73,-15},{-58,-15},{-53,-11},{-53,-5},{-58,0},{-73,0},
            {-57,0},{-52,5},{-52,11},{-57,15},{-73,15}
        };
        for (int32 I=1;I<UE_ARRAY_COUNT(Paths);++I) Stroke(Paths[I-1],Paths[I]);
        for (double X : {-31.,3.})
        {
            const V Ring[] = {{-10,-9},{-5,-16},{5,-16},{10,-9},{10,9},{5,16},{-5,16},{-10,9},{-10,-9}};
            for (int32 I=1;I<UE_ARRAY_COUNT(Ring);++I) Stroke(Ring[I-1]+V(X,0),Ring[I]+V(X,0));
        }
        Stroke({26,15},{26,-15}); Stroke({26,-15},{39,3});
        Stroke({39,3},{52,-15}); Stroke({52,-15},{52,15});
        Stroke({68,-17},{68,3}); Stroke({68,14},{68,16});
    };
    Lettering(7.,Ink,3.);
    Lettering(7.,Ink,0.);
    Lettering(3.7,Paper,0.);
    Canvas->K2_DrawTriangle(nullptr,MoveTemp(Mesh));
}
