#if WITH_EDITOR
#include "FieldBake.h"

namespace MountainMap
{
    struct FTrailMesh : FGeometry
    {
        void Triangle(FVector A,FVector B,FVector C,FLinearColor Color)
        {
            const FVector Normal=FVector::CrossProduct(B-A,C-A).GetSafeNormal();
            const int32 K=V.Num();
            V.Append({A,B,C});
            Faces.Append({K,K+2,K+1});
            for (int32 I=0;I<3;++I) { N.Add(Normal); Colors.Add(Color); }
        }

        // Tapered, faceted wood with a lighter sapwood ring on fractured ends.
        void Limb(FVector A,FVector B,double R,double Tip,FLinearColor Color,bool Cut=false,int32 Sides=7)
        {
            const FVector W=(B-A).GetSafeNormal();
            const FVector U=FVector::CrossProduct(FMath::Abs(W.Z)<.95 ? FVector::UpVector : FVector::RightVector,W).GetSafeNormal();
            const FVector VDir=FVector::CrossProduct(W,U);
            auto Radial=[&](int32 I) {
                const double T=I*UE_DOUBLE_TWO_PI/Sides;
                return U*FMath::Cos(T)+VDir*FMath::Sin(T);
            };
            for (int32 I=0;I<Sides;++I)
            {
                const FVector D=Radial(I), E=Radial(I+1);
                const FVector L=A+D*R, M=A+E*R, P=B+D*Tip, Q=B+E*Tip;
                const FLinearColor Bark=Color*(.74f+.11f*((I*7+3)%6));
                Triangle(L,M,P,Bark);
                Triangle(P,M,Q,Bark);
                Triangle(A,M,L,Color);
                if (Cut)
                {
                    const FVector X=B+D*Tip*.73, Y=B+E*Tip*.73;
                    const FLinearColor Pale(.77f,.493f,.207f);
                    Triangle(P,Q,X,Pale);
                    Triangle(X,Q,Y,Pale);
                    Triangle(B,X,Y,{.421f,.207f,.071f});
                }
                else Triangle(B,P,Q,Color);
            }
        }

        void Timber(const FFeature& O,int32 Seed,const FTrails* Ground=nullptr)
        {
            const FVector Up=FVector::UpVector, C=(O.A+O.B)*.5;
            const FVector D=(O.B-O.A).GetSafeNormal2D(), Side(-D.Y,D.X,0);
            FRandomStream Rand(Seed);
            const FLinearColor Bark(.212f,.081f,.03f), Dark(.098f,.043f,.021f), Moss(.13f,.164f,.042f);
            auto OnBed=[Ground](FVector P,double Lift)
            {
                RideSurface::FSurface Bed;
                if (Ground && Ground->Sample(P.X,P.Y,Bed)) P.Z=Bed.Height+Lift;
                return P;
            };
            if (O.Kind==EObject::Log)
            {
                const double R=O.Height*.5;
                const FVector A=O.A+Up*R, B=O.B+Up*(R*.73);
                Limb(A,B,R,R*.73,Bark,true,12);
                // Snapped side branches, stripped strips of bark and splinters.
                for (int32 I=0;I<6;++I)
                {
                    const FVector P=FMath::Lerp(A,B,(I+.65)/7.);
                    const FVector Across=Side*(I%2?1.:-1.);
                    const FVector Q=P+Across*Rand.FRandRange(48,86)+D*28+Up*Rand.FRandRange(-5,20);
                    Limb(P,Q,R*.36,4.,Dark,true);
                    if (I%3==0) Limb(FMath::Lerp(P,Q,.67),Q-D*28+Across*18,5.,2.,Bark);
                    const FVector Edge=P+(Across*.74+Up*.64)*R*(.94-.04*I);
                    Limb(Edge,Edge+D*Rand.FRandRange(28,63),5.,1.,I%2?Moss:FLinearColor(.56f,.28f,.09f));
                }
                for (int32 J=-1;J<=1;++J)
                {
                    const FVector P=B+Side*(J*R*.43)-Up*6;
                    Limb(P-D*4,P+D*Rand.FRandRange(10,28)+Up*6,6,1,{.64f,.36f,.135f});
                }
            }
            else if (O.Kind==EObject::Root)
            {
                // A raised surface root crosses obliquely and sinks at both ends.
                FVector Last=O.A;
                for (int32 I=1;I<=6;++I)
                {
                    const double Lift=I==6?0.:O.Height*.48;
                    const FVector P=OnBed(FMath::Lerp(O.A,O.B,I/6.)+
                        Up*Lift+Side*(12.*FMath::Sin(I*1.8)),Lift);
                    Limb(Last,P,21-I,20-I,Bark);
                    if (I==2 || I==4) Limb(P,OnBed(P+D*36+Side*(I==2?82.:-62.)-Up*27,-7.),12,2,Dark);
                    Last=P;
                }
            }
            else if (O.Kind==EObject::Stump)
            {
                if (Ground)
                {
                    const FVector Foot=OnBed(C,0.);
                    const FVector Lean=D.RotateAngleAxis(Rand.FRandRange(-55,55),Up);
                    const FVector Break=Foot+Up*(O.Height-14.)+Lean*13.;
                    Limb(Foot-Up*45,Break,50.,31.,Bark,true,11);
                    for (int32 I=0;I<7;++I)
                    {
                        const FVector Out=D.RotateAngleAxis(51.*I+Rand.FRandRange(-16,16),Up);
                        const FVector Knee=OnBed(Foot+Out*Rand.FRandRange(41,56),12.);
                        const FVector End=OnBed(Knee+Out*Rand.FRandRange(29,66),-8.);
                        Limb(Foot+Up*(O.Height*.39),Knee,24.,13.,I%3?Bark:Dark);
                        Limb(Knee,End,14.,3.,I%3?Dark:Moss);
                        if (I%3) Limb(Break+Out*23-Up*18,Break+Out*27+Up*Rand.FRandRange(3,16),
                            9,1,{.45f,.23f,.094f});
                    }
                    const FVector Stub=FMath::Lerp(Foot,Break,.63);
                    Limb(Stub,Stub-Lean*54+Up*24,14,8,Dark,true);
                    return;
                }
                const FVector Top=C+Up*(O.Height-20.)+D*12;
                Limb(C-Up*62,Top,63.,39.,Bark,true,11);
                for (int32 I=0;I<8;++I)
                {
                    const FVector Out=D.RotateAngleAxis(45.*I,Up);
                    Limb(C+Up*60,C+Out*96-Up*55,34.,13.,I%2?Dark:Moss);
                    Limb(Top+Out*28-Up*12,Top+Out*33+Up*Rand.FRandRange(6,34),10,2,{.53f,.275f,.093f});
                }
                Limb(C+Up*94,C+Up*129+Side*76,16,9,Dark,true);
            }
            else
            {
                // The soil disk lies perpendicular to the fallen trunk.
                const FVector Hub=C+Up*91;
                Limb(Hub-D*42,Hub+D*31,103,89,Dark,false,11);
                for (int32 I=0;I<15;++I)
                {
                    const FVector Out=Side.RotateAngleAxis(24.*I,D);
                    const FVector Elbow=Hub+Out*Rand.FRandRange(79,109)+D*Rand.FRandRange(-14,35);
                    const FVector Tip=Hub+Out*Rand.FRandRange(124,164)-D*Rand.FRandRange(15,92);
                    Limb(Hub+D*42-Up*42,Elbow,24,14,I%3?Bark:Moss);
                    Limb(Elbow,Tip,15,5,Dark,true);
                    Limb(Elbow,Tip+Side*23+D*38-Up*18,9,2,Bark);
                }
            }
        }

        void Ice(const FFeature& O,int32 Seed)
        {
            const FVector C=(O.A+O.B)*.5, D=(O.B-O.A).GetSafeNormal2D(), Side(-D.Y,D.X,0);
            FRandomStream Rand(Seed);
            const bool Tall=O.Kind==EObject::IceFin;
            const double H=O.Height, Lean=Rand.FRandRange(-31,31);
            const FLinearColor Deep(.042f,.241f,.353f), Pale(.219f,.581f,.716f), Snow(.75f,.898f,.958f);
            FVector Rings[3][6];
            for (int32 I=0;I<6;++I)
            {
                const double T=I*UE_DOUBLE_PI/3.;
                const FVector Edge=D*(101*FMath::Cos(T))+Side*((Tall?89:64)*FMath::Sin(T));
                Rings[0][I]=C+Edge*1.17-FVector(0,0,85);
                Rings[1][I]=C+Edge+FVector(0,0,H*Rand.FRandRange(.25,.44));
                Rings[2][I]=C+Edge*.73+D*Lean+FVector(0,0,H*(.81+.17*FMath::Cos(T)));
            }
            for (int32 I=0;I<6;++I)
            {
                const int32 J=(I+1)%6;
                for (int32 K=0;K<2;++K)
                {
                    const FLinearColor Color=(K?Pale:Deep)*(I%2?.86f:1.f);
                    Triangle(Rings[K][I],Rings[K][J],Rings[K+1][I],Color);
                    Triangle(Rings[K+1][I],Rings[K][J],Rings[K+1][J],Color*1.17f);
                }
                Triangle(Rings[2][I],Rings[2][J],C+D*Lean+FVector(0,0,H),Snow);
            }
        }

        void Stone(const FFeature& O,int32 Seed)
        {
            const FVector Center=(O.A+O.B)*.5;
            const bool Tall=O.Kind==EObject::Boulder;
            const FVector Axis=(O.B-O.A).GetSafeNormal2D();
            const FVector Side(-Axis.Y,Axis.X,0.);
            const FLinearColor Albedo=Tall ? FLinearColor(.136f,.129f,.123f) : FLinearColor(.245f,.211f,.169f);
            FRandomStream Rand(Seed);
            FVector Rings[3][8];
            for (int32 J=0;J<3;++J)
            for (int32 I=0;I<8;++I)
            {
                const double T=I*UE_DOUBLE_PI/4.+.22*J;
                const double R=Rand.FRandRange(.87f,1.13f)*(J==2?.61:J==0?1.28:1.);
                const double H=J==0 ? -95. : O.Height*Rand.FRandRange(.8f,1.f)*(J==1?.44:.93);
                Rings[J][I]=Center+R*(Axis*(94.*FMath::Cos(T))+Side*((Tall?91.:58.)*FMath::Sin(T)))+FVector(0,0,H);
            }
            for (int32 I=0;I<8;++I)
            {
                const int32 J=(I+1)%8;
                for (int32 L=0;L<2;++L)
                {
                    Triangle(Rings[L][I],Rings[L][J],Rings[L+1][I],Albedo);
                    Triangle(Rings[L+1][I],Rings[L][J],Rings[L+1][J],Albedo*1.1f);
                }
                Triangle(Rings[2][I],Rings[2][J],Center+FVector(0,0,O.Height),Albedo*1.32f);
            }
        }
    };

    void FTrails::Bake(FFieldWriter& Owner,const FString& Relief,const FString& PisteMat,TConstArrayView<FVector2D> Line) const
    {
        const bool Detailed=!PisteMat.IsEmpty();
        FTrailMesh Mesh;
        const auto Tint=[](const FNode& N)
        {
            FColor C;
            switch (ESurface(N.Mat))
            {
            case ESurface::Packed: C={183,141,94}; break;
            case ESurface::Fast: C={204,166,112}; break;
            case ESurface::Ripple: C={134,83,44}; break;
            case ESurface::Trail: C={226,139,44}; break;
            case ESurface::Gravel: C={118,107,103}; break;
            default:
                C={N.R,N.G,N.B};
            }
            return FLinearColor::FromSRGBColor(C)*(float(N.Light)/165.f);
        };
        for (int32 K=0;K<Tiles.Num();++K)
        {
            if (Mesh.V.Num()>20000) Owner.Write(Mesh,Detailed ? PisteMat : Relief);
            const int32 First=Mesh.V.Num();
            const auto& UV=Tiles[K];
            // Procedural mesh UVs are half precision. Keep the fractional
            // coordinates within a tile and shift only by whole repeats.
            const int32 OriginStation=Detailed ? Piste[K*289].Station/400 : 0;
            auto Vertex=[&](int32 I,int32 J)
            {
                return FVector(705600.-UV.X*1400.-I*87.5,529200.-UV.Y*1400.-J*87.5,Nodes[K*289+J*17+I].Z);
            };
            for (int32 J=0;J<=Dim;++J)
            for (int32 I=0;I<=Dim;++I)
            {
                const int32 A=Mesh.V.Add(Vertex(I,J));
                const FVector X=Vertex(FMath::Min(I+1,Dim),J)-Vertex(FMath::Max(0,I-1),J);
                const FVector Y=Vertex(I,FMath::Min(J+1,Dim))-Vertex(I,FMath::Max(0,J-1));
                Mesh.N.Add(FVector::CrossProduct(X,Y).GetSafeNormal());
                Mesh.Colors.Add(Detailed ? FLinearColor::White : Tint(Nodes[K*289+A-First]));
                if (Detailed)
                {
                    const FPiste& S=Piste[K*289+A-First];
                    Mesh.WorldUV.Emplace((529200-UV.Y*1400)%400/400.-J*(.875/4.),
                        (UV.X*1400-705600)%400/400.+I*(.875/4.));
                    Mesh.TrackUV.Emplace(S.Lateral/100.,OriginStation-S.Station/400.);
                    Mesh.Cover.Emplace(S.Powder/255.,S.Groom/255.);
                    Mesh.Marks.Emplace(S.Rut/255.,S.Snow/255.);
                    Mesh.Tangents.Add(-Y.GetSafeNormal());
                    const int32 Index=K*289+A-First;
                    const FGroundMix& Mix=GroundMix[Index];
                    const float Blend=Mix.Verge/255.f;
                    // Blend into the same height bands as the outer DEM.
                    const float Z=Nodes[Index].Z*.01f;
                    if (Z<400.f)
                        Mesh.Cover.Last().Y=S.Station>=691900 && S.Station<=708600 ? -S.Groom/255. : 0.;
                    const float Rock=FMath::Clamp((Z-95.f)/240.f,0.f,1.f);
                    const float Duff=.50f*FMath::Clamp((42.f-Z)/145.f,0.f,1.f);
                    Mesh.Colors[A]=FLinearColor(FMath::Lerp(Rock,Mix.Scree/255.f,Blend),
                        FMath::Lerp(Duff,Mix.Duff/255.f,Blend),Mix.Worn/255.f,Nodes[Index].Light/255.f);
                    const float Woods=FMath::Clamp((90.f-Z)/340.f,0.f,1.f);
                    Mesh.Colors[A].A*=1.f+.48f*Woods*(1.f-Mix.Worn/255.f);
                    Mesh.Marks.Last().Y=FMath::Lerp(FMath::Clamp((Z-575.f)/80.f,0.f,1.f),S.Snow/255.f,Blend);
                    if (Z>655.f)
                    {
                        // A shortcut on the glacier exposes compacted snow.
                        // Retain enough contrast to read it beside the ribbon.
                        const double Ice=FMath::Clamp((Z-655.)/100.,0.,1.);
                        const double Packed=FMath::Clamp((6.-FMath::Abs(S.Lateral)*.01)/2.,0.,1.);
                        Mesh.Marks.Last().Y=FMath::Max(Mesh.Marks.Last().Y,.86*Ice*Packed);
                        Mesh.Cover.Last().Y*=1.-.77*Ice;
                    }
                }
                if (I<Dim && J<Dim) Mesh.Faces.Append({A,A+17,A+1,A+1,A+17,A+18});
            }
        }
        Owner.Write(Mesh,Detailed ? PisteMat : Relief);
        if (Detailed)
        {
            // Paint sits above the sampled street. Short quads follow the
            // crown of the road and the drainage slope on both sides.
            const auto Paint=[&](double X,double Y,double Length,double Width,float Shade)
            {
                auto Point=[&](double U,double V)
                {
                    RideSurface::FSurface Surface{};
                    Sample(U,V,Surface);
                    return FVector(U,V,Surface.Height+2.5);
                };
                for (double U=X;U<X+Length;U+=30.)
                {
                    const double Next=FMath::Min(U+30.,X+Length);
                    const FVector A=Point(U,Y),B=Point(Next,Y),C=Point(Next,Y+Width),D=Point(U,Y+Width);
                    const FLinearColor Color(Shade,Shade*.965f,Shade*.88f);
                    Mesh.Triangle(A,B,C,Color);
                    Mesh.Triangle(A,C,D,Color);
                }
            };
            for (int32 K : Owner.Plan.Crossings)
            {
                const FVector2D P=Line[K];
                for (int32 Stripe=-4; Stripe<=4; ++Stripe)
                    Paint(P.X,P.Y+Stripe*88.-23.,268.,46.,.53f+.04f*(Stripe%3));
            }
            const FVector2D Entry=Line[Owner.Plan.Village];
            for (double Side : {-1.,1.})
            for (int32 I=0; I<35; ++I)
                Paint(Entry.X+I*390.,Entry.Y+Side*398.-6.,248.,12.,.37f);
            Owner.Write(Mesh,Relief);
        }
        TArray<FTransform> Red,White,Wood,Trim,Logs,Roots,Shelves,Fins,Tapes,Poles,Outcrops;
        TArray<FTransform> Rails,Chips,Litter,Ferns;
        // Remove the source slope before fitting Ground_A and Ground_B
        // to the new terrain. Span is horizontal, not the mesh bounds.
        auto Fit=[](const FFeature& O,double Length,double Rise,double HeightScale,double Offset)
        {
            const FVector D=O.B-O.A;
            const double Z=Rise*HeightScale;
            const double X=FMath::Sqrt(FMath::Max(1.,D.SizeSquared()-Z*Z));
            FRotator R=D.Rotation();
            R.Pitch-=FMath::RadiansToDegrees(FMath::Atan2(Z,X));
            const FVector Up(0,0,Offset);
            return FTransform(R,O.A+Up-R.RotateVector(Up)*HeightScale,FVector(X/Length,1.,HeightScale));
        };
        auto Bar=[](TArray<FTransform>& List,FVector A,FVector B,double Width,double Height)
        {
            List.Emplace((B-A).Rotation(),(A+B)*.5,FVector((B-A).Size()+1.,Width,Height)*.01);
        };
        for (int32 I=0;I<Objects.Num();++I)
        {
            const auto& O=Objects[I];
            const FVector C=(O.A+O.B)*.5;
            if (Detailed)
            {
                const FRotator Heading(0,(O.B-O.A).Rotation().Yaw,0);
                // Only dress the outer anchors of a shortcut. The tape segments
                // share their interior endpoints and the gap must stay legible.
                const bool AtStart=I==0 || Objects[I-1].B!=O.A || Objects[I-1].Kind!=EObject::Tape;
                const bool AtEnd=I+1==Objects.Num() || Objects[I+1].A!=O.B || Objects[I+1].Kind!=EObject::Tape;
                const bool Tape=O.Kind==EObject::Tape;
                if (!Tape || AtStart || AtEnd)
                {
                    FRandomStream R(9173+I*37);
                    const bool Timber=O.Kind==EObject::RootBall || O.Kind==EObject::Root ||
                        O.Kind==EObject::Log || O.Kind==EObject::Stump;
                    const bool Ice=O.Kind==EObject::Ice || O.Kind==EObject::IceFin ||
                        ((Tape || O.Kind==EObject::Crate) && C.Z>84500.);
                    const FVector Up=FVector::UpVector;
                    RideSurface::FSurface Bed{};
                    const bool Sampled=Sample(C.X,C.Y,Bed);
                    const FVector Normal=Sampled ? FVector(-Bed.Gradient,1.).GetSafeNormal() : Up;
                    const FQuat Tilt=FQuat::FindBetweenNormals(Up,Normal);
                    const FVector Foot(C.X,C.Y,Sampled ? Bed.Height : C.Z);
                    // Fragments collect below the break and taper away along the fall line.
                    const FVector Fall=Normal.SizeSquared2D()>.01 ? Normal.GetSafeNormal2D() : Heading.Vector();
                    // Visual scale follows the source landmark, independent of its contact profile.
                    const bool Large=O.Kind==EObject::Boulder || O.Kind==EObject::Stump ||
                        O.Kind==EObject::RootBall || O.Kind==EObject::IceFin || O.Kind==EObject::Fence;
                    const int32 Count=R.RandRange(2,Large?6:4);
                    const FVector Edge=AtStart ? O.A-Heading.Vector()*53 : O.B+Heading.Vector()*53;
                    for (int32 J=0;J<Count;++J)
                    {
                        const FVector Ray=Fall.RotateAngleAxis(R.FRandRange(-108,108),Up);
                        const double T=R.FRandRange(.08f,.92f);
                        FVector P=(Tape ? Edge : FMath::Lerp(O.A,O.B,T))+Ray*(R.FRandRange(32,73)+J*19.);
                        RideSurface::FSurface Patch;
                        if (!Sample(P.X,P.Y,Patch) || Patch.Gradient.SizeSquared()>1.35) continue;
                        P.Z=Patch.Height-1.5;
                        const bool Green=J>0 && Material(P)==ESurface::Grass && R.FRand()<.65f;
                        const FQuat Bank=FQuat::FindBetweenNormals(Up,FVector(-Patch.Gradient,1.).GetSafeNormal());
                        const FQuat Spin(Up,R.FRand()*UE_DOUBLE_TWO_PI);
                        const double Size=R.FRandRange(.48f,.86f)*(1.-J*.07);
                        if (Green) Ferns.Emplace(Bank*Spin,P,FVector(Size,Size,Size*.56));
                        else if (Ice)
                        {
                            // C01 starts at its first contact and falls 37.4 cm along local X.
                            const FQuat Level(FVector::RightVector,-FMath::Atan2(37.4,168.));
                            Shelves.Emplace(Bank*Spin*Level,P,FVector(Size*.19));
                        }
                        else if (Timber || (Tape && P.Z<0.)) Litter.Emplace(Bank*Spin,P,FVector(Size));
                        else Chips.Emplace(Bank*Spin,P,FVector(Size));
                    }
                    if (O.Kind==EObject::IceFin)
                    {
                        const FQuat Bank=FQuat::Slerp(FQuat::Identity,Tilt,.28);
                        const FQuat Facing(Up,R.FRand()*UE_DOUBLE_TWO_PI);
                        Fins.Emplace(Bank*Facing,Foot-Up*5,FVector(.94,1.,(O.Height+5.)/336.));
                        continue;
                    }
                    if (O.Kind==EObject::Fence)
                    {
                        Rails.Emplace((O.B-O.A).Rotation(),C,FVector((O.B-O.A).Size()/300.,1.,O.Height/97.6));
                        continue;
                    }
                    if (O.Kind==EObject::Crate && Ice)
                    {
                        Shelves.Add(Fit(O,168.,-37.4,O.Height/72.,0.));
                        continue;
                    }
                    if (O.Kind==EObject::Rock || O.Kind==EObject::Boulder || O.Kind==EObject::Crate)
                    {
                        const double Length=Large? R.FRandRange(.47f,.54f) : ((O.B-O.A).Size()+53.)/350.;
                        const double Width=Large? R.FRandRange(.86f,1.f) : R.FRandRange(.56f,.73f);
                        const double Reverse=R.FRand()<.5f ? 180. : 0.;
                        const FRotator Yaw(0,Heading.Yaw+Reverse+R.FRandRange(-9,9),0);
                        const FQuat Bank=Large? FQuat::Slerp(FQuat::Identity,Tilt,.36) : Tilt;
                        Outcrops.Emplace(Bank*Yaw.Quaternion(),Foot-Up*3,FVector(Length,Width,(O.Height+3.)/150.));
                        continue;
                    }
                    if (O.Kind==EObject::Log)
                    {
                        FTransform Log=Fit(O,498.016,14.34,O.Height/74.,0.);
                        Log.AddToTranslation(-Up*3.);
                        Logs.Add(Log);
                        continue;
                    }
                    if (O.Kind==EObject::RootBall)
                    {
                        Roots.Emplace(Heading,Foot-Up*4);
                        continue;
                    }
                }
                switch (O.Kind)
                {
                case EObject::Ice:
                    Shelves.Add(Fit(O,168.,-37.4,O.Height/72.,0.));
                    continue;
                case EObject::Tape:
                    Tapes.Add(Fit(O,100.,0.,1.,70.));
                    if (AtStart) Poles.Emplace(Heading,O.A);
                    if (AtEnd) Poles.Emplace(Heading,O.B);
                    continue;
                default: break;
                }
            }
            if (O.Kind==EObject::Tape)
            {
                const FVector Up(0,0,O.Height-9);
                Bar(Red,O.A+Up,C+Up,9,18);
                Bar(White,C+Up,O.B+Up,9,18);
                if (I==0 || Objects[I-1].B!=O.A || Objects[I-1].Kind!=EObject::Tape)
                    Bar(Red,O.A-FVector(0,0,32),O.A+FVector(0,0,146),13,13);
                if (I+1==Objects.Num() || Objects[I+1].A!=O.B || Objects[I+1].Kind!=EObject::Tape)
                    Bar(Red,O.B-FVector(0,0,32),O.B+FVector(0,0,146),13,13);
            }
            else if (O.Kind==EObject::Crate)
            {
                const FVector Axis=(O.B-O.A).GetSafeNormal2D();
                const FVector Cross(-Axis.Y,Axis.X,0.);
                for (double Side : {-1.,1.})
                {
                    const FVector End=C+Axis*Side*76.;
                    Bar(Trim,End-Cross*51.,End+Cross*51.,13.,92.);
                    const FVector Face=C+Cross*Side*50.;
                    for (int32 J=0;J<4;++J)
                    {
                        const FVector P=Face+FVector(0,0,J*17.-14.);
                        Bar(Wood,P-Axis*77.,P+Axis*(J==3?30.:77.),8.,15.);
                    }
                    Bar(Trim,Face+Cross*Side*7.-Axis*66.,Face+Cross*Side*7.+Axis*49.+FVector(0,0,47),7.,10.);
                }
                for (int32 L=-2; L<=1; ++L)
                {
                    const FVector P=C+Cross*(L*19.)+FVector(0,0,49);
                    Bar(Wood,P-Axis*77.,P+Axis*(L==1?26.:76.),16.,9.);
                }
            }
            else if (O.Kind==EObject::Fence)
            {
                const FVector Up=FVector::UpVector;
                for (const FVector& P : {O.A,O.B}) Bar(Trim,P-Up*58,P+Up*O.Height,21,21);
                for (int32 J=0;J<5;++J)
                {
                    const FVector Offset=Up*(O.Height*(.14+J*.179));
                    const FVector End=J==4 ? FMath::Lerp(O.A,O.B,.68) : O.B;
                    Bar(Wood,O.A+Offset,End+Offset,12,23);
                }
                Bar(Trim,O.A+Up*19,O.B+Up*(O.Height-28),17,14);
            }
            else if (O.Kind==EObject::Ice || O.Kind==EObject::IceFin) Mesh.Ice(O,I);
            else if (O.Kind==EObject::Rock || O.Kind==EObject::Boulder) Mesh.Stone(O,I);
            else Mesh.Timber(O,I,Detailed ? this : nullptr);
            if (Mesh.V.Num()>24000) Owner.Write(Mesh,Relief);
        }
        Owner.Write(Mesh,Relief);
        if (Detailed)
        {
            if (!Rails.IsEmpty()) AddFieldInstances(Owner,TEXT("trail.fence"),Rails);
            if (!Chips.IsEmpty()) AddFieldInstances(Owner,TEXT("trail.shaleChip"),Chips);
            if (!Litter.IsEmpty()) AddFieldInstances(Owner,TEXT("trail.litter"),Litter);
            if (!Ferns.IsEmpty()) AddFieldInstances(Owner,TEXT("trail.fern"),Ferns);
            AddFieldInstances(Owner,TEXT("trail.rockObstacle"),Outcrops);
            AddFieldInstances(Owner,TEXT("trail.fallenLog"),Logs);
            AddFieldInstances(Owner,TEXT("trail.rootPlate"),Roots);
            AddFieldInstances(Owner,TEXT("trail.iceShelf"),Shelves);
            AddFieldInstances(Owner,TEXT("trail.iceFin"),Fins);
            AddFieldInstances(Owner,TEXT("trail.raceTape"),Tapes);
            AddFieldInstances(Owner,TEXT("trail.flexPole"),Poles);
        }
        auto Batch=[&](const TArray<FTransform>& Parts,FLinearColor TintColor)
        {
            Owner.Shapes(CubePath,TintColor,Parts,32000,5000);
        };
        if (!Red.IsEmpty()) Batch(Red,{.98f,.018f,.008f});
        if (!White.IsEmpty()) Batch(White,{.99f,.93f,.77f});
        if (!Wood.IsEmpty()) Batch(Wood,{.49f,.23f,.064f});
        if (!Trim.IsEmpty()) Batch(Trim,{.19f,.065f,.021f});
    }
}
#endif
