#include "RidgeHUD.h"
#include "RidgeHUDFrame.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "Framework/RidgeGameMode.h"

void ARidgeHUD::DrawTrailGuide(const ARidgeBike& Bike, const FLinearColor& Accent)
{
    const auto& Trail = Bike.GetTrailView();
    if (Trail.Segment == INDEX_NONE || Bike.GetBikeState().IsDown()) return;
    const FVector2D Here(Bike.GetActorLocation());
    const FLinearColor Ink(.008f,.024f,.03f,.85f);
    const FVector2D Aim = (Trail.Distance > 1200. ? Trail.Closest : Trail.Ahead) - Here;
    if (Aim.SizeSquared() < 10000.) return;
    const double Bearing = FMath::FindDeltaAngleDegrees(Bike.GetActorRotation().Yaw, FVector(Aim,0.).Rotation().Yaw);
    if (Trail.Distance <= 1200. && FMath::Abs(Bearing) <= 55.) return;
    // This cue is relative to steering, like the minimap, even during free look.
    const float X = Canvas->ClipX * .5f;
    DrawRect(Ink,X-72,124,144,32);
    const FVector2D Dir = FVector2D(0.,-1.).GetRotated(Bearing);
    const FVector2D End = FVector2D(X-54.,140.) + Dir * 10.;
    const FVector2D Tail = End - Dir * 20.;
    DrawLine(Tail.X,Tail.Y,End.X,End.Y,Accent,3.f);
    for (double Side : {-1.,1.})
    {
        const FVector2D Wing = End - Dir.GetRotated(38.*Side) * 10.;
        DrawLine(End.X,End.Y,Wing.X,Wing.Y,Accent,3.f);
    }
    DrawText(FString::Printf(TEXT("TRAIL   %.0f m"),Aim.Size()*.01),Accent,X-34,132,GEngine->GetSmallFont());
}

void ARidgeHUD::DrawRoute(const FRidgeHUDFrame& View)
{
    const auto& State = View.State;
    const auto Path=RideSurface::Guide();
    if (View.ShowGuide) DrawTrailGuide(*View.Bike, View.Accent);
    const FVector2D Center(Canvas->ClipX-100.,102.), Here(State.Position);
    const FVector2D Forward(FRotator(0.,State.Yaw,0.).Vector()), Right(-Forward.Y,Forward.X);
    auto Local=[&](FVector2D Delta) {
        return FVector2D(Delta|Right,-(Delta|Forward));
    };
    const FVector2D Goal=Local(Path.Last()-Here);
    DrawRect(FLinearColor(.012f,.023f,.03f,.8f),Center.X-84,16,168,198);
    const FVector2D ToLine=View.Bike->GetTrailView().Closest-Here;
    for (int32 K=1; K<Path.Num(); ++K)
    {
        const double D=(Path[K]-Here).SizeSquared();
        if (D>FMath::Square(25000.)) continue;
        const FVector2D A=Center+Local(Path[K-1]-Here)*.003, B=Center+Local(Path[K]-Here)*.003;
        DrawLine(A.X,A.Y,B.X,B.Y,FLinearColor(.92f,.9f,.74f),2.f);
    }
    // Trail anchors are guide indices. Only the first (practice) fork
    // follows a bowed line, reproduced from the same offset as trails.py.
    for (const FIntPoint Fork : RideSurface::Forks())
    {
        const FVector2D Start=Path[Fork.X]-Here, End=Path[Fork.Y]-Here;
        if (Start.SizeSquared()>FMath::Square(85000.)) continue;
        const FVector2D Along=(End-Start).GetSafeNormal(), Side(-Along.Y,Along.X);
        FVector2D Prev=Start;
        for (int32 J=1;J<=48;++J)
        {
            const double T=J/48.;
            FVector2D Next=FMath::Lerp(Start,End,T);
            if (Fork.X==10) Next+=Side*(1900.*FMath::Sin(UE_DOUBLE_PI*T));
            if (Next.SizeSquared()<FMath::Square(25000.))
            {
                const FVector2D A=Center+Local(Prev)*.003, B=Center+Local(Next)*.003;
                DrawLine(A.X,A.Y,B.X,B.Y,FLinearColor(1.f,.43f,.035f),2.f);
            }
            Prev=Next;
        }
    }
    if (ToLine.SizeSquared()>FMath::Square(22000.))
    {
        const FVector2D Edge=Center+Local(ToLine).GetSafeNormal()*70.;
        DrawRect(FLinearColor::White,Edge.X-3,Edge.Y-3,6,6);
    }
    const FVector2D Gate=Center+Goal.GetSafeNormal()*FMath::Min(74.,Goal.Size()*.003);
    DrawRect(View.Accent,Gate.X-4,Gate.Y-4,8,8);
    // Keep the bike heading fixed on the map and show the independent view direction.
    const FVector2D Sight = FVector2D(0., -1.).GetRotated(View.ViewYaw);
    const FVector2D Tip = Center + Sight * 39.;
    if (FMath::Abs(FMath::UnwindDegrees(View.ViewYaw)) > 3.)
    {
        DrawLine(Center.X, Center.Y, Tip.X, Tip.Y, View.Color, 1.5f);
        for (double Side : {-1., 1.})
        {
            const FVector2D Wing = Tip - Sight.GetRotated(Side * 32.) * 9.;
            DrawLine(Tip.X, Tip.Y, Wing.X, Wing.Y, View.Color, 2.f);
        }
    }
    for (double Side : {-1.,1.}) DrawLine(Center.X,Center.Y-7,Center.X+Side*6,Center.Y+6,View.Color,3.f);
    if (!RideSurface::Course().AltitudeBase.IsSet())
    {
        const auto& Trail=View.Bike->GetTrailView();
        const int32 Next=FMath::Clamp(Trail.Segment+1,1,Path.Num()-1);
        double Remaining=(Path[Next]-Trail.Closest).Size();
        for (int32 K=Next+1; K<Path.Num(); ++K) Remaining+=(Path[K]-Path[K-1]).Size();
        DrawText(FString::Printf(TEXT("TRAIL   %.2f km"),Remaining*.00001),View.Accent,Center.X-74,177,GEngine->GetSmallFont());
        DrawText(FString::Printf(TEXT("DROP   %.0f m"),-State.Position.Z*.01),View.Color,Center.X-74,193,GEngine->GetSmallFont());
    }
    else
    {
        DrawText(FString::Printf(TEXT("GOAL   %.2f km"),Goal.Size()*.00001),View.Accent,Center.X-74,177,GEngine->GetSmallFont());
        DrawText(FString::Printf(TEXT("ALT   %.0f m"),RideSurface::Course().AltitudeBase.GetValue()+State.Position.Z*.01),View.Color,Center.X-74,193,GEngine->GetSmallFont());
    }
}
