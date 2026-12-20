#include "QueryTerrain.h"
#include "World/Terrain/MountainData.h"
#include "World/Terrain/WorldDefinition.h"

namespace RideQuery
{
    namespace
    {
        using FVisitTerrain = TFunctionRef<void(FVector,FVector,FVector,bool)>;

        // The contact patch and road share a diagonal, including when the road
        // face is subdivided nine ways. Both surfaces are affine on each child.
        // Clip along their intersection instead of bridging over a narrow lip
        // with the maximum of the two endpoint heights.
        void RoadFace(const MountainMap::FMap& Map,FVector A,FVector B,FVector C,bool Patched,FVisitTerrain Emit)
        {
            const FVector Mid=(A+B+C)/3.;
            RideSurface::FSurface Road,Patch;
            if (!Map.Roads.Sample(Mid.X,Mid.Y,Road)) return;
            auto Height=[&](const RideSurface::FSurface& S,FVector P)
            {
                return S.Height+(P.X-Mid.X)*S.Gradient.X+(P.Y-Mid.Y)*S.Gradient.Y;
            };
            FVector Base[3]={A,B,C};
            for (auto& P : Base) P.Z=Height(Road,P);
            if (!Patched || !Map.Contact.Sample(Mid.X,Mid.Y,Patch))
            {
                Emit(Base[0],Base[1],Base[2],true);
                return;
            }

            FVector Top[3];
            double Diff[3];
            for (int32 I=0;I<3;++I)
            {
                Top[I]=Base[I];
                Top[I].Z=Height(Patch,Top[I]);
                Diff[I]=Top[I].Z-Base[I].Z;
                if (FMath::Abs(Diff[I])<1.e-8) Diff[I]=0.;
            }
            if (FMath::Max3(Diff[0],Diff[1],Diff[2])<=0.)
            {
                Emit(Base[0],Base[1],Base[2],true);
                return;
            }
            if (FMath::Min3(Diff[0],Diff[1],Diff[2])>=0.)
            {
                Emit(Top[0],Top[1],Top[2],true);
                return;
            }
            for (bool Upper : {false,true})
            {
                FVector Polygon[4];
                int32 Count=0;
                for (int32 I=0;I<3;++I)
                {
                    const int32 J=(I+1)%3;
                    if (Upper ? Diff[I]>=0. : Diff[I]<=0.)
                        Polygon[Count++]=Upper ? Top[I] : Base[I];
                    if (Diff[I]*Diff[J]<0.)
                        Polygon[Count++]=FMath::Lerp(Base[I],Base[J],Diff[I]/(Diff[I]-Diff[J]));
                }
                for (int32 I=2;I<Count;++I) Emit(Polygon[0],Polygon[I-1],Polygon[I],true);
            }
        }

        // Closed ranges. Include both neighbours of a point on a grid line.
        template<class F>
        void GridCells(const FBox& Box,double X0,double Y0,double Step,int32 W,int32 H,F CellFn)
        {
            const int32 X1=FMath::Max(0,FMath::FloorToInt32((X0-Box.Max.X)/Step-1.e-8));
            const int32 X2=FMath::Min(W-1,FMath::FloorToInt32((X0-Box.Min.X)/Step+1.e-8));
            const int32 Y1=FMath::Max(0,FMath::FloorToInt32((Y0-Box.Max.Y)/Step-1.e-8));
            const int32 Y2=FMath::Min(H-1,FMath::FloorToInt32((Y0-Box.Min.Y)/Step+1.e-8));
            for (int32 Y=Y1;Y<=Y2;++Y)
            for (int32 X=X1;X<=X2;++X)
                CellFn(X,Y,X0-X*Step,Y0-Y*Step);
        }

        void RoadTile(const MountainMap::FMap& Map,const FBox& Box,int32 U,int32 V,
                      double X0,double Y0,FVisitTerrain Emit)
        {
            constexpr int32 Dim=MountainMap::FTrails::Dim;
            const double Step=double(Map.Region.Step)/Dim;
            GridCells(Box,X0,Y0,Step,Dim,Dim,[&](int32 X,int32 Y,double PX,double PY)
            {
                const bool Patched=Map.Contact.HasPatch({U*Dim+X,V*Dim+Y});
                const int32 N=Patched ? 9 : 1;
                const double Pitch=Step/N;
                GridCells(Box,PX,PY,Pitch,N,N,[&](int32 I,int32 J,double SX,double SY)
                {
                    // Recompute shared endpoints from their integer addresses.
                    const double EX=PX-(I+1)*Pitch,EY=PY-(J+1)*Pitch;
                    const FVector B(EX,SY,0.),C(SX,EY,0.);
                    RoadFace(Map,{SX,SY,0.},B,C,Patched,Emit);
                    RoadFace(Map,{EX,EY,0.},C,B,Patched,Emit);
                });
            });
        }

        void ImportedFaces(const FMeshRide& Mesh,const FBox& Box,FVisitTerrain Emit)
        {
            auto Face=[&](int32 I)
            {
                const auto& F=Mesh.Faces[I];
                // The reflected import has downward winding.
                Emit(F.A,F.A+F.C,F.A+F.B,false);
            };
            const int32 X0=FMath::FloorToInt32(Box.Min.X/400.),X1=FMath::FloorToInt32(Box.Max.X/400.);
            const int32 Y0=FMath::FloorToInt32(Box.Min.Y/400.),Y1=FMath::FloorToInt32(Box.Max.Y/400.);
            if (Mesh.Bins.IsEmpty() || int64(X1-X0+1)*(Y1-Y0+1)>Mesh.Faces.Num())
            {
                for (int32 I=0;I<Mesh.Faces.Num();++I) Face(I);
                return;
            }
            TSet<int32> Seen;
            auto List=[&](const TArray<int32>& Indices)
            {
                for (int32 I : Indices)
                {
                    bool Already;
                    Seen.Add(I,&Already);
                    if (!Already) Face(I);
                }
            };
            for (int32 X=X0;X<=X1;++X)
            for (int32 Y=Y0;Y<=Y1;++Y)
            {
                const auto* Indices=Mesh.Bins.Find({X,Y});
                if (!Indices) continue;
                if (!Indices->IsEmpty()) List(*Indices);
                else
                {
                    for (int32 I=0;I<4;++I)
                    for (int32 J=0;J<4;++J)
                        if (const auto* Child=Mesh.FineBins.Find({X*4+I,Y*4+J})) List(*Child);
                }
            }
        }
    }

    void TerrainTriangles(const FRideWorld& World,const MountainMap::FMap& Map,const FBox& Bounds,FVisitTerrain Visit)
    {
        auto Emit=[&](FVector A,FVector B,FVector C,bool Road)
        {
            if (Bounds.Intersect(FBox(A,A)+B+C)) Visit(A,B,C,Road);
        };
        if (!Map.Imported.Faces.IsEmpty())
        {
            ImportedFaces(Map.Imported,Bounds,Emit);
            return;
        }
        const auto& G=Map.Region;
        if (G.P.IsEmpty())
        {
            // GradeProfile stores the slope of the interval at its right end.
            const double Width=World.HalfWidth>0. ? World.HalfWidth : 4000000.;
            for (int32 I=1;I<World.Profile.Num();++I)
            {
                const auto& End=World.Profile[I];
                if (End.X<Bounds.Min.X) continue;
                const double X=World.Profile[I-1].X;
                if (X>Bounds.Max.X) break;
                const double Z=End.Z+(X-End.X)*End.Grade;
                const FVector B(End.X,-Width,End.Z),C(X,Width,Z);
                Emit({X,-Width,Z},B,C,false);
                Emit({End.X,Width,End.Z},C,B,false);
            }
            return;
        }

        auto GridFace=[&](const MountainMap::FGrid& Grid,int32 X,int32 Y)
        {
            const FVector B=Grid.Vertex(X+1,Y),C=Grid.Vertex(X,Y+1);
            Emit(Grid.Vertex(X,Y),B,C,false);
            Emit(Grid.Vertex(X+1,Y+1),C,B,false);
        };
        // ALP1 valley edges coincide with whole region cells. Use exactly
        // one grid per cell, with trail data taking precedence as in FMap::At.
        const auto& Fine=Map.Valley;
        GridCells(Bounds,G.X0,G.Y0,G.Step,G.W-1,G.H-1,[&](int32 U,int32 V,double X,double Y)
        {
            if (Map.Roads.Tile(U,V)!=INDEX_NONE)
            {
                RoadTile(Map,Bounds,U,V,X,Y,Emit);
                return;
            }
            if (!Fine.P.IsEmpty() && X<=Fine.X0 && Y<=Fine.Y0 &&
                X>Fine.X0-(Fine.W-1)*Fine.Step && Y>Fine.Y0-(Fine.H-1)*Fine.Step)
            {
                const int32 I=int32(Fine.X0-X)/Fine.Step,J=int32(Fine.Y0-Y)/Fine.Step;
                const int32 N=G.Step/Fine.Step;
                GridCells(Bounds,X,Y,Fine.Step,N,N,[&](int32 A,int32 B,double,double)
                {
                    GridFace(Fine,I+A,J+B);
                });
            }
            else GridFace(G,U,V);
        });
    }
}
