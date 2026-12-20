#include "RidgeHUD.h"
#include "Simulation/Common/RideUnits.h"
#include "Framework/RidgeGameMode.h"
#include "Launch/RidgeLaunch.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Vehicles/Bike/RidgeBike.h"

void ARidgeHUD::DrawDiagnostics(const ARidgeBike& Bike,const ARidgeGameMode& Mode,int32 Seat)
{
    const FRideTrace* Trace=Mode.Trace(Seat);
    if (!Trace) return;
    const auto& Sim=Bike.GetSimulation();
    const auto& S=Sim.GetState();
    const auto& C=FRidgeLaunch::Get();
    const TCHAR* Pages[]={TEXT("PHYSICS"),TEXT("CONTACT"),TEXT("EVENTS")};
    TArray<FString,TInlineAllocator<9>> Lines;
    Lines.Add(FString::Printf(TEXT("P%d   %s    /    %s    #%llu   %.1f fps"),Seat+1,*C.Scene,Pages[Mode.DebugPage],
        Sim.GetStepIndex(),1./FMath::Max(.0001,double(GetWorld()->GetDeltaSeconds()))));
    Lines.Add(FString::Printf(TEXT("XYZ  %.2f   %.2f   %.2f m     yaw %.1f"),RideUnits::ToMeters(S.Position.X),RideUnits::ToMeters(S.Position.Y),RideUnits::ToMeters(S.Position.Z),S.TravelYaw));
    if (Mode.DebugPage==0)
    {
        Lines.Add(FString::Printf(TEXT("%s   %.1f km/h    vz %+.2f m/s    a %+.2f m/s2"),
            S.IsDown()?TEXT("FALL"):S.bGrounded?TEXT("GROUND"):TEXT("AIR"),RideUnits::ToKmh(S.Speed),RideUnits::ToMeters(S.VerticalSpeed),RideUnits::ToMeters(S.Acceleration)));
        Lines.Add(FString::Printf(TEXT("Grade %+.1f%%    pitch %+.1f    clearance %.2f m"),S.Grade*100.,S.Pitch,(S.Position.Z-S.Support.Height)*.01));
        Lines.Add(TEXT("Input  ")+Trace->LastInput);
        Lines.Add(TEXT("Lift  ")+(Trace->LastLaunch.IsEmpty() ? FString(TEXT("-")) : Trace->LastLaunch));
        Lines.Add(TEXT("Hit   ")+(Trace->LastImpact.IsEmpty() ? FString(TEXT("-")) : Trace->LastImpact));
    }
    else if (Mode.DebugPage==1)
    {
        const auto Ground=RideSurface::Support(S.Position);
        const FVector N=FVector(-Ground.Gradient,1.).GetSafeNormal();
        Lines.Add(FString::Printf(TEXT("Terrain %.2f m    normal %.2f  %.2f  %.2f"),Ground.Height*.01,N.X,N.Y,N.Z));
        Lines.Add(FString::Printf(TEXT("Axle gaps (cm)    front %.2f   rear %.2f    lean %.1f"),S.Support.FrontGap,S.Support.RearGap,S.Lean));
        Lines.Add(FString::Printf(TEXT("Impact %d    slope %.1f    load %.1f    fall cause %d"),int32(S.Impact.Kind),S.Impact.SlopeAngle,S.Impact.Load,int32(S.Recovery.Cause)));
        Lines.Add(Trace->LastImpact);
        const auto& Scene=C.World.Contacts.ForQuery();
        if (!Scene.Bodies.IsEmpty())
        {
            const auto& Points=C.World.InspectionPoints;
            const FString Station=Points.IsValidIndex(Mode.InspectionIndex) ? Points[Mode.InspectionIndex].Name : C.Spawn;
            Lines.Add(FString::Printf(TEXT("[ ] %s    Home reset    Ins view %d"),*Station,Mode.ContactView));
            const auto& Hit=S.WorldHit;
            if (Scene.Bodies.IsValidIndex(Hit.Body))
            {
                const auto& Body=Scene.Bodies[Hit.Body];
                Lines.Add(FString::Printf(TEXT("#%llu   %s   %s   %s"),Hit.Step,*Scene.Label(Body.Id),
                    *Scene.Materials[Body.Material].Name.ToString(),*Hit.Part.ToString()));
                Lines.Add(FString::Printf(TEXT("Hit m   %.2f   %.2f   %.2f    N %.2f %.2f %.2f"),
                    Hit.Point.X*.01,Hit.Point.Y*.01,Hit.Point.Z*.01,Hit.Normal.X,Hit.Normal.Y,Hit.Normal.Z));
            }
        }
    }
    else
    {
        for (int32 I=FMath::Max(0,Trace->Events.Num()-5); I<Trace->Events.Num(); ++I) Lines.Add(Trace->Events[I]);
        if (Trace->Events.IsEmpty()) Lines.Add(TEXT("Waiting for first event"));
    }
    Lines.Add(FString::Printf(TEXT("%.2fx  Pause  . step  , slow  PgDn  F10 save"),Mode.DebugRate()));
    // Keep the rider and both wheel contacts clear even in a narrow split viewport.
    const float W=FMath::Min(Canvas->ClipX*.42f,520.f);
    const float Scale=FMath::Clamp((W-16.f)/305.f,.72f,1.f);
    const float X=Canvas->ClipX-W-10.f, Y=FMath::Max(8.f,Canvas->ClipY-166.f-Scale*Lines.Num()*19.f);
    DrawRect(FLinearColor(.005f,.012f,.022f,.94f),X,Y,W,Scale*Lines.Num()*19.f+14.f);
    for (int32 I=0;I<Lines.Num();++I)
    {
        float Width=0,Height=0;
        GetTextSize(Lines[I],Width,Height,GEngine->GetSmallFont());
        const float Size=FMath::Min(Scale,(W-20.f)/FMath::Max(1.f,Width));
        DrawText(Lines[I],I==0 ? FLinearColor(.34f,.94f,.78f) : FLinearColor::White,
            X+10.f,Y+6.f+Scale*19.f*I,GEngine->GetSmallFont(),Size);
    }
}
