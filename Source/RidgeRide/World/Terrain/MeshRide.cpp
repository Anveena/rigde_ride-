#include "MeshRide.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace
{
    FIntPoint MeshBin(double X, double Y)
    {
        return {FMath::FloorToInt32(X/400.), FMath::FloorToInt32(Y/400.)};
    }

    FIntPoint FineBin(double X, double Y)
    {
        return {FMath::FloorToInt32(X/100.), FMath::FloorToInt32(Y/100.)};
    }
}

bool FMeshRide::Load(const FString& Path, TArray<FVector2D>& Guide)
{
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*Path) || Bytes.Num()<16) return false;
    FMemoryReader Reader(Bytes);
    int32 Magic, Points, Vertices, Triangles;
    Reader << Magic << Points << Vertices << Triangles;
    if (Magic!=0x314D5252 || Points<8 || Points>20000 || Vertices<3 || Vertices>2000000 ||
        Triangles<1 || Triangles>4000000 || Bytes.Num()!=16+12LL*(Points+Vertices+Triangles)) return false;
    TArray<FVector> V;
    V.Reserve(Vertices);
    for (int32 I=0; I<Points+Vertices; ++I)
    {
        float X,Y,Z;
        Reader << X << Y << Z;
        if (!FMath::IsFinite(X) || !FMath::IsFinite(Y) || !FMath::IsFinite(Z) ||
            FMath::Abs(X)>705600 || FMath::Abs(Y)>529200 || FMath::Abs(Z)>600000) return false;
        (I<Points ? Route : V).Emplace(X,Y,Z);
    }
    Faces.Reserve(Triangles);
    int64 Entries=0;
    for (int32 I=0; I<Triangles; ++I)
    {
        int32 A,B,C;
        Reader << A << B << C;
        if (!V.IsValidIndex(A) || !V.IsValidIndex(B) || !V.IsValidIndex(C)) return false;
        const FVector U=V[B]-V[A], W=V[C]-V[A], N=U^W;
        // glTF winding after reflection into UE. Discard undersides and vertical faces.
        if (N.Z>=-.001 || N.SizeSquared2D()>16.*N.Z*N.Z) continue;
        const FIntPoint Lo=MeshBin(FMath::Min3(V[A].X,V[B].X,V[C].X),FMath::Min3(V[A].Y,V[B].Y,V[C].Y));
        const FIntPoint Hi=MeshBin(FMath::Max3(V[A].X,V[B].X,V[C].X),FMath::Max3(V[A].Y,V[B].Y,V[C].Y));
        Entries+=int64(1+Hi.X-Lo.X)*(1+Hi.Y-Lo.Y);
        if (Entries>16000000) return false;
        const int32 Index=Faces.Add(FFace{V[A],U,W,{-N.X/N.Z,-N.Y/N.Z},1./N.Z});
        for (int32 X=Lo.X; X<=Hi.X; ++X)
        for (int32 Y=Lo.Y; Y<=Hi.Y; ++Y)
            Bins.FindOrAdd(FIntPoint(X,Y)).Add(Index);
    }
    if (Faces.IsEmpty()) return false;
    // Dense shoulders can put hundreds of triangles in one 4 m cell. Only split
    // those cells. Leave open mountains sparse and keep the original face order.
    {
        for (auto& Cell : Bins)
        {
            if (Cell.Value.Num() < 96) continue;
            const FIntPoint Origin = Cell.Key * 4;
            TArray<int32> Children[16];
            int64 Extra = -Cell.Value.Num();
            for (int32 Index : Cell.Value)
            {
                const FFace& F = Faces[Index];
                const FVector B = F.A + F.B, C = F.A + F.C;
                const FIntPoint Lo = FineBin(FMath::Min3(F.A.X,B.X,C.X), FMath::Min3(F.A.Y,B.Y,C.Y)) - Origin;
                const FIntPoint Hi = FineBin(FMath::Max3(F.A.X,B.X,C.X), FMath::Max3(F.A.Y,B.Y,C.Y)) - Origin;
                for (int32 Y=FMath::Max(0,Lo.Y); Y<=FMath::Min(3,Hi.Y); ++Y)
                for (int32 X=FMath::Max(0,Lo.X); X<=FMath::Min(3,Hi.X); ++X)
                {
                    Children[Y*4+X].Add(Index);
                    ++Extra;
                }
            }
            if (Entries + Extra > 16000000) continue;
            Entries += Extra;
            for (int32 I=0; I<16; ++I)
                if (!Children[I].IsEmpty())
                    FineBins.Add(Origin + FIntPoint(I%4,I/4), MoveTemp(Children[I]));
            Cell.Value.Empty();
        }
        UE_LOG(LogTemp,Display,TEXT("Mesh ride indexed %d fine cells"),FineBins.Num());
    }
    for (const FVector& P : Route) Guide.Emplace(P.X,P.Y);
    UE_LOG(LogTemp,Display,TEXT("Mesh ride loaded %d faces and %d guide points"),Faces.Num(),Guide.Num());
    return true;
}

RideSurface::FSurface FMeshRide::Sample(double X,double Y,TOptional<double> Ceiling) const
{
    RideSurface::FSurface Surface{-UE_DOUBLE_BIG_NUMBER,FVector2D::ZeroVector};
    TArray<RideSurface::FSurface,TInlineAllocator<4>> Layers;
    const auto* List = Bins.Find(MeshBin(X,Y));
    if (List && List->IsEmpty()) List = FineBins.Find(FineBin(X,Y));
    if (List)
    for (int32 Index : *List)
    {
        const FFace& T=Faces[Index];
        const double DX=X-T.A.X, DY=Y-T.A.Y;
        const double U=(DX*T.C.Y-DY*T.C.X)*T.InvDet;
        const double W=(DY*T.B.X-DX*T.B.Y)*T.InvDet;
        if (U<-.000001 || W<-.000001 || U+W>1.000001) continue;
        const double Height=T.A.Z+DX*T.Slope.X+DY*T.Slope.Y;
        if (Ceiling && Height>*Ceiling) continue;
        if (!Ceiling) Layers.Add(RideSurface::FSurface{Height,T.Slope});
        if (Height>Surface.Height) Surface={Height,T.Slope};
    }
    // Bridge decks and overhanging ridges also face up. Choose an actual
    // triangle near the guide, without interpolating across open air.
    constexpr double LayerSeparation=220.;
    if (Layers.Num()>1 && Layers.ContainsByPredicate([&](const auto& Layer)
        { return Surface.Height-Layer.Height>LayerSeparation; }))
    {
        const FVector2D Point(X,Y);
        double Best=FMath::Square(1000.);
        TOptional<double> GuideZ;
        for (int32 I=1; I<Route.Num(); ++I)
        {
            const FVector2D A(Route[I-1]), Delta=FVector2D(Route[I])-A;
            const double TAlong=FMath::Clamp(((Point-A)|Delta)/FMath::Max(1.,Delta.SizeSquared()),0.,1.);
            const double D2=(Point-A-Delta*TAlong).SizeSquared();
            if (D2<Best)
            {
                Best=D2;
                GuideZ=FMath::Lerp(Route[I-1].Z,Route[I].Z,TAlong);
            }
        }
        if (GuideZ.IsSet())
        {
            auto Nearest=Surface;
            for (const auto& Layer : Layers)
                if (FMath::Abs(Layer.Height-*GuideZ)<FMath::Abs(Nearest.Height-*GuideZ)) Nearest=Layer;
            if (Surface.Height-Nearest.Height>LayerSeparation) return Nearest;
        }
    }
    if (Surface.Height>-UE_DOUBLE_BIG_NUMBER) return Surface;
    // No contact on a cut edge. Keep free flight finite outside the visual mesh.
    return {-600000.,FVector2D::ZeroVector};
}
