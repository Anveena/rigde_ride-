#if WITH_EDITOR
#include "FieldBake.h"

namespace MountainMap
{
    void DressVerge(FFieldWriter& Owner,const FMap& M)
    {
        FRandomStream R(7031);
        TArray<FTransform> Stone,Herbs,Ferns,Chips;
        // Generate in world space so a second viewport sees identical clusters.
        // The dense ribbon is broken up by both the season line and local slope.
        for (int32 I=Owner.Plan.VergeStart;I+1<M.Line.Num();++I)
        {
            if (Owner.Plan.Street(I)) continue;
            const FVector2D Run=M.Line[I+1]-M.Line[I];
            const FVector2D Side=FVector2D(-Run.Y,Run.X).GetSafeNormal();
            const bool Alpine=I<Owner.Plan.AlpineEnd, Grove=I>Owner.Plan.GroveStart;
            // Cluster fragments below outcrops. The long, sparse tail can
            // fall on either bank, even where the line reverses direction.
            const double Band=FMath::PerlinNoise2D(M.Line[I]/1950.);
            const int32 Pockets=Alpine ? 10 : Grove ? 3 : 6;
            for (int32 J=0;J<Pockets;++J)
            {
                const double Bank=R.FRand()<.5f ? -1. : 1.;
                const double Radius=J%3==0 ? R.FRandRange(550.f,1900.f) : 585.;
                const FVector2D Centre=M.Line[I]+Run*R.FRand()+Side*Bank*
                    FMath::Lerp(Alpine ? 80. : 184.,Radius,double(R.FRand()));
                const auto BaseBed=M.At(Centre.X,Centre.Y);
                if (BaseBed.Height>78500.) continue;
                const FVector2D Fall=BaseBed.Gradient.SizeSquared()>.003 ?
                    -BaseBed.Gradient.GetSafeNormal() : Run.GetSafeNormal();
                const double Pocket=FMath::PerlinNoise2D(Centre/487.)+.45*Band;
                const bool Rock=Alpine || Pocket<-.26;
                if (Rock && Alpine && Pocket<-.48 && R.FRand()<.74f) continue;
                if (!Rock && Pocket<.17 && R.FRand()<.62f) continue;
                const int32 Pieces=Rock ? R.RandRange(1,4) : R.RandRange(1,2);
                const double Spread=R.FRandRange(.58f,1.21f);
                for (int32 L=0;L<Pieces;++L)
                {
                    const FVector2D P=Centre+Fall*(L*R.FRandRange(31.f,77.f))+
                        FVector2D(-Fall.Y,Fall.X)*R.FRandRange(-49.f,49.f);
                    const double Dist=FMath::Abs(FVector2D::DotProduct(P-M.Line[I],Side));
                    if (Dist<(Alpine ? 51. : 138.)) continue;
                    const auto Bed=M.At(P.X,P.Y);
                    const FVector Foot(P,Bed.Height);
                    const auto Surface=M.Roads.Material(Foot);
                    if (Surface==ESurface::Trail || Surface==ESurface::Powder) continue;
                    const FVector Normal=FVector(-Bed.Gradient,1.).GetSafeNormal();
                    const FQuat Tilt=FQuat::FindBetweenNormals(FVector::UpVector,Normal);
                    const double Angle=Rock ? FMath::Atan2(Fall.Y,Fall.X)+R.FRandRange(-.93f,.93f) :
                        R.FRand()*UE_DOUBLE_TWO_PI;
                    const FQuat Facing=Tilt*FQuat(FVector::UpVector,Angle);
                    const bool Small=Rock && (Dist<255. || L>0 || R.FRand()<.49f);
                    const double Size=Spread*R.FRandRange(.66f,1.17f)*(Dist<240. ? .55 : 1.)/
                        (1.+.18*L);
                    const double Sink=Small ? .78 : Rock ? 2.65 : 3.;
                    auto& Group=Rock ? (Small ? Chips : Stone) : (Grove ? Ferns : Herbs);
                    Group.Emplace(Facing,Foot-Normal*(Sink*Size),
                        FVector(Size,Size*R.FRandRange(.72f,1.16f),Size*R.FRandRange(.62f,1.06f)));
                }
            }
        }
        // Small woodland clumps also continue off the prepared path.
        for (const FVector& Tree : M.Trees)
        {
            if (Tree.Z>0. || R.FRand()>.08f) continue;
            FVector2D XY=FVector2D(Tree)+FVector2D(R.FRandRange(-300,300),R.FRandRange(-300,300));
            XY=FVector2D(Tree)+(XY-FVector2D(Tree)).GetSafeNormal()*R.FRandRange(57.f,118.f);
            const auto Bed=M.At(XY.X,XY.Y);
            const FVector P(XY,Bed.Height-4.);
            if (M.Roads.Material(P)!=ESurface::Grass) continue;
            const auto Tilt=FQuat::FindBetweenNormals(FVector::UpVector,FVector(-Bed.Gradient,1.).GetSafeNormal());
            Ferns.Emplace(Tilt*FQuat(FVector::UpVector,R.FRand()*UE_DOUBLE_TWO_PI),P,FVector(R.FRandRange(.55f,1.24f)));
        }
        AddFieldInstances(Owner,TEXT("verge.shaleChip"),Chips);
        // Alpine flowers collect in sunny swales rather than a continuous border.
        FRandomStream Bloom(46811);
        for (int32 K : Owner.Plan.Flowers)
        {
            const FVector2D Run=(M.Line[K+1]-M.Line[K]).GetSafeNormal();
            const FVector2D Across(-Run.Y,Run.X);
            const FVector2D Patch=M.Line[K]+Across*(K%2 ? 517. : -643.);
            for (int32 I=0;I<63;++I)
            {
                const double D=Bloom.FRandRange(-1260.f,1260.f);
                const FVector2D P=Patch+Run*D+Across*(Bloom.FRandRange(-295.f,295.f)+91.*FMath::Sin(D*.009));
                const auto Bed=M.At(P.X,P.Y);
                const FVector Foot(P,Bed.Height);
                const auto Surface=M.Roads.Material(Foot);
                if (Surface!=ESurface::Grass && Surface!=ESurface::Packed) continue;
                if (FMath::Abs(FVector2D::DotProduct(P-M.Line[K],Across))<212.) continue;
                const FQuat Tilt=FQuat::FindBetweenNormals(FVector::UpVector,FVector(-Bed.Gradient,1.).GetSafeNormal());
                const double Size=Bloom.FRandRange(.68f,1.31f);
                Herbs.Emplace(Tilt*FQuat(FVector::UpVector,Bloom.FRand()*UE_DOUBLE_TWO_PI),
                    Foot-FVector(0,0,1.),FVector(Size,Size,Size*1.14));
            }
        }
        AddFieldInstances(Owner,TEXT("verge.vergeStone"),Stone);
        AddFieldInstances(Owner,TEXT("verge.meadowFlower"),Herbs);
        AddFieldInstances(Owner,TEXT("verge.fern"),Ferns);
    }

    bool NearWindfall(const FTrails& Roads,const FVector& P)
    {
        const auto* Local=Roads.NearbyFeatures(P);
        return Local && Local->ContainsByPredicate([&](int32 Id)
        {
            const auto& O=Roads.Objects[Id];
            return O.Kind==EObject::Log &&
                FVector::DistSquared2D(P,(O.A+O.B)*.5)<FMath::Square(1150.);
        });
    }

    void DressUnderstory(FFieldWriter& Owner,const FMap& M)
    {
        FRandomStream R(81973);
        TArray<FTransform> Grasses,Scrub,Litter,Brush;
        // Sample the footprint as well as the pivot. A single DEM triangle
        // can pitch a two-metre bough clear of the ground on the far side.
        auto Plant=[&](TArray<FTransform>& Parts,const FVector& Foot,const FVector2D& Slope,
                       double Scale,double Vertical,double Angle)
        {
            const bool Flat=&Parts==&Litter;
            const bool Long=Flat || &Parts==&Brush;
            const FQuat Spin(FVector::UpVector,Angle);
            FVector Normal=FVector(-Slope,1.).GetSafeNormal();
            FQuat Rotation=FQuat::FindBetweenNormals(FVector::UpVector,Normal)*Spin;
            const double Reach=(Long ? 92. : 72.)*Scale;
            const FVector Arm=Rotation.RotateVector(FVector(Reach,0.,0.));
            const double Left=M.At(Foot.X-Arm.X,Foot.Y-Arm.Y).Height;
            const double Right=M.At(Foot.X+Arm.X,Foot.Y+Arm.Y).Height;
            const double Bend=.5*(Left+Right)-Foot.Z;
            if (FMath::Abs(Bend)>(Long ? 10. : 16.)*Scale)
            {
                // A small footprint fits a sharp roll better than a floating
                // root. Avoid placing the flattest litter across a full ledge.
                if (Flat && FMath::Abs(Bend)>21.*Scale) return;
                Scale*=.69;
            }
            const FVector2D Axis(Arm);
            const FVector2D Fit=Slope+Axis*((.5*(Right-Left)-Arm.Z)/FMath::Max(1.,Axis.SizeSquared()));
            Normal=FVector(-Fit,1.).GetSafeNormal();
            Rotation=FQuat::FindBetweenNormals(FVector::UpVector,Normal)*Spin;
            const double Sink=Scale*(Flat ? .45 : 1.6)+FMath::Clamp(-Bend*.4,0.,3.*Scale);
            Parts.Emplace(Rotation,Foot-FVector(0.,0.,Sink),
                FVector(Scale,Scale*R.FRandRange(.73f,1.08f),Scale*Vertical));
        };
        for (int32 K=Owner.Plan.UnderstoryStart;K+1<M.Line.Num();++K)
        {
            const FVector2D Run=M.Line[K+1]-M.Line[K];
            const FVector2D Across=FVector2D(-Run.Y,Run.X).GetSafeNormal();
            const bool Woods=K>Owner.Plan.WoodsStart,Street=K>=Owner.Plan.RoadStart-2 && K<=Owner.Plan.RoadEnd+1;
            if (!Street)
            {
                // A changing reach on *both* banks replaces the old fixed
                // outer band. Exchange a few dense middle patches for low
                // growth on the shoulder and a feathered tail up the slope.
                const double Fringe=FMath::PerlinNoise2D(M.Line[K]/2430.);
                const double Outer=FMath::Clamp(3820.+2150.*Fringe,2190.,6050.);
                for (int32 J=0;J<34;++J)
                {
                    const double Bank=R.FRand()<.5f ? -1. : 1.;
                    const double Offset=J<8 ? R.FRandRange(128.f,416.f) :
                        J<23 ? R.FRandRange(310.f,1250.f) : FMath::Lerp(790.,Outer,double(R.FRand()));
                    const FVector2D Centre=M.Line[K]+Run*R.FRand()+Across*(Bank*Offset);
                    const double Shade=FMath::PerlinNoise2D(Centre/1030.);
                    const double Opening=FMath::PerlinNoise2D(Centre/430.);
                    const bool Debris=Woods && R.FRand()<.41+.42*Shade+.12*Opening;
                    const bool Bush=!Debris && J>=8 && R.FRand()<(Woods ? .33 : .095)+.25*Shade;
                    const int32 Count=Bush ? 2 : R.RandRange(3,5);
                    const auto Ground=M.At(Centre.X,Centre.Y);
                    const FVector2D Along=Ground.Gradient.SizeSquared()>.004 ?
                        FVector2D(-Ground.Gradient.Y,Ground.Gradient.X).GetSafeNormal() : Run.GetSafeNormal();
                    const FVector2D Cross(-Along.Y,Along.X);
                    const double Heading=FMath::Atan2(Along.Y,Along.X)+R.FRandRange(-1.2f,1.2f);
                    const double Spread=J<8 ? .58 : J<23 ? 1. : 1.72;
                    const double Vigor=FMath::Clamp(.96+.28*Opening+.18*Shade,.65,1.32);
                    for (int32 I=0;I<Count;++I)
                    {
                        const FVector2D XY=Centre+Spread*(Along*R.FRandRange(-217.f,217.f)+
                            Cross*R.FRandRange(-181.f,181.f));
                        const double Dist=FMath::Abs(FVector2D::DotProduct(XY-M.Line[K],Across));
                        // The central line stays clear. Low grass narrows
                        // progressively towards the tyre marks, shrubs stay back.
                        const double Edge=FMath::Clamp(147.+49.*Opening+22.*Shade,121.,192.);
                        if (Dist<(Bush ? 315. : Edge)) continue;
                        const auto Bed=M.At(XY.X,XY.Y);
                        const FVector Foot(XY,Bed.Height);
                        const ESurface Surface=M.Roads.Material(Foot);
                        const bool Verge=Surface==ESurface::Packed || Surface==ESurface::Fast ||
                            Surface==ESurface::Ripple || Surface==ESurface::Gravel;
                        if (Surface!=ESurface::Grass && (!Verge || Bush || Dist>525.)) continue;
                        if (Surface==ESurface::Gravel && !Debris && R.FRand()>.45f) continue;
                        const double Clearance=FMath::Clamp((Dist-Edge)/362.,0.,1.);
                        const double Margin=FMath::Clamp((Dist-82.)/156.,.22,1.47);
                        const double Size=FMath::Min(Margin,Vigor*R.FRandRange(.79f,1.33f)*
                            FMath::Lerp(.52,1.08,Clearance));
                        const double Height=R.FRandRange(.63f,1.04f)*
                            (Debris ? 1. : FMath::Lerp(.42,1.,Clearance));
                        auto& Group=Debris ? Litter : Bush ? (Woods && R.FRand()<.59f ? Brush : Scrub) : Grasses;
                        Plant(Group,Foot,Bed.Gradient,Size,Height,Heading+R.FRandRange(-1.f,1.f)+
                            (R.FRand()<.5f ? UE_DOUBLE_PI : 0.));
                    }
                }
                continue;
            }
            // Neighbouring clumps share a species and an exposure, not a grid.
            for (int32 J=0;J<38;++J)
            {
                const double Width=J%4 ? 12. : 32.;
                const FVector2D Centre=M.Line[K]+Run*R.FRand()+Across*(J%2 ? 100. : -100.)*
                    FMath::Lerp(1.5,Width,double(R.FRand()));
                const double Shade=FMath::PerlinNoise2D(Centre/880.);
                const bool Debris=Woods && R.FRand()<.36+Shade*.45;
                const bool Bush=!Debris && R.FRand()<(Woods ? .32 : .12)+Shade*.25;
                const int32 Count=Bush ? 2 : R.RandRange(3,6);
                for (int32 I=0;I<Count;++I)
                {
                    const FVector2D XY=Centre+FVector2D(R.FRandRange(-188,188),R.FRandRange(-188,188));
                    const double Dist=FMath::Abs(FVector2D::DotProduct(XY-M.Line[K],Across));
                    if (Dist<(Street ? 680. : Bush ? 235. : 126.)) continue;
                    const auto Bed=M.At(XY.X,XY.Y);
                    const FVector Foot(XY,Bed.Height);
                    const ESurface Surface=M.Roads.Material(Foot);
                    const bool Shoulder=Surface==ESurface::Packed || Surface==ESurface::Fast || Surface==ESurface::Ripple;
                    if (Shoulder)
                    {
                        if (Street || Bush || Dist<215. || Dist>450. || R.FRand()>.55f) continue;
                    }
                    else if (Surface!=ESurface::Grass) continue;
                    const FQuat Tilt=FQuat::FindBetweenNormals(FVector::UpVector,FVector(-Bed.Gradient,1.).GetSafeNormal());
                    const double Size=R.FRandRange(.62f,1.34f)*(Shoulder ? .53 : Dist<210. ? .68 : 1.);
                    auto& Group=Debris ? Litter : Bush ? (Woods && R.FRand()<.64f ? Brush : Scrub) : Grasses;
                    Group.Emplace(Tilt*FQuat(FVector::UpVector,R.FRand()*UE_DOUBLE_TWO_PI),
                        Foot-FVector(0,0,Debris ? .4 : 2.),FVector(Size,Size,Size*R.FRandRange(.65f,1.08f)));
                }
            }
        }
        // Broken drifts of needles and low shoots fill gaps between trees on the
        // valley grid. Stay outside all prepared routes and leave cliffs bare.
        FRandomStream Patch(28913);
        for (int32 I=0;I<17400;++I)
        {
            const FVector2D Anchor(Patch.FRandRange(325000.f,503800.f),Patch.FRandRange(-288000.f,-20200.f));
            if (M.Roads.Tile(int32((705600.-Anchor.X)/1400.),int32((529200.-Anchor.Y)/1400.))!=INDEX_NONE) continue;
            const auto Centre=M.At(Anchor.X,Anchor.Y);
            if (Centre.Height>-18300. || Centre.Gradient.SizeSquared()>1.22) continue;
            const double Zone=FMath::PerlinNoise2D(Anchor/3780.);
            const int32 Count=Patch.RandRange(2,6);
            for (int32 J=0;J<Count;++J)
            {
                const FVector2D XY=Anchor+FVector2D(Patch.FRandRange(-325.f,325.f),Patch.FRandRange(-285.f,285.f));
                const auto Bed=M.At(XY.X,XY.Y);
                const FVector P(XY,Bed.Height);
                if (M.Roads.Material(P)!=ESurface::Grass) continue;
                auto& Group=Zone<-.14 ? Litter : J==0 && Zone>.24 ? Brush : Grasses;
                Plant(Group,P,Bed.Gradient,Patch.FRandRange(.69f,1.28f),.66,Patch.FRand()*UE_DOUBLE_TWO_PI);
            }
        }
        // Continue organic debris into unmanaged woodland beyond the path tiles.
        for (const FVector& Tree : M.Trees)
        {
            // Root litter follows the uphill side of the trunk. The next
            // shoots spread unevenly around it, leaving a sparse side.
            if (Tree.Z>0.) continue;
            const auto Ground=M.At(Tree.X,Tree.Y);
            const double Angle=Ground.Gradient.SizeSquared()>.005 ?
                FMath::Atan2(Ground.Gradient.Y,Ground.Gradient.X) : R.FRand()*UE_DOUBLE_TWO_PI;
            const double Shade=FMath::PerlinNoise2D(FVector2D(Tree)/1380.);
            const int32 Count=R.RandRange(2,3)+(Shade>.34 ? 1 : 0);
            for (int32 I=0;I<Count;++I)
            {
                const double A=Angle+R.FRandRange(-1.15f,1.15f)+(I==2 ? UE_DOUBLE_PI : 0.);
                const double Reach=I==0 ? R.FRandRange(39.f,76.f) : R.FRandRange(91.f,307.f);
                const FVector2D XY=FVector2D(Tree)+FVector2D(FMath::Cos(A),FMath::Sin(A))*Reach;
                const auto Bed=M.At(XY.X,XY.Y);
                const FVector Foot(XY,Bed.Height);
                if (M.Roads.Material(Foot)!=ESurface::Grass) continue;
                const bool Debris=I==0 || R.FRand()<.29+.33*Shade;
                auto& Group=Debris ? Litter : R.FRand()<.24f ? Brush : Grasses;
                const double Size=I==0 ? R.FRandRange(.55f,.98f) : R.FRandRange(.74f,1.24f);
                Plant(Group,Foot,Bed.Gradient,Size,1.,A+R.FRandRange(.76f,2.36f));
            }
        }
        // Leave the uphill camera clear of brush as the rider falls.
        for (auto& Shrub : Brush)
            if (NearWindfall(M.Roads,Shrub.GetLocation()))
                Shrub.SetScale3D(Shrub.GetScale3D()*FVector(.52,.52,.32));
        AddFieldInstances(Owner,TEXT("verge.underbrush"),Brush);
        AddFieldInstances(Owner,TEXT("verge.meadowGrass"),Grasses);
        AddFieldInstances(Owner,TEXT("verge.edgeShrub"),Scrub);
        AddFieldInstances(Owner,TEXT("verge.litter"),Litter);
    }
}
#endif
