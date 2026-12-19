#if WITH_EDITOR
#include "FieldBake.h"

namespace MountainMap
{
    void FFieldBake::BuildEnvironment()
    {
        // Placement order determines indices used by collision and diagnostics.
        BuildVillage();
        ThickenWoods();
        CopseEdges();
        BuildLift();
        BuildOutcrops();
        BuildLandmarks();
    }

    void FFieldBake::BuildVillage()
    {
        TArray<FVector> Anchors;
        // The terrace runs along +X. Foundations are sunk into the slope.
        auto Wall=[&](FVector A,FVector B,double H,double Radius)
        {
            const int32 Count=FMath::CeilToInt((B-A).Size()/(1.8*Radius));
            for (int32 J=0;J<=Count;++J)
            {
                const FVector P=FMath::Lerp(A,B,double(J)/Count);
                Solids.FindOrAdd(Cell(P)).Add({P-FVector(0,0,H>200 ? 280 : 9),
                    P+FVector(0,0,H),Radius,true});
            }
        };
        FRandomStream R(712);
        for (double Side : {-1.,1.})
        {
            for (int32 J=0;J<9;++J)
            {
                if (J==4 && Side>0.) continue;
                const bool Tall=(J+(Side>0.?1:0))%3!=1;
                const double Scale=R.FRandRange(.84f,1.08f);
                const double X=Line[Plan.Village].X+J*1610.+Side*230.;
                const double Y=Line[Plan.Village].Y+Side*R.FRandRange(1080.f,1480.f);
                FVector P(X,Y,At(X,Y).Height-8.);
                const FRotator Facing(0,Side>0.?180.:0.,0);
                const bool Garage=(J+(Side>0. ? 1 : 0))%3==2;
                auto& List=Garage ? Chalets : Tall ? Lodges : Cottages;
                const FVector Width((Garage ? 500. : Tall ? 566.:417.5)*Scale-21.,0.,0.);
                const FVector Depth(0.,(Garage ? 400. : Tall ? 405.:322.)*Scale-21.,0.);
                const double DoorX=X-Side*(Garage ? -384.8 : Tall ? 0. : -241.)*Scale;
                P.Z=At(DoorX,Y-Side*(Depth.Y+21.)).Height-5.;
                for (double A : {-1.,1.})
                for (double B : {-1.,1.})
                    P.Z=FMath::Min(P.Z,At(X+A*Width.X,Y+B*Depth.Y).Height+280.*Scale-10.);
                List.Emplace(Facing,P,FVector(Scale));
                if ((J==1 || J==3 || J==6 || J==8))
                    Anchors.Add(P+FVector(0,-Side*Depth.Y,(Garage ? 522. : Tall ? 735. : 553.)*Scale));
                const double H=(Garage ? 565. : Tall ? 805.:585.)*Scale;
                for (double S : {-1.,1.})
                {
                    Wall(P+S*Width-Depth,P+S*Width+Depth,H,24.);
                    Wall(P+S*Depth-Width,P+S*Depth+Width,H,24.);
                }
                // Leave the entrance and the alleys between houses open.
                const double VergeY=Line[Plan.Village].Y+Side*646.;
                if (FMath::Abs(Y-VergeY)>Depth.Y+102.)
                {
                    for (double End : {-342.,342.})
                    {
                        const double U=X+End;
                        const FVector A(U-150.,VergeY,At(U-150.,VergeY).Height);
                        const FVector B(U+150.,VergeY,At(U+150.,VergeY).Height);
                        Fences.Emplace((Side>0. ? A-B : B-A).Rotation(),(A+B)*.5,FVector((B-A).Size()/300.,1.,1.));
                        Wall(A,B,91.,10.);
                    }
                }
                if ((J+(Side>0.?1:0))%2==0)
                {
                    const double U=X-640.;
                    const FVector Foot(U,VergeY,At(U,VergeY).Height);
                    Lamps.Emplace(Facing,Foot);
                    Solids.FindOrAdd(Cell(Foot)).Add({Foot-FVector(0,0,20),Foot+FVector(0,0,402),10.,true});
                }
            }
            // Short banks of barriers with wide gaps for cross traffic.
            for (int32 J=0;J<6;++J)
            for (int32 L=0;L<4;++L)
            {
                const double X=Line[Plan.Village+1].X+J*2200.+L*214.+Side*325.;
                const double Y=Line[Plan.Village+1].Y+Side*515.;
                const FVector A(X-105,Y,At(X-105,Y).Height), B(X+105,Y,At(X+105,Y).Height);
                Rails.Emplace((B-A).Rotation(),(A+B)*.5,FVector((B-A).Size()/210.,1.,1.));
                Wall(A,B,95.,11.);
            }
        }
        // Festival bunting hung from opposing gables. Keep the entire
        // carriageway clear of supports and low-hanging decorations.
        for (int32 I=0;I<Anchors.Num()/2;++I)
        {
            const FVector A=Anchors[I],B=Anchors[I+Anchors.Num()/2];
            const FVector Mid=(A+B)*.5;
            if (Mid.Z-At(Mid.X,Mid.Y).Height<556.) continue;
            FVector Last=A;
            for (int32 J=1;J<=24;++J)
            {
                const double T=J/24.;
                const FVector P=FMath::Lerp(A,B,T)-FVector(0.,0.,208.*T*(1.-T));
                const FRotator Riser=(P-Last).Rotation();
                const FVector Pivot=(P+Last)*.5;
                Cables.Emplace(Riser,Pivot,FVector((P-Last).Size()*.01,.025,.025));
                const FRotator Cloth(-7.,Riser.Yaw,R.FRandRange(-18.f,12.f));
                Streamers[(J+I)%3].Emplace(Cloth,Pivot-Cloth.RotateVector(FVector(0,0,21.)),
                    FVector(FMath::Min(.45,(P-Last).Size()*.0076),.012,.42));
                Last=P;
            }
        }
        UE_LOG(LogTemp,Display,TEXT("Vista village: %d houses, %d barriers"),Lodges.Num()+Cottages.Num()+Chalets.Num(),Rails.Num());
    }

    void FFieldBake::BuildLift()
    {
        const double Y=Plan.LiftY;
        for (int32 I=0; I<Plan.TowerCount; ++I)
        {
            const double X=Plan.LiftX+Plan.TowerSpacing*I;
            const FVector Foot(X,Y,At(X,Y).Height);
            Towers.Emplace(Foot);
            Solids.FindOrAdd(Cell(Foot)).Add({Foot-FVector(0,0,100),Foot+FVector(0,0,1330),65.,true});
            if (I==0) continue;
            for (double Side : {-1.,1.})
            {
                const FVector Up(0.,Side*280.,1400.);
                const FVector A=Towers[I-1].GetLocation()+Up,B=Foot+Up;
                // The cable rides horizontally over the banks of sheaves.
                const FVector Arm(220.,0.,0.);
                FVector Last=A;
                for (int32 J=0; J<=17; ++J)
                {
                    const double T=J/16.;
                    const FVector P=J==17 ? B : FMath::Lerp(A+Arm,B-Arm,T)-FVector(0,0,600.*T*(1.-T));
                    Cables.Emplace((P-Last).Rotation(),(P+Last)*.5,FVector(((P-Last).Size()+1.)*.01,.064,.064));
                    if (J==(Side>0.?6:11))
                        Cabins.Emplace(FRotator(0,Side>0.?0.:180.,0),P);
                    Last=P;
                }
            }
        }
    }

    void FFieldBake::BuildOutcrops()
    {
        FRandomStream Rock(8019);
        for (int32 K=Plan.RockStart; K<Plan.RockEnd; K+=Rock.RandRange(4,11))
        {
            const FVector2D Forward=(Line[K+1]-Line[K-1]).GetSafeNormal();
            const FVector2D Right(-Forward.Y,Forward.X);
            const double Offset=Rock.FRandRange(1090.f,3300.f);
            const auto Bank=[&](double Side) {
                const FVector2D XY=Line[K]+Right*Side*Offset;
                return FVector(XY,At(XY.X,XY.Y).Height);
            };
            const FVector A=Bank(-1.),B=Bank(1.);
            const FVector P=A.Z>B.Z ? A : B;
            const FVector Axis(Forward*(A.Z>B.Z ? 1. : -1.),0.);
            const FVector Across(-Axis.Y,Axis.X,0.);
            const double Size=Rock.FRandRange(.69f,1.21f);
            bool Clear=true;
            for (int32 I=-4;I<=4;++I)
            for (int32 J=-3;J<=3;++J)
            {
                const ESurface S=Roads.Material(P+(Axis*I+Across*J)*180.*Size);
                if (S!=ESurface::Grass && S!=ESurface::Powder && S!=ESurface::Scree) Clear=false;
            }
            if (!Clear) continue;
            // Keep the loose slabs on the downhill face below the soil.
            FVector Seat=P-FVector(0,0,63.);
            for (int32 I=-5;I<=5;++I)
            {
                const FVector Toe=P+(Axis*I*105.+Across*265.)*Size;
                Seat.Z=FMath::Min(Seat.Z,At(Toe.X,Toe.Y).Height-19.);
            }
            if (P.Z-Seat.Z>210.*Size) continue;
            Crags.Emplace(Axis.Rotation(),Seat,FVector(Size));
            for (double S : {-1.,1.})
            for (int32 I=-5; I<=5; ++I)
            {
                const FVector Base=Seat+(Axis*I+Across*S*1.1)*92.*Size;
                Solids.FindOrAdd(Cell(Base)).Add({Base-FVector(0,0,230),Base+FVector(0,0,320.*Size),69.*Size,true});
            }
        }
    }

    void FFieldBake::BuildLandmarks()
    {
        // Never occupy a path, an existing solid, the approach to a
        // junction, or the runout beside an existing trail obstacle.
        auto GroundPoint=[&](FVector2D P) { return FVector(P,At(P.X,P.Y).Height); };
        auto Free=[&](const FVector& P,double Margin)
        {
            if (Roads.Material(P)!=ESurface::Grass) return false;
            for (const FVector2D& Centre : Line)
                if ((Centre-FVector2D(P)).SizeSquared()<FMath::Square(Margin)) return false;
            for (int32 X=-1;X<=1;++X)
            for (int32 Y=-1;Y<=1;++Y)
            {
                const FIntPoint Key=Cell(P)+FIntPoint(X,Y);
                if (const auto* Set=Cells.Find(Key))
                    for (int32 Id : *Set)
                        if (FVector::DistSquared2D(Trees[Id],P)<FMath::Square(246.)) return false;
                if (const auto* Set=Solids.Find(Key))
                    for (const auto& Solid : *Set)
                        if (FVector::DistSquared2D(Solid.Start,P)<FMath::Square(184.)) return false;
                if (Roads.Material(P+FVector(X*235.,Y*235.,0.))==ESurface::Trail) return false;
            }
            for (const FFeature& Object : Roads.Objects)
            {
                if (FVector::DistSquared2D(Object.A,P)<FMath::Square(650.) ||
                    FVector::DistSquared2D(Object.B,P)<FMath::Square(650.)) return false;
            }
            return true;
        };

        // The summer gondola crosses the high pasture at an angle.
        // Each span is sampled at both cable lines before it is accepted.
        const int32 Before=Towers.Num();
        for (int32 K : Plan.Lifts)
        {
            const FVector2D Dir=FVector2D(.29,1.).GetSafeNormal();
            const FVector Axis(Dir,0.),Lateral(-Dir.Y,Dir.X,0.);
            const FVector A=GroundPoint(Line[K]-Dir*2470.);
            const FVector B=GroundPoint(Line[K]+Dir*2720.);
            if (!Free(A,1450.) || !Free(B,1450.)) continue;
            auto Span=[&](const FVector& From,const FVector& To)
            {
                for (int32 J=0;J<=28;++J)
                for (double Side : {-1.,1.})
                {
                    const FVector P=FMath::Lerp(From,To,J/28.)+Lateral*(Side*280.);
                    if (At(P.X,P.Y).Height-P.Z>290.) return false;
                    for (int32 X=-1;X<=1;++X)
                    for (int32 Y=-1;Y<=1;++Y)
                        if (const auto* Set=Cells.Find(Cell(P)+FIntPoint(X,Y)))
                            for (int32 Id : *Set)
                                if (FVector::DistSquared2D(Trees[Id],P)<FMath::Square(334.)) return false;
                }
                for (double Side : {-1.,1.})
                {
                    const FVector Offset=Lateral*(280.*Side)+FVector(0,0,1400.);
                    const FVector Arm=Axis*220.;
                    FVector Last=From+Offset;
                    for (int32 J=0;J<=17;++J)
                    {
                        const double T=J/16.;
                        const FVector P=J==17 ? To+Offset :
                            FMath::Lerp(From+Arm,To-Arm,T)+Offset-FVector(0,0,520.*T*(1.-T));
                        Cables.Emplace((P-Last).Rotation(),(P+Last)*.5,FVector(((P-Last).Size()+1.)*.01,.053,.053));
                        if (J==(Side>0. ? 7 : 12)) Cabins.Emplace((Axis*Side).Rotation(),P);
                        Last=P;
                    }
                }
                return true;
            };
            if (!Span(A,B)) continue;
            auto Support=[&](const FVector& P)
            {
                Towers.Emplace(Axis.Rotation(),P);
                Solids.FindOrAdd(Cell(P)).Add({P-FVector(0,0,100),P+FVector(0,0,1330),65.,true});
            };
            Support(A);
            Support(B);
            for (double Side : {-1.,1.})
            {
                FVector Last=Side>0. ? B : A;
                for (int32 J=0;J<3;++J)
                {
                    const FVector P=GroundPoint(FVector2D(Last)+Dir*(Side*4900.));
                    if (!Free(P,1450.) || !(Side>0. ? Span(Last,P) : Span(P,Last))) break;
                    Support(P);
                    Last=P;
                }
            }
            break;
        }

        // Small timber landings on wooded benches. Align the stack
        // with the contour and fit the two support logs independently.
        FRandomStream R(61737);
        for (int32 K : Plan.TimberSites)
        {
            if (K+15>=Line.Num()) continue;
            for (int32 Attempt=0;Attempt<72;++Attempt)
            {
                const int32 I=K+Attempt/5;
                const FVector2D D=(Line[I+1]-Line[I]).GetSafeNormal();
                const FVector2D Side(-D.Y,D.X);
                const FVector P=GroundPoint(Line[I]+Side*R.FRandRange(914.f,1870.f)*(Attempt%2 ? -1. : 1.));
                const auto Bed=At(P.X,P.Y);
                if (!Free(P,890.) || Bed.Gradient.SizeSquared()>.58) continue;
                const FVector2D Along=Bed.Gradient.SizeSquared()>.02 ?
                    FVector2D(-Bed.Gradient.Y,Bed.Gradient.X).GetSafeNormal() : D;
                const FVector2D Across(-Along.Y,Along.X);
                const double Length=R.FRandRange(376.f,537.f);
                const FVector2D Arm=Along*(Length*.5);
                bool Fits=true;
                for (double U : {-1.,-.5,.5,1.})
                {
                    const FVector Q=GroundPoint(FVector2D(P)+Arm*U);
                    if (!Free(Q,746.) || FMath::Abs(Q.Z-P.Z)>18.) Fits=false;
                }
                if (!Fits) continue;
                for (int32 Row=0;Row<2;++Row)
                for (int32 J=0;J<3-Row;++J)
                {
                    const FVector2D Base=FVector2D(P)+Across*((J-1.+.5*Row)*46.);
                    const FVector2D End=Arm*R.FRandRange(.93f,1.04f);
                    const FVector Raise(0,0,Row*36.-8.);
                    const FVector A=GroundPoint(Base-End)+Raise, B=GroundPoint(Base+End)+Raise;
                    FRotator Facing=(B-A).Rotation();
                    Facing.Pitch-=FMath::RadiansToDegrees(FMath::Atan2(14.34*.69,(B-A).Size()));
                    Timber.Emplace(Facing,A,FVector((B-A).Size()/498.016,.69,.69));
                    for (int32 T=0;T<=11;++T)
                    {
                        const FVector Q=FMath::Lerp(A,B,T/11.);
                        Solids.FindOrAdd(Cell(Q)).Add({Q,Q+FVector(0,0,37),24.,true});
                    }
                }
                break;
            }
        }
        UE_LOG(LogTemp,Display,TEXT("Field landmarks: %d meadow towers, %d logs, %d garlands"),
            Towers.Num()-Before,Timber.Num(),Streamers[0].Num()/8);
    }

    void FFieldBake::ThickenWoods()
    {
        FRandomStream R(6707);
        const int32 Before=Trees.Num();
        for (int32 I=Plan.TreeStart;I+4<Line.Num()-14;++I)
        {
            const FVector2D D=(Line[I+1]-Line[I]).GetSafeNormal();
            const FVector2D Right(-D.Y,D.X);
            for (int32 J=0; J<6; ++J)
            {
                if (R.FRand()<.23f) continue;
                const double Offset=R.FRandRange(455.f,700.f)+(J/2)*435.;
                const FVector2D XY=Line[I]+D*R.FRandRange(-200.f,200.f)+Right*(J%2 ? Offset : -Offset);
                const FVector P(XY,At(XY.X,XY.Y).Height);
                bool Clear=true;
                for (int32 A=-1;A<=1;++A)
                for (int32 B=-1;B<=1;++B)
                {
                    if (Roads.Material(P+FVector(A*190.,B*190.,0.))==ESurface::Trail) Clear=false;
                    if (const auto* Bucket=Cells.Find(Cell(P)+FIntPoint(A,B)))
                        for (int32 Index : *Bucket)
                            if (FVector::DistSquared2D(P,Trees[Index])<FMath::Square(280.)) Clear=false;
                }
                if (!Clear || Roads.Material(P)!=ESurface::Grass) continue;
                if (Roads.Objects.ContainsByPredicate([&](const FFeature& O) {
                    // The log tip is a passing line. Reserve the runout as
                    // the track curves back underneath the bicycle.
                    if (O.Kind==EObject::Log)
                    {
                        const FVector Toward=P-O.B;
                        const double Forward=Toward.X*D.X+Toward.Y*D.Y;
                        if (Forward>-1200. && Forward<3200. && Offset<1040. &&
                            FMath::Abs(Toward.X*Right.X+Toward.Y*Right.Y)<1150.) return true;
                    }
                    const FVector2D Start(O.A),Span=FVector2D(O.B)-Start;
                    const double T=FMath::Clamp(((XY-Start)|Span)/FMath::Max(1.,Span.SizeSquared()),0.,1.);
                    return (XY-Start-Span*T).SizeSquared()<FMath::Square(330.);
                })) continue;
                AddTree(P);
            }
        }
        UE_LOG(LogTemp,Display,TEXT("Vista forest: %d additional solid trees"),Trees.Num()-Before);
    }

    void FFieldBake::CopseEdges()
    {
        // Patchy tree islands below the high pasture. Keep every detailed
        // riding tile and the village frontage free for line changes.
        FRandomStream Rand(20926);
        const int32 Before=Trees.Num();
        for (int32 N=0;N<230;++N)
        {
            const int32 K=Rand.RandRange(Plan.CopseStart,Plan.CopseEnd);
            const FVector2D D=(Line[K+1]-Line[K]).GetSafeNormal();
            const FVector2D Across(-D.Y,D.X);
            const FVector2D Cluster=Line[K]+Across*(N%2 ? 1. : -1.)*Rand.FRandRange(2900.f,25900.f);
            const int32 Count=Rand.RandRange(6,29);
            for (int32 I=0;I<Count;++I)
            {
                const FVector2D XY=Cluster+Across*Rand.FRandRange(-1100.f,1100.f)+D*Rand.FRandRange(-3200.f,3200.f);
                if (FMath::Abs(XY.Y-Line[Plan.Village].Y)<2360. && XY.X>Line[Plan.Village].X-1500. &&
                    XY.X<Line[Plan.Village].X+15500.) continue;
                const FIntPoint T(int32((705600.-XY.X)/1400.),int32((529200.-XY.Y)/1400.));
                if (Roads.Tile(T.X,T.Y)!=INDEX_NONE) continue;
                const auto Bed=At(XY.X,XY.Y);
                if (Bed.Height>24400. || Bed.Gradient.SizeSquared()>.72) continue;
                const FVector Foot(XY,Bed.Height);
                bool Clear=true;
                for (int32 A=-1; A<=1 && Clear; ++A)
                for (int32 B=-1; B<=1; ++B)
                    if (const auto* Bucket=Cells.Find(Cell(Foot)+FIntPoint(A,B)))
                        for (int32 Index : *Bucket)
                            if (FVector::DistSquared2D(Foot,Trees[Index])<FMath::Square(460.)) Clear=false;
                if (Clear) AddTree(Foot);
            }
        }
        UE_LOG(LogTemp,Display,TEXT("Relief wooded pasture: %d additional trunks"),Trees.Num()-Before);
    }
}
#endif
