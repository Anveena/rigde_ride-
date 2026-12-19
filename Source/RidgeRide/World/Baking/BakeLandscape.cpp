#if WITH_EDITOR
#include "FieldBake.h"

namespace MountainMap
{
    static void Ground(FFieldWriter& Owner,const FGrid& G,const FTrails& Roads,const FString& Mat,const FString& Hills,bool bFine)
    {
        for (int32 V0=0;V0<G.H-1;V0+=128)
        for (int32 U0=0;U0<G.W-1;U0+=128)
        {
            const int32 U1=FMath::Min(U0+128,G.W-1), V1=FMath::Min(V0+128,G.H-1), S=U1-U0+1;
            TArray<FVector> Points,Normals;
            TArray<FLinearColor> Colors;
            TArray<FVector2D> UV,Marks;
            TArray<FVector> Tangents;
            TArray<int32> Indices;
            for (int32 V=V0;V<=V1;++V)
            for (int32 U=U0;U<=U1;++U)
            {
                const auto& P=G.P[G.Key(U,V)];
                const int32 A=Points.Add(G.Vertex(U,V));
                const FVector DU=G.Vertex(FMath::Min(U+1,G.W-1),V)-G.Vertex(FMath::Max(U-1,0),V);
                const FVector DV=G.Vertex(U,FMath::Min(V+1,G.H-1))-G.Vertex(U,FMath::Max(V-1,0));
                Normals.Add(FVector::CrossProduct(DU,DV).GetSafeNormal());
                if (!Hills.IsEmpty())
                {
                    const float Z=P.Z*.01f;
                    const float Rock=FMath::Max(FMath::Clamp((Z-95.f)/240.f,0.f,1.f),
                        FMath::Clamp(float((.85-Normals[A].Z)*3.),0.f,1.f));
                    const float Duff=.50f*FMath::Clamp((42.f-Z)/145.f,0.f,1.f);
                    float Value=FMath::Clamp((P.R+P.G+P.B)/600.f,.32f,.69f);
                    const FVector2D Pos(Points[A].X/23000.,Points[A].Y/23000.);
                    Value*=.92f+.39f*FMath::PerlinNoise2D(Pos)+.21f*FMath::PerlinNoise2D(Pos*3.81);
                    const double Exposure=FMath::PerlinNoise2D(FVector2D(Points[A])/9600.);
                    const double Face=Normals[A].Z+.13*Exposure+.045*Normals[A].Y;
                    const double Drift=FMath::PerlinNoise2D(FVector2D(Points[A])/2650.);
                    const double Cover=FMath::Clamp((Face-.80+.085*Drift)*6.4,0.,1.);
                    const double Woods=FMath::Clamp((90.-Z)/340.,0.,1.);
                    Value*=1.+.13*Drift+.48*Woods;
                    Colors.Emplace(Rock,Duff,0.f,Value);
                    UV.Emplace(((G.Y0-V0*G.Step)%400-(V-V0)*G.Step)/400.,
                        ((U0*G.Step-G.X0)%400+(U-U0)*G.Step)/400.);
                    Tangents.Add(-DV.GetSafeNormal());
                    Marks.Emplace(0.,FMath::Clamp((Z-575.f)/80.f,0.f,1.f)*Cover);
                }
                else Colors.Add(FLinearColor::FromSRGBColor(FColor(P.R,P.G,P.B)));
                if (U==U1 || V==V1 || (!bFine && U>=144 && U<272 && V>=392 && V<584)) continue;
                if (Roads.Tile(bFine ? 144+U/4 : U,bFine ? 392+V/4 : V)!=INDEX_NONE) continue;
                Indices.Append({A,A+S,A+1,A+1,A+S,A+S+1});
            }
            if (Indices.IsEmpty()) continue;
            FGeometry Mesh;
            Mesh.V=MoveTemp(Points);
            Mesh.N=MoveTemp(Normals);
            Mesh.Faces=MoveTemp(Indices);
            Mesh.WorldUV=MoveTemp(UV);
            Mesh.Marks=MoveTemp(Marks);
            Mesh.Colors=MoveTemp(Colors);
            Mesh.Tangents=MoveTemp(Tangents);
            Owner.Write(Mesh,Hills.IsEmpty() ? Mat : Hills);
        }
    }

    void BakeGeometry(FFieldWriter& Owner,const FFieldBake& M,bool Alpine)
    {
        const FString Relief=Owner.Library / TEXT("Materials/M_Relief.M_Relief");
        const FString& Hills=M.Plan.TerrainMaterial;
        Ground(Owner,M.Region,M.Roads,Relief,Hills,false);
        Ground(Owner,M.Valley,M.Roads,Relief,Hills,true);
        M.Roads.Bake(Owner,Relief,Hills,M.Line);
        if (Alpine) DressVerge(Owner,M);
        const TCHAR* Cylinder=TEXT("/Engine/BasicShapes/Cylinder.Cylinder");
        const TCHAR* Cone=TEXT("/Engine/BasicShapes/Cone.Cone");
        const TCHAR* Cube=CubePath;
        auto Batch=[&](const TCHAR* Shape,FLinearColor Color,const TArray<FTransform>& Items,int32 Cull)
        {
            Owner.Shapes(Shape,Color,Items,Cull);
        };
        if (Alpine)
        {
            DressUnderstory(Owner,M);
            AddSkyline(Owner);
            AddFieldInstances(Owner,TEXT("landscape.chalet"),M.Chalets);
            AddFieldInstances(Owner,TEXT("landscape.fence"),M.Fences);
            AddFieldInstances(Owner,TEXT("landscape.streetLight"),M.Lamps);
            AddFieldInstances(Owner,TEXT("landscape.crag"),M.Crags);
            AddFieldInstances(Owner,TEXT("landscape.liftTower"),M.Towers);
            AddFieldInstances(Owner,TEXT("landscape.gondola"),M.Cabins);
            Batch(Cube,{.027f,.032f,.042f},M.Cables,150000);
            if (!M.Timber.IsEmpty()) AddFieldInstances(Owner,TEXT("landscape.fallenLog"),M.Timber);
            if (!M.Streamers[0].IsEmpty())
            {
                Batch(Cube,{.81f,.044f,.025f},M.Streamers[0],24000);
                Batch(Cube,{.96f,.82f,.51f},M.Streamers[1],24000);
                Batch(Cube,{.048f,.28f,.57f},M.Streamers[2],24000);
            }
        }
        TArray<FTransform> Trunks, Dark, Green, Tips, Flags, Bases, SnowDark, SnowOrange;
        FRandomStream Random(817);
        if (Alpine)
        {
            TArray<FTransform> Spruce,HighCanopy,Beech,Fir,Birch;
            Spruce.Reserve(M.Trees.Num());
            for (const FVector& P : M.Trees)
            {
                const double Height=Random.FRandRange(.83f,1.21f);
                const double Choice=Random.FRand();
                const double Open=FMath::Clamp((-P.Z-19000.)/69000.,0.,1.);
                if (P.Z<M.Plan.LowBand)
                {
                    // A high evergreen colonnade leads into a brighter broadleaf
                    // basin. Break the altitude bands along ridges and gullies.
                    const double Elevation=P.Z+FMath::PerlinNoise2D(FVector2D(P)/10600.)*9300.;
                    const bool Shaded=Elevation>M.Plan.ShadeLimit || (Elevation<M.Plan.CoolMax && Elevation>M.Plan.CoolMin);
                    const bool Deciduous=Choice<(Shaded ? M.Plan.ShadedShare : M.Plan.OpenShare);
                    auto& SpeciesGroup=Deciduous ? (Random.FRand()<M.Plan.BirchShare ? Birch : Beech) :
                        (Random.FRand()<M.Plan.FirShare ? Fir : HighCanopy);
                    // Leave room above the rider and the chase camera when
                    // approaching a windfall or picking up a bike beside it.
                    const bool Windfall=NearWindfall(M.Roads,P);
                    auto& Group=Windfall ? HighCanopy : SpeciesGroup;
                    const double W=Random.FRandRange(.81f,1.18f)*(Windfall ? .76 : 1.);
                    Group.Emplace(FRotator(0.,Random.FRandRange(-180.f,180.f),0.),P,
                        FVector(W,W,Windfall ? FMath::Max(1.23,Height) : Height*(Shaded ? 1.15 : .94)));
                    continue;
                }
                if (Choice<.68)
                {
                    const double Grove=FMath::PerlinNoise2D(FVector2D(P)/6500.);
                    auto& Stems=Random.FRand()<.13+.57*Open+Grove*.78 ? Birch : Fir;
                    const double Width=Random.FRandRange(.72f,1.23f);
                    Stems.Emplace(FRotator(0.,Random.FRandRange(-180.f,180.f),0.),P,
                        FVector(Width,Width,Height*(.99+.15*Grove)));
                    continue;
                }
                const double OldChoice=(Choice-.68)/.32;
                const bool Tall=OldChoice<.87;
                auto& Species=!Tall ? Spruce : OldChoice<.12+.40*Open ? Beech : HighCanopy;
                Species.Emplace(FRotator(0.,Random.FRandRange(-180.f,180.f),0.),P,FVector(1,1,Height));
            }
            AddFieldInstances(Owner,TEXT("landscape.spruce"),Spruce);
            AddFieldInstances(Owner,TEXT("landscape.fir"),Fir);
            AddFieldInstances(Owner,TEXT("landscape.birch"),Birch);
            AddFieldInstances(Owner,TEXT("landscape.lodge"),M.Lodges);
            AddFieldInstances(Owner,TEXT("landscape.cottage"),M.Cottages);
            AddFieldInstances(Owner,TEXT("landscape.highCanopy"),HighCanopy);
            AddFieldInstances(Owner,TEXT("landscape.beech"),Beech);
            AddFieldInstances(Owner,TEXT("landscape.roadRail"),M.Rails);
        }
        else
        {
            for (const FVector P : M.Trees)
            {
                const double H=Random.FRandRange(925.f,1620.f), W=Random.FRandRange(275.f,490.f);
                Trunks.Emplace(FQuat::Identity,P+FVector(0,0,350),FVector(.36,.36,8.3));
                auto& Needles=Random.FRand()>.48f ? Dark : Green;
                Needles.Emplace(FQuat::Identity,P+FVector(0,0,H*.32+235),FVector(W,W,H*.56)/100.);
                Tips.Emplace(FQuat::Identity,P+FVector(0,0,H*.78),FVector(W*.68,W*.68,H*.55)/100.);
            }
            Batch(Cylinder,{.125f,.069f,.039f},Trunks,36000);
            Batch(Cone,{.027f,.109f,.066f},Dark,56000);
            Batch(Cone,{.052f,.155f,.088f},Green,56000);
            Batch(Cone,{.073f,.185f,.11f},Tips,70000);
        }
        TArray<FTransform> Waymarks,Stakes;
        // Guideposts mark one shoulder. They never gate progress.
        for (int32 K=0;K+3<M.Line.Num();K+=7)
        {
            if (Alpine && M.Plan.Street(K)) continue;
            const FVector2D Dir=(M.Line[K+3]-M.Line[K]).GetSafeNormal();
            const FVector2D Lateral(-Dir.Y,Dir.X);
            const FVector2D XY=M.Line[K]+Lateral*540.;
            const FVector P(XY,M.At(XY.X,XY.Y).Height);
            if (Alpine && M.At(M.Line[K].X,M.Line[K].Y).Height>60000.)
            {
                // Paired flexible wands outside the prepared track. Keep the
                // takeoff, crossing and landing of every alternate line clear.
                const double Extra=510.*FMath::Clamp(1.-K/10.,0.,1.);
                const FRotator Heading=FVector(Dir,0.).Rotation();
                for (double Sign : {-1.,1.})
                {
                    const FVector2D At=M.Line[K]+Lateral*(Sign*(590.+Extra));
                    const FVector Foot(At,M.At(At.X,At.Y).Height);
                    if (M.Roads.Material(Foot)==ESurface::Trail ||
                        M.Roads.Objects.ContainsByPredicate([Foot](const FFeature& O) {
                            return O.Kind==EObject::Tape && FVector::DistSquared2D(Foot,O.A)<FMath::Square(1600.);
                        })) continue;
                    const bool Big=K<15;
                    if (!Big)
                    {
                        Stakes.Emplace(Heading,Foot);
                        continue;
                    }
                    const double H=Big ? 330. : 220.;
                    SnowDark.Emplace(Heading,Foot+FVector(0,0,H*.5-18.),FVector(.09,.09,(H+36.)*.01));
                    const FVector Flag=Foot+FVector(Lateral*Sign*(Big?36.:23.),H-(Big?78.:41.));
                    SnowOrange.Emplace(Heading,Flag,FVector(.045,Big?.74:.47,Big?1.56:.82));
                    SnowDark.Emplace(Heading,Flag+FVector(0,0,Big?-44.:-22.),FVector(.058,Big?.75:.48,Big?.19:.12));
                }
                continue;
            }
            // Keep guideposts out of the gap used to jump onto a side trail.
            if (M.Roads.Active() && (M.Roads.Paint(P)==ESurface::Trail ||
                M.Roads.Objects.ContainsByPredicate([P](const FFeature& O) {
                    return O.Kind==EObject::Tape && FVector::DistSquared2D(P,O.A)<FMath::Square(1300.);
                }))) continue;
            if (Alpine)
            {
                const int32 Ahead=FMath::Min(K+12,M.Line.Num()-1);
                const auto Exit=(M.Line[Ahead]-M.Line[K+3]).GetSafeNormal();
                const double Turn=FVector2D::DotProduct(Exit,Lateral);
                if (FMath::Abs(Turn)>.095)
                {
                    const FVector Facing(Lateral*FMath::Sign(Turn),0.);
                    Waymarks.Emplace(Facing.Rotation(),P);
                }
                else if (K%14==0) Stakes.Emplace(FVector(Dir,0.).Rotation(),P);
                continue;
            }
            Bases.Emplace(FQuat::Identity,P+FVector(0,0,78),FVector(.15,.15,1.95));
            Flags.Emplace(FQuat::Identity,P+FVector(0,0,181),FVector(.36,.36,.64));
        }
        const FVector2D End=M.Line.Last();
        if (Alpine)
        {
            AddFieldInstances(Owner,TEXT("landscape.waymark"),Waymarks);
            AddFieldInstances(Owner,TEXT("landscape.flexPole"),Stakes);
        }
        if (!SnowDark.IsEmpty())
        {
            Batch(Cube,{.015f,.048f,.083f},SnowDark,52000);
            Batch(Cube,{1.f,.095f,.007f},SnowOrange,52000);
        }
        const FVector2D Fwd=(End-M.Line[M.Line.Num()-8]).GetSafeNormal();
        const FVector2D Cross(-Fwd.Y,Fwd.X);
        const double Z=M.At(End.X,End.Y).Height+1150;
        for (double Side : {-1.,1.})
        {
            const FVector2D XY=End+Cross*Side*1150;
            const double Bottom=M.At(XY.X,XY.Y).Height-120;
            Flags.Emplace(FQuat::Identity,FVector(XY,(Bottom+Z)*.5),FVector(.95,.95,(Z-Bottom)*.01));
        }
        Flags.Emplace(FVector(Fwd,0.).Rotation(),FVector(End,Z),FVector(1.2,24.,1.5));
        if (!Bases.IsEmpty()) Batch(Cube,{.11f,.14f,.175f},Bases,37000);
        Batch(Cube,{1.f,.19f,.035f},Flags,180000);
    }
}
#endif
