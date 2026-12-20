#include "ContactScene.h"
#include "Framework/RideStreaming.h"
#include "QueryGeometry.h"
#include "Debug/RideBaseline.h"
#include <atomic>

uint64 FContactScene::FResidency::Next()
{
    static std::atomic<uint64> Serial{1};
    const uint64 SerialNumber=Serial.fetch_add(1,std::memory_order_relaxed);
    checkf(SerialNumber,TEXT("Contact generation exhausted"));
    return SerialNumber;
}

namespace
{
    constexpr int32 CellSize=500;
    constexpr int32 TilesPerSide=5;
    constexpr int32 TileSize=CellSize/TilesPerSide;
    constexpr int32 SplitAbove=16;
    FIntPoint Cell(const FVector& Point)
    {
        return {FMath::FloorToInt32(Point.X/double(CellSize)), FMath::FloorToInt32(Point.Y/double(CellSize))};
    }

    int32 Tile(double P,int32 CellIndex)
    {
        return FMath::Clamp(FMath::FloorToInt32((P-CellIndex*CellSize)/TileSize),0,TilesPerSide-1);
    }
}

void FContactScene::IndexSupport(FCell& Target,FIntPoint Key,int32 Index,int64& Bytes)
{
    Target.Supports.Add(Index);
    if (Target.Supports.Num()<=SplitAbove) return;
    auto Insert=[&](int32 I)
    {
        const FBox& Bounds=Bodies[I].Bounds;
        // Include the barycentric edge tolerance used by Support, even across a tile boundary.
        const FVector Margin=Bounds.GetSize()*3.e-7+FVector(1.e-6);
        const FVector Low=Bounds.Min-Margin, High=Bounds.Max+Margin;
        for (int32 X=Tile(Low.X,Key.X);X<=Tile(High.X,Key.X);++X)
        for (int32 Y=Tile(Low.Y,Key.Y);Y<=Tile(High.Y,Key.Y);++Y)
            Target.Tiles[X*TilesPerSide+Y].Add(I);
    };
    // Keep the complete parent list even when detailed indexing is too expensive.
    const int64 Cost=(Target.Tiles.IsEmpty()?int64(Target.Supports.Num()):1)*TilesPerSide*TilesPerSide;
    const int64 Charge=Cost*LinkBytes+(Target.Tiles.IsEmpty()?TilesPerSide*TilesPerSide*sizeof(TArray<int32>):0);
    if (Cost>TileBudget || Charge>Bytes)
    {
        Target.Tiles.Empty();
        return;
    }
    TileBudget-=int32(Cost);
    Bytes-=Charge;
    if (Target.Tiles.IsEmpty())
    {
        Target.Tiles.SetNum(TilesPerSide*TilesPerSide);
        for (int32 I : Target.Supports) Insert(I);
    }
    else Insert(Index);
}

bool FContactScene::AddBody(FContactBody&& V,int64* Remaining)
{
    RIDGE_PHASE(Index);
    IndexError=TEXT("CellBudget: invalid bounds or index capacity");
    if (!V.Bounds.IsValid || V.Bounds.Min.ContainsNaN() || V.Bounds.Max.ContainsNaN() ||
        V.Bounds.Min.GetAbsMax()>MAX_int32 || V.Bounds.Max.GetAbsMax()>MAX_int32 ||
        Bodies.Num()==MAX_int32) return false;
    const FIntPoint Min=Cell(V.Bounds.Min), Max=Cell(V.Bounds.Max);
    if (Max.X<Min.X || Max.Y<Min.Y) return false;
    const int64 Links=(int64(Max.X)-Min.X+1)*(int64(Max.Y)-Min.Y+1);
    const int32 Previous=Cells.Num();
    if (!Remaining)
    {
        if (PrivateIndexBytes<0) PrivateIndexBytes=int64(FPlatformMemory::GetStats().AvailablePhysical/2);
        Remaining=&PrivateIndexBytes;
    }
    int64 Bytes=*Remaining;
    // Reserve for the worst case before publishing anything. Release overlap after insertion.
    if (Links>MAX_int32-Previous || Links*(LinkBytes+CellBytes)>Bytes) return false;
    Bytes-=Links*(LinkBytes+CellBytes);
    if (V.Role==EContactRole::Support)
    {
        V.UpwardFaces.Reset();
        const int32 TriangleCount=V.Indices.Num()/3;
        const int32 Available=int32(FMath::Min<int64>(FaceBudget==INDEX_NONE ? TriangleCount : FaceBudget,Bytes/FaceBytes));
        IndexError=TEXT("FaceBudget: upward face capacity");
        for (int32 J=0;J<V.Indices.Num();J+=3)
        {
            const FVector A=V.Points[V.Indices[J]];
            const FVector B=V.Points[V.Indices[J+1]], C=V.Points[V.Indices[J+2]];
            const FVector U=B-A, Edge=C-A, N=U^Edge;
            if (N.Z<=1.e-8) continue;
            if (V.UpwardFaces.Num()>=Available) return false;
            // Bound speculation on mixed meshes. Back faces alone need no storage.
            if (V.UpwardFaces.IsEmpty() && TriangleCount<=16)
                V.UpwardFaces.Reserve(FMath::Min(TriangleCount-J/3,Available));
            const FVector2D Lo(A.ComponentMin(B).ComponentMin(C)), Hi(A.ComponentMax(B).ComponentMax(C));
            const FVector2D Margin=(Hi-Lo)*3.e-7+FVector2D(1.e-6,1.e-6);
            V.UpwardFaces.Add(FSupportFace{A,U,Edge,N,Lo-Margin,Hi+Margin});
        }
        if (FaceBudget!=INDEX_NONE) FaceBudget-=V.UpwardFaces.Num();
        Bytes-=V.UpwardFaces.Num()*FaceBytes;
    }
    const int32 Index=Bodies.Add(MoveTemp(V));
    for (int32 X=Min.X;X<=Max.X;++X)
    for (int32 Y=Min.Y;Y<=Max.Y;++Y)
    {
        const FIntPoint Key(X,Y);
        auto& Target=Cells.FindOrAdd(Key);
        switch (Bodies[Index].Role)
        {
        case EContactRole::Support: IndexSupport(Target,Key,Index,Bytes); break;
        case EContactRole::Solid: Target.Solids.Add(Index); break;
        case EContactRole::Volume:
            Target.Volumes.Add(Index);
            MaxVolumesPerCell=FMath::Max(MaxVolumesPerCell,Target.Volumes.Num());
            break;
        }
    }
    *Remaining=Bytes+(Links-(Cells.Num()-Previous))*CellBytes;
    IndexError=TEXT("");
    return true;
}

void FContactScene::Candidates(const FBox& Region,EContactRole Role,TArray<int32,TInlineAllocator<16>>& Out) const
{
    FRideStreaming::Require(Region);
    const FIntPoint Min=Cell(Region.Min), Max=Cell(Region.Max);
    for (int32 X=Min.X;X<=Max.X;++X)
    for (int32 Y=Min.Y;Y<=Max.Y;++Y)
    {
        if (const auto* Bucket=Cells.Find({X,Y}))
        {
            const auto& List=Role==EContactRole::Solid ? Bucket->Solids :
                Role==EContactRole::Support ? Bucket->Supports : Bucket->Volumes;
            RIDGE_COUNT(Candidates,List.Num());
            for (int32 I : List) if (Bodies[I].Bounds.Intersect(Region)) Out.AddUnique(I);
        }
    }
}

// Compare length-prefixed, case-folded ASCII keys. Numeric hashes are
// identity tokens and do not preserve the canonical order of named instances.
bool FContactScene::ContactBefore(const FContactBody& X,const FContactBody& Y) const
{
    if (X.Id==Y.Id) return X.PartId<Y.PartId;
    return InstanceBefore(X.Id,Y.Id);
}

bool FContactScene::InstanceBefore(uint64 X,uint64 Y) const
{
    const auto* XOffset=Instances.Find(X);
    const auto* YOffset=Instances.Find(Y);
    if (!XOffset || !YOffset) return XOffset || (!YOffset && X<Y);
    const auto* XKey=Labels.GetData()+*XOffset;
    const auto* YKey=Labels.GetData()+*YOffset;
    const int32 XLength=FCStringAnsi::Strlen(XKey), YLength=FCStringAnsi::Strlen(YKey);
    return XLength!=YLength ? XLength<YLength : FCStringAnsi::Stricmp(XKey,YKey)<0;
}

int32 FContactScene::Support(const FVector& P, double& Height, FVector2D& Gradient,FSupportCursor* Cursor) const
{
    // The caller supplies an upper bound from the current wheel or board.
    // Never choose an overhead layer merely because it has the largest Z.
    int32 Found=INDEX_NONE;
    const FIntPoint Fine(FMath::FloorToInt32(P.X/TileSize),FMath::FloorToInt32(P.Y/TileSize));
    TConstArrayView<int32> List;
    if (Cursor && Cursor->Generation==Generation() && Cursor->Key==Fine)
    {
        RIDGE_COUNT(CacheHits,1);
        List=Cursor->List;
    }
    else
    {
        const FIntPoint Key=Cell(P);
        if (const auto* Bucket=Cells.Find(Key))
        {
            List=Bucket->Tiles.IsEmpty() ? Bucket->Supports :
                Bucket->Tiles[Tile(P.X,Key.X)*TilesPerSide+Tile(P.Y,Key.Y)];
        }
        if (Cursor)
        {
            RIDGE_COUNT(CacheMisses,1);
            Cursor->Generation=Generation();
            Cursor->Key=Fine;
            Cursor->List=List;
        }
    }
    RIDGE_COUNT(Candidates,List.Num());
    for (int32 I : List)
    {
        const auto& Body=Bodies[I];
        if (Body.Role!=EContactRole::Support || Body.Bounds.Min.Z>P.Z || Body.Bounds.Max.Z<Height) continue;
        // Keep the terrain on an exact tie. Between bodies use G15 keys, leaving
        // triangle traversal within a single immutable mesh unchanged.
        if (Body.Bounds.Max.Z==Height && (Found==INDEX_NONE || !ContactBefore(Body,Bodies[Found]))) continue;
        // Same conservative margin as IndexSupport, including triangle edge tolerance.
        const auto& B=Body.Bounds;
        const double MX=(B.Max.X-B.Min.X)*3.e-7+1.e-6;
        const double MY=(B.Max.Y-B.Min.Y)*3.e-7+1.e-6;
        if (P.X<B.Min.X-MX || P.X>B.Max.X+MX || P.Y<B.Min.Y-MY || P.Y>B.Max.Y+MY) continue;
        for (const auto& Face : Body.UpwardFaces)
        {
            if (P.X<Face.Min.X || P.X>Face.Max.X || P.Y<Face.Min.Y || P.Y>Face.Max.Y) continue;
            RIDGE_COUNT(Triangles,1);
            const FVector& A=Face.A;
            const FVector& U=Face.U;
            const FVector& V=Face.V;
            const FVector& N=Face.Normal;
            double Z;
            if (FSupportFace::HeightAt(P,A,U,V,N,Z) &&
                (Z>Height || (Z==Height && Found!=INDEX_NONE && ContactBefore(Body,Bodies[Found]))))
            {
                Height=Z;
                Gradient=FVector2D(-N.X/N.Z,-N.Y/N.Z);
                Found=I;
            }
        }
    }
    return Found;
}

FWorldHit FContactScene::Sweep(const FVector& Start, const FVector& End, double Radius) const
{
    FWorldHit Hit;
    TArray<int32,TInlineAllocator<16>> List;
    Candidates((FBox(Start,Start)+End).ExpandBy(Radius),EContactRole::Solid,List);
    const FVector Motion=End-Start;
    for (int32 I : List)
    {
        const auto& Body=Bodies[I];
        if (Body.Role!=EContactRole::Solid) continue;
        RIDGE_COUNT(Triangles,Body.Indices.Num()/3);
        for (int32 J=0; J<Body.Indices.Num(); J+=3)
        {
            const FVector& A=Body.Points[Body.Indices[J]];
            const FVector& B=Body.Points[Body.Indices[J+1]];
            const FVector& C=Body.Points[Body.Indices[J+2]];
            // Advance to the separating plane of the closest triangle feature.
            // Re-evaluate when the closest point changes from face to edge or vertex.
            double T=0.;
            int32 Iteration=0;
            for (;Iteration<16 && T<=Hit.Time;++Iteration)
            {
                const FVector Center=Start+Motion*T;
                const FVector Point=FMath::ClosestPointOnTriangleToPoint(Center,A,B,C);
                const FVector Delta=Center-Point;
                const double Distance=Delta.Size();
                const FVector Normal=Distance>1.e-7 ? Delta/Distance : (B-A).Cross(C-A).GetSafeNormal();
                const double Closing=-(Motion|Normal);
                if (Closing<=1.e-7) break;
                if (Distance<=Radius+.001)
                {
                    if (T<Hit.Time || Hit.Body==INDEX_NONE || !ContactBefore(Bodies[Hit.Body],Body))
                        Hit={I,T,Normal,Point};
                    break;
                }
                T+=(Distance-Radius)/Closing;
            }
            // A near-tangent cast may exhaust conservative advancement. Keep the
            // solver's approach-only rule and existing converged contact values.
            if (Iteration==16 && T<=Hit.Time)
            {
                RideQuery::FContact Exact;
                if (RideQuery::Triangle(Start,End,FVector::ZeroVector,Radius,A,B,C,Exact) &&
                    -(Motion|Exact.Normal)>1.e-7 && (Exact.Time<Hit.Time ||
                    (Exact.Time==Hit.Time && (Hit.Body==INDEX_NONE || ContactBefore(Body,Bodies[Hit.Body])))))
                    Hit={I,Exact.Time,Exact.Normal,Exact.Point};
            }
        }
    }
    return Hit;
}

void FContactScene::Volumes(const FVector& A,const FVector& B,FVolumeQuery& Work) const
{
    auto& List=Work.List;
    auto& Spans=Work.Spans;
    List.Reset();
    Spans.Reset();
    Candidates(FBox(A,A)+B,EContactRole::Volume,List);
    for (int32 I : List)
    {
        const auto& Body=Bodies[I];
        if (Body.Role!=EContactRole::Volume) continue;
        const auto& P=Body.Points;
        double Start=0., End=1.;
        // Slab clipping on the three local axes of an oriented box.
        for (int32 Axis : {1,2,4})
        {
            const FVector Edge=P[Axis]-P[0];
            const double X=(A-P[0])|Edge, D=(B-A)|Edge;
            const double Limit=Edge.SizeSquared();
            if (FMath::Abs(D)<1.e-9)
            {
                if (X<0. || X>Limit) End=-1.;
                continue;
            }
            const double L=-X/D, R=(Limit-X)/D;
            Start=FMath::Max(Start,FMath::Min(L,R));
            End=FMath::Min(End,FMath::Max(L,R));
        }
        if (End>Start) Spans.Add({I,Start,End});
    }
}
